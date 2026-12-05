$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

$env:TRADINGAGENTS_KOL_DB_PATH = Join-Path $HOME ".tradingagents\kol\local_kol_radar.sqlite"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

@'
import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from src.models import Config
from src.scrapers.kol import KolScraper


async def main():
    cfg = Config.model_validate(json.loads(Path("data/config.json").read_text(encoding="utf-8")))
    if not cfg.sources.kol or not cfg.sources.kol.enabled:
        raise SystemExit("sources.kol is not enabled in data/config.json")

    async with httpx.AsyncClient(timeout=30.0) as client:
        scraper = KolScraper(cfg.sources.kol, client)
        items = await scraper.fetch(datetime.now(timezone.utc) - timedelta(days=7))

    print(f"KOL items: {len(items)}")
    for item in items[:10]:
        print(f"- {item.id}: {item.title} {item.metadata}")


asyncio.run(main())
'@ | python -
