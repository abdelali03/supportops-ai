import asyncio
import sys

import pytest

from app.main import app
from app.security import get_principal
from tests.support import MemoryRuntime

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(autouse=True)
def isolated_legacy_app():
    """Existing M1-M8 tests explicitly inject storage and a test principal."""
    previous = app.state.runtime
    app.middleware_stack = None
    app.state.runtime = MemoryRuntime()
    app.dependency_overrides[get_principal] = lambda: "legacy-test-user"
    yield
    app.state.runtime = previous
    app.dependency_overrides.clear()
