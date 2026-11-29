"""Psycopg-compatible Uvicorn loop factory, including Python 3.14 on Windows."""
import asyncio
import selectors
import sys


def selector_loop(use_subprocess=False):
    if sys.platform == "win32":
        return asyncio.SelectorEventLoop(selectors.SelectSelector())
    return asyncio.new_event_loop()
