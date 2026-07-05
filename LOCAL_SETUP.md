# Horizon Local Setup

This folder is ready to run locally.

## What is already done

- Repository cloned to this folder.
- `uv` installed at `C:\Users\35230\.local\bin\uv.exe`.
- Python dependencies installed into `.venv`.
- `.env` created with secret placeholders.
- `data/config.json` created with starter AI/news sources.
- Tests passed: `281 passed`.

## Required next step

Open `.env` and fill:

```env
DEEPSEEK_API_KEY=your_real_key_here
```

Then run:

```powershell
powershell -ExecutionPolicy Bypass -File .\run-horizon.ps1
```

Generated summaries are written to:

```text
data\summaries\
```

## Optional keys

- `GITHUB_TOKEN`: recommended if you use many GitHub sources.
- `HORIZON_WEBHOOK_URL`: needed only if webhook push is enabled.
- `EMAIL_PASSWORD`: needed only if email delivery is enabled.
- `APIFY_TOKEN`: needed only if Twitter/X scraping is enabled with Apify.

## Switching AI provider

Edit `data/config.json` and `.env` together:

- OpenAI: `provider` = `openai`, `model` = `gpt-4o-mini` or another model, `api_key_env` = `OPENAI_API_KEY`.
- Gemini: `provider` = `gemini`, `model` = `gemini-2.0-flash`, `api_key_env` = `GOOGLE_API_KEY`.
- Claude: `provider` = `anthropic`, `model` = `claude-3-5-sonnet-20241022`, `api_key_env` = `ANTHROPIC_API_KEY`.
- DashScope: `provider` = `ali`, `model` = `qwen-plus`, `api_key_env` = `DASHSCOPE_API_KEY`.
