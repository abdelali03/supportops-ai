"""Container-only configuration and additive database bootstrap, then Uvicorn."""
import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


def main():
    # URL.create correctly escapes passwords containing @, /, # or %.
    url = URL.create(
        "postgresql+psycopg", username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"], host="db", port=5432,
        database=os.environ["POSTGRES_DB"],
    )
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)

    from app.config import Settings
    from app.db.models import Base
    from app.db.session import read_connection_options

    settings = Settings.from_env()
    settings.validate_server()
    engine = create_engine(url, connect_args=read_connection_options(str(url)))
    try:
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(902110)"))
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            Base.metadata.create_all(connection)
    finally:
        engine.dispose()

    # Checkpoint/trace migrations remain owned by the existing FastAPI lifespan.
    # No demo seeding, ingestion, table deletion or business data update here.
    command = sys.argv[1:] or ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
    os.execvp(command[0], command)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Do not print URLs, credentials or SQL parameters on startup failure.
        print(f"Container startup failed ({type(exc).__name__}); check environment/database configuration", file=sys.stderr)
        raise SystemExit(1) from None
