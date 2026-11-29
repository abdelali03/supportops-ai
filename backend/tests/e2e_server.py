"""Local E2E-only server: real PostgreSQL persistence, deterministic providers.

Never use this module as a deployment entry point. Restart hook exists only here.
"""
import asyncio
import os
import sys

import uvicorn
from fastapi import Depends

from app.config import Settings
from app.main import create_app
from app.runtime import PostgresRuntime
from app.security import get_principal
from evaluations.fixtures import providers


def main():
    url = os.environ["TEST_DATABASE_URL"]
    if "test" not in url.rsplit("/", 1)[-1].split("?")[0].lower():
        raise RuntimeError("E2E requires a dedicated test database")
    settings = Settings(database_url=url, api_tokens={"e2e": os.environ["E2E_API_TOKEN"]},
                        cors_origins=["http://localhost:3001", "http://127.0.0.1:3001"], rate_limit_per_minute=1000)
    app = create_app(settings)

    @app.post("/__test/restart", dependencies=[Depends(get_principal)])
    async def recreate_graph_and_connections():
        await app.state.runtime.close()
        app.state.runtime = await PostgresRuntime(settings).open()
        return {"status": "restarted"}

    with providers():
        uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("E2E_BACKEND_PORT", "8001")), loop="app.event_loop:selector_loop", access_log=False)


if __name__ == "__main__":
    main()
