"""TradingAgents KOL SQLite scraper."""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional

import httpx

from .base import BaseScraper
from ..models import ContentItem, KolConfig, SourceType

logger = logging.getLogger(__name__)


class KolScraper(BaseScraper):
    """Scraper that imports TradingAgents KOL signals from SQLite."""

    SOURCE_TYPE = SourceType.KOL
    DEFAULT_DB_PATH = "~/.tradingagents/kol/kol_radar.sqlite"

    def __init__(self, config: KolConfig, http_client: httpx.AsyncClient):
        super().__init__({"kol": config}, http_client)
        self.kol_config = config

    async def fetch(self, since: datetime) -> List[ContentItem]:
        """Fetch KOL signals published after ``since``."""
        if not self.kol_config.enabled:
            return []

        db_path = self._resolve_db_path()
        if not db_path.exists():
            logger.warning("KOL SQLite database not found: %s", db_path)
            return []

        since_utc = self._ensure_utc(since)
        try:
            return await asyncio.to_thread(self._fetch_from_db, db_path, since_utc)
        except sqlite3.Error as exc:
            logger.warning("Error reading KOL SQLite database %s: %s", db_path, exc)
            return []

    def _resolve_db_path(self) -> Path:
        configured = self.kol_config.db_path
        raw_path = configured or os.getenv("TRADINGAGENTS_KOL_DB_PATH") or self.DEFAULT_DB_PATH
        return Path(raw_path).expanduser()

    def _fetch_from_db(self, db_path: Path, since_utc: datetime) -> List[ContentItem]:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT *
                FROM kol_signals
                ORDER BY published_at DESC
                LIMIT ?
                """,
                (self.kol_config.fetch_limit,),
            ).fetchall()
        finally:
            conn.close()

        items: List[ContentItem] = []
        for row in rows:
            item = self._row_to_item(row, since_utc)
            if item is not None:
                items.append(item)
        return items

    def _row_to_item(
        self,
        row: sqlite3.Row,
        since_utc: datetime,
    ) -> Optional[ContentItem]:
        published = self._coerce_datetime(self._get(row, "published_at", "created_at"))
        if published is None or published <= since_utc:
            return None
        review_status = self._clean_text(self._get(row, "review_status"))
        if review_status and review_status != "confirmed":
            return None

        heat_score = self._coerce_float(self._get(row, "kol_heat_score", "heat_score"))
        if heat_score is not None and heat_score < self.kol_config.min_heat_score:
            return None

        signal_id = self._clean_text(self._get(row, "signal_id", "id"))
        if not signal_id:
            return None

        platform = self._clean_text(
            self._get(row, "source_platform", "platform")
        ) or "douyin"
        source_url = self._clean_text(self._get(row, "source_url", "url"))
        if not source_url:
            return None

        symbol = self._clean_text(self._get(row, "symbol"))
        stock_name = self._clean_text(self._get(row, "stock_name", "name"))
        action = self._clean_text(self._get(row, "action"))
        horizon = self._clean_text(self._get(row, "horizon"))
        author = self._clean_text(
            self._get(row, "author_name", "author", "author_id", "kol_name")
        )
        author_score = self._coerce_float(self._get(row, "author_score"))
        extractor_version = self._clean_text(self._get(row, "extractor_version"))
        price_at_post = self._coerce_float(self._get(row, "price_at_post"))
        pct_chg_at_post = self._coerce_float(self._get(row, "pct_chg_at_post"))
        finer_trace = self._json_object(self._get(row, "finer_trace_json"))

        title = self._build_title(stock_name, symbol, action, horizon)
        content = self._build_content(
            self._clean_text(self._get(row, "reason", "summary", "content")),
            self._clean_text(self._get(row, "risk_warning", "risk")),
        )
        metadata = {
            "symbol": symbol,
            "action": action,
            "horizon": horizon,
            "kol_heat_score": heat_score,
            "author_score": author_score,
            "source_platform": platform,
            "extractor_version": extractor_version,
        }
        if "price_at_post" in row.keys():
            metadata.update(
                {
                    "price_at_post": price_at_post,
                    "pct_chg_at_post": pct_chg_at_post,
                    "snapshot_precision": self._clean_text(self._get(row, "snapshot_precision")) or "missing",
                    "intent_id": self._clean_text(self._get(row, "intent_id")),
                    "policy_id": self._clean_text(self._get(row, "policy_id")),
                    "trade_action_id": self._clean_text(self._get(row, "trade_action_id")),
                    "evidence_span_ids": _trace_evidence_ids(finer_trace),
                    "finer_pipeline_status": finer_trace.get("status"),
                }
            )

        try:
            return ContentItem(
                id=self._generate_id("kol", platform, signal_id),
                source_type=self.SOURCE_TYPE,
                title=title,
                url=source_url,
                content=content,
                author=author,
                published_at=published,
                metadata=metadata,
            )
        except Exception as exc:
            logger.warning("Skipping invalid KOL signal %s: %s", signal_id, exc)
            return None

    @staticmethod
    def _get(row: sqlite3.Row, *names: str) -> Any:
        keys = set(row.keys())
        for name in names:
            if name in keys:
                return row[name]
        return None

    @staticmethod
    def _clean_text(value: Any) -> Optional[str]:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @classmethod
    def _build_title(
        cls,
        stock_name: Optional[str],
        symbol: Optional[str],
        action: Optional[str],
        horizon: Optional[str],
    ) -> str:
        subject = stock_name or symbol or "KOL signal"
        if stock_name and symbol:
            subject = f"{stock_name} ({symbol})"
        parts = [subject]
        if action:
            parts[0] = f"{parts[0]} {action}"
        if horizon:
            parts.append(horizon)
        return " / ".join(parts)

    @staticmethod
    def _build_content(reason: Optional[str], risk: Optional[str]) -> Optional[str]:
        if reason and risk:
            return f"{reason}\n\nRisk: {risk}"
        return reason or risk

    @staticmethod
    def _coerce_float(value: Any) -> Optional[float]:
        if value is None or value == "":
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _json_object(value: Any) -> dict:
        if not value:
            return {}
        try:
            import json
            decoded = json.loads(value) if isinstance(value, str) else value
            return decoded if isinstance(decoded, dict) else {}
        except (TypeError, ValueError):
            return {}

    @staticmethod
    def _coerce_datetime(value: Any) -> Optional[datetime]:
        if value is None:
            return None
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            try:
                dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                return None
        else:
            return None
        return KolScraper._ensure_utc(dt)

    @staticmethod
    def _ensure_utc(moment: datetime) -> datetime:
        if moment.tzinfo is None:
            return moment.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc)


def _trace_evidence_ids(trace: dict) -> list[str]:
    actions = trace.get("actions") or []
    if not actions or not isinstance(actions[0], dict):
        return []
    return [str(value) for value in actions[0].get("evidence_span_ids", [])]
