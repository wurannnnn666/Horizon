import json
from pathlib import Path

from src.models import Config


def test_finance_rss_bridge_feeds_are_configured() -> None:
    config_path = Path(__file__).parents[1] / "data" / "config.example.json"
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    config = Config.model_validate(raw)

    feeds = {source.name: source for source in config.sources.rss}
    expected = {
        "财联社电报": "/cls/telegraph",
        "东方财富7x24": "/eastmoney/kuaixun",
        "同花顺7x24": "/ths/kuaixun",
        "金十快讯": "/jin10/flash",
        "华尔街见闻快讯": "/wallstreetcn/live",
    }
    for name, path in expected.items():
        source = feeds[name]
        assert source.enabled is True
        assert str(source.url) == f"http://127.0.0.1:8053{path}"
        assert source.category == "财经快讯"
