from app.tools.analytics_tools import get_return_statistics

def test_analytics_tool_schema():
    assert get_return_statistics.name == "get_return_statistics"
    assert "days" in get_return_statistics.args
