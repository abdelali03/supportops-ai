import asyncio

from evaluations.fixtures import providers
from evaluations.run import run


def test_deterministic_evaluation_suite():
    with providers():
        report = asyncio.run(run("fixture", "http://127.0.0.1:8000", ""))
    assert report["executed"] == 12
    assert report["passed"] == report["executed"], report["results"]
    assert report["provider"] == "mocked"
    assert all(item.get("metrics", {}).get("tokens") is None for item in report["results"])
