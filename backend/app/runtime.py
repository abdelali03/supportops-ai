"""Lifespan-owned PostgreSQL resources and durable workflow ownership/decisions."""
from contextlib import asynccontextmanager
from hashlib import sha256

from fastapi import HTTPException, Request
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.engine import make_url

from app.config import Settings
from app.graph.workflow import get_workflow


class PostgresRuntime:
    def __init__(self, settings: Settings):
        self.settings = settings
        url = make_url(settings.database_url.get_secret_value()).set(drivername="postgresql")
        self.pool = AsyncConnectionPool(
            url.render_as_string(hide_password=False), open=False,
            min_size=1, max_size=settings.pool_size, timeout=settings.db_timeout_seconds,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row,
                    "connect_timeout": settings.db_timeout_seconds,
                    "options": f"-c statement_timeout={settings.db_timeout_seconds * 1000}"},
        )

    async def open(self):
        await self.pool.open(wait=True, timeout=self.settings.db_timeout_seconds)
        try:
            self.checkpointer = AsyncPostgresSaver(self.pool)
            async with self.pool.connection() as conn:
                await conn.execute("SELECT pg_advisory_lock(902109)")
                try:
                    await AsyncPostgresSaver(conn).setup()
                    await conn.execute("""
                        CREATE TABLE IF NOT EXISTS workflow_runs (
                            thread_id UUID PRIMARY KEY, owner_id TEXT NOT NULL,
                            status TEXT NOT NULL DEFAULT 'running', decision BOOLEAN,
                            error_type TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                        )
                    """)
                    await conn.execute("""
                        CREATE TABLE IF NOT EXISTS workflow_trace_events (
                            sequence BIGSERIAL PRIMARY KEY, event_id UUID NOT NULL UNIQUE,
                            thread_id UUID NOT NULL REFERENCES workflow_runs(thread_id),
                            event JSONB NOT NULL
                        )
                    """)
                    await conn.execute("CREATE INDEX IF NOT EXISTS workflow_trace_thread_idx ON workflow_trace_events(thread_id,sequence)")
                finally:
                    await conn.execute("SELECT pg_advisory_unlock(902109)")
            self.graph = get_workflow(self.checkpointer)
            return self
        except BaseException:
            await self.pool.close()
            raise

    async def close(self):
        await self.pool.close()

    async def ready(self):
        async with self.pool.connection() as conn:
            await conn.execute("SELECT 1 FROM workflow_runs LIMIT 1")
            await conn.execute("SELECT 1 FROM checkpoints LIMIT 1")

    async def create_run(self, thread_id, owner_id):
        async with self.pool.connection() as conn:
            await conn.execute("INSERT INTO workflow_runs(thread_id,owner_id) VALUES (%s,%s)", (thread_id, owner_id))

    async def append_event(self, event):
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO workflow_trace_events(event_id,thread_id,event) VALUES (%s,%s,%s)",
                (event.event_id, event.thread_id, Jsonb(event.model_dump(mode="json"))),
            )

    async def events(self, thread_id, after=0, limit=1000):
        async with self.pool.connection() as conn:
            rows = await (await conn.execute(
                "SELECT sequence,event FROM workflow_trace_events WHERE thread_id=%s AND sequence>%s ORDER BY sequence LIMIT %s",
                (thread_id, after, limit),
            )).fetchall()
        return [{**row["event"], "sequence": row["sequence"]} for row in rows]

    async def owned_run(self, thread_id, owner_id):
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT * FROM workflow_runs WHERE thread_id=%s AND owner_id=%s", (thread_id, owner_id)
            )).fetchone()
        if row is None:
            raise HTTPException(404, "Workflow not found")
        return row

    async def update_run(self, thread_id, status, error_type=None):
        async with self.pool.connection() as conn:
            await conn.execute(
                "UPDATE workflow_runs SET status=%s,error_type=%s,updated_at=now() WHERE thread_id=%s",
                (status, error_type, thread_id),
            )

    async def reserve_decision(self, thread_id, approved):
        # Commit before resuming: a crash cannot replace an accepted decision.
        async with self.pool.connection() as conn:
            await conn.execute(
                "UPDATE workflow_runs SET decision=%s,status='resuming',updated_at=now() WHERE thread_id=%s",
                (approved, thread_id),
            )

    @asynccontextmanager
    async def lock(self, thread_id):
        key = int.from_bytes(sha256(thread_id.encode()).digest()[:8], "big", signed=True)
        async with self.pool.connection() as conn:
            row = await (await conn.execute("SELECT pg_try_advisory_lock(%s) AS locked", (key,))).fetchone()
            if not row["locked"]:
                raise HTTPException(409, "Workflow is already being resumed")
            try:
                yield
            finally:
                await conn.execute("SELECT pg_advisory_unlock(%s)", (key,))


def get_runtime(request: Request):
    runtime = getattr(request.app.state, "runtime", None)
    if runtime is None:
        raise HTTPException(503, "Workflow storage is unavailable")
    return runtime
