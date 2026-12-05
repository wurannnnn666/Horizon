from __future__ import annotations

import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
from rich.console import Console

from src.models import (
    AIConfig,
    Config,
    ContentItem,
    FilteringConfig,
    KolConfig,
    SourceType,
    SourcesConfig,
)
from src.orchestrator import HorizonOrchestrator
from src.scrapers.kol import KolScraper


def _create_kol_db(path) -> None:
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE kol_signals (
            signal_id TEXT PRIMARY KEY,
            author_id TEXT,
            author_name TEXT,
            source_platform TEXT,
            symbol TEXT,
            stock_name TEXT,
            action TEXT,
            horizon TEXT,
            reason TEXT,
            risk_warning TEXT,
            source_url TEXT,
            published_at TEXT,
            kol_heat_score REAL,
            author_score REAL,
            extractor_version TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def _insert_signal(
    path,
    *,
    signal_id: str,
    published_at: datetime,
    heat: float = 88.0,
    symbol: str = "300750",
) -> None:
    conn = sqlite3.connect(path)
    conn.execute(
        """
        INSERT INTO kol_signals (
            signal_id, author_id, author_name, source_platform, symbol, stock_name,
            action, horizon, reason, risk_warning, source_url, published_at,
            kol_heat_score, author_score, extractor_version
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            signal_id,
            "teacher_a",
            "Teacher A",
            "douyin",
            symbol,
            "CATL",
            "buy",
            "short",
            "Momentum improving",
            "Crowded trade risk",
            f"https://www.douyin.com/video/{signal_id}",
            published_at.isoformat(),
            heat,
            76.5,
            "v1",
        ),
    )
    conn.commit()
    conn.close()


def test_source_type_and_sources_config_support_kol(tmp_path) -> None:
    db_path = tmp_path / "kol.sqlite"

    sources = SourcesConfig(kol={"db_path": str(db_path), "fetch_limit": 3})

    assert SourceType.KOL.value == "kol"
    assert isinstance(sources.kol, KolConfig)
    assert sources.kol.db_path == str(db_path)
    assert sources.kol.fetch_limit == 3


def test_kol_scraper_maps_recent_sqlite_signals_to_content_items(tmp_path) -> None:
    db_path = tmp_path / "kol.sqlite"
    _create_kol_db(db_path)
    now = datetime(2026, 7, 5, 9, 30, tzinfo=timezone.utc)
    _insert_signal(db_path, signal_id="sig-new", published_at=now, heat=91.0)
    _insert_signal(
        db_path,
        signal_id="sig-old",
        published_at=now - timedelta(days=2),
        heat=95.0,
    )
    _insert_signal(
        db_path,
        signal_id="sig-cold",
        published_at=now,
        heat=10.0,
        symbol="600519",
    )
    config = KolConfig(db_path=str(db_path), fetch_limit=10, min_heat_score=50.0)
    scraper = KolScraper(config, httpx.AsyncClient())

    items = asyncio.run(scraper.fetch(now - timedelta(hours=1)))

    assert len(items) == 1
    item = items[0]
    assert item.id == "kol:douyin:sig-new"
    assert item.source_type == SourceType.KOL
    assert item.title == "CATL (300750) buy / short"
    assert item.content == "Momentum improving\n\nRisk: Crowded trade risk"
    assert item.author == "Teacher A"
    assert item.published_at == now
    assert str(item.url) == "https://www.douyin.com/video/sig-new"
    assert item.metadata == {
        "symbol": "300750",
        "action": "buy",
        "horizon": "short",
        "kol_heat_score": 91.0,
        "author_score": 76.5,
        "source_platform": "douyin",
        "extractor_version": "v1",
    }


def test_kol_scraper_uses_env_db_path_when_config_path_is_unset(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "env-kol.sqlite"
    _create_kol_db(db_path)
    now = datetime(2026, 7, 5, 9, 30, tzinfo=timezone.utc)
    _insert_signal(db_path, signal_id="sig-env", published_at=now)
    monkeypatch.setenv("TRADINGAGENTS_KOL_DB_PATH", str(db_path))

    scraper = KolScraper(KolConfig(), httpx.AsyncClient())

    items = asyncio.run(scraper.fetch(now - timedelta(hours=1)))
    assert [item.id for item in items] == ["kol:douyin:sig-env"]


def test_kol_scraper_preserves_metadata_shape_when_scores_are_missing(tmp_path) -> None:
    db_path = tmp_path / "minimal-kol.sqlite"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE kol_signals (
            signal_id TEXT PRIMARY KEY,
            author_id TEXT,
            platform TEXT,
            symbol TEXT,
            stock_name TEXT,
            action TEXT,
            horizon TEXT,
            reason TEXT,
            risk_warning TEXT,
            source_url TEXT,
            published_at TEXT,
            extractor_version TEXT
        )
        """
    )
    now = datetime(2026, 7, 5, 9, 30, tzinfo=timezone.utc)
    conn.execute(
        """
        INSERT INTO kol_signals (
            signal_id, author_id, platform, symbol, stock_name, action, horizon,
            reason, risk_warning, source_url, published_at, extractor_version
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "sig-min",
            "teacher_a",
            "douyin",
            "300750",
            "CATL",
            "watch",
            "short",
            "Watch list",
            "",
            "https://www.douyin.com/video/sig-min",
            now.isoformat(),
            "v1",
        ),
    )
    conn.commit()
    conn.close()

    scraper = KolScraper(KolConfig(db_path=str(db_path)), httpx.AsyncClient())

    items = asyncio.run(scraper.fetch(now - timedelta(hours=1)))

    assert len(items) == 1
    assert items[0].metadata["kol_heat_score"] is None
    assert items[0].metadata["author_score"] is None
    assert items[0].metadata["source_platform"] == "douyin"


def test_kol_scraper_exports_market_and_finer_trace_metadata(tmp_path) -> None:
    db_path = tmp_path / "trace.sqlite"
    _create_kol_db(db_path)
    now = datetime(2026, 7, 5, 9, 30, tzinfo=timezone.utc)
    conn = sqlite3.connect(db_path)
    for name, declaration in (
        ("review_status", "TEXT"),
        ("price_at_post", "REAL"),
        ("pct_chg_at_post", "REAL"),
        ("snapshot_precision", "TEXT"),
        ("intent_id", "TEXT"),
        ("policy_id", "TEXT"),
        ("trade_action_id", "TEXT"),
        ("finer_trace_json", "TEXT"),
    ):
        conn.execute(f"ALTER TABLE kol_signals ADD COLUMN {name} {declaration}")
    conn.commit()
    _insert_signal(db_path, signal_id="trace-signal", published_at=now)
    conn.execute(
        """
        UPDATE kol_signals
        SET review_status = 'confirmed', price_at_post = 101.5,
            pct_chg_at_post = 0.015, snapshot_precision = 'daily_close',
            intent_id = 'intent-1', policy_id = 'policy-1',
            trade_action_id = 'action-1',
            finer_trace_json = '{"status":"complete","actions":[{"evidence_span_ids":["span-1"]}]}'
        WHERE signal_id = 'trace-signal'
        """
    )
    conn.commit()
    conn.close()

    scraper = KolScraper(KolConfig(db_path=str(db_path)), httpx.AsyncClient())
    items = asyncio.run(scraper.fetch(now - timedelta(hours=1)))

    assert len(items) == 1
    assert items[0].metadata["price_at_post"] == 101.5
    assert items[0].metadata["snapshot_precision"] == "daily_close"
    assert items[0].metadata["intent_id"] == "intent-1"
    assert items[0].metadata["evidence_span_ids"] == ["span-1"]


def test_kol_scraper_returns_empty_when_disabled_or_missing_db(tmp_path) -> None:
    missing = tmp_path / "missing.sqlite"

    disabled = KolScraper(KolConfig(enabled=False, db_path=str(missing)), httpx.AsyncClient())
    enabled_missing = KolScraper(KolConfig(db_path=str(missing)), httpx.AsyncClient())

    assert asyncio.run(disabled.fetch(datetime.now(timezone.utc))) == []
    assert asyncio.run(enabled_missing.fetch(datetime.now(timezone.utc))) == []


def test_orchestrator_fetch_all_sources_includes_enabled_kol(monkeypatch) -> None:
    config = Config(
        ai=AIConfig(provider="openai", model="test", api_key_env="TEST_API_KEY"),
        sources=SourcesConfig(
            hackernews={"enabled": False},
            reddit={"enabled": False},
            telegram={"enabled": False},
            kol=KolConfig(db_path="unused.sqlite"),
        ),
        filtering=FilteringConfig(),
    )
    orchestrator = HorizonOrchestrator.__new__(HorizonOrchestrator)
    orchestrator.config = config
    orchestrator.storage = SimpleNamespace()
    orchestrator.console = Console(record=True)
    since = datetime(2026, 7, 5, tzinfo=timezone.utc)
    expected_item = ContentItem(
        id="kol:douyin:sig-orch",
        source_type=SourceType.KOL,
        title="KOL signal",
        url="https://www.douyin.com/video/sig-orch",
        published_at=since,
        metadata={"source_platform": "douyin"},
    )

    class FakeKolScraper:
        def __init__(self, kol_config, client):
            self.kol_config = kol_config
            self.client = client

        async def fetch(self, fetch_since):
            assert fetch_since == since
            return [expected_item]

    monkeypatch.setattr("src.orchestrator.KolScraper", FakeKolScraper)

    items = asyncio.run(orchestrator.fetch_all_sources(since))

    assert items == [expected_item]
    assert "Fetching from KOL" in orchestrator.console.export_text()
