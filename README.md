# pi-news-digest

Minimal 24/7 Raspberry Pi AI news digest script — runs on cron with near-zero cost.

## What it does

1. Fetches AI headlines from RSS/Atom feeds (Google News RSS and TechCrunch AI by default).
2. Filters titles by keywords.
3. Builds a 3-line digest — an LLM summary through any OpenAI-compatible `chat/completions` endpoint, or the top 3 headlines as a fallback when no LLM key is set.
4. Posts it to a Discord webhook.
5. Runs once a day from cron; a small state file prevents sending twice on the same day.

Python 3 standard library only — no `pip install` needed.

## Files

| File | Purpose |
|---|---|
| `news_digest.py` | The script |
| `.env.example` | Environment variables (copy to `.env`) |
| `cron.example` | Example crontab line |

## Quickstart (Raspberry Pi 5 / Debian)

Requirements: Python 3.7+ (standard library only), a Discord webhook URL.

```bash
sudo apt update && sudo apt install -y python3 git
git clone https://github.com/24h-pi-lab/pi-news-digest.git
cd pi-news-digest
cp .env.example .env
nano .env   # set DISCORD_WEBHOOK_URL (at least)
```

Dry run — prints the message, sends nothing:

```bash
set -a; . ./.env; set +a
python3 news_digest.py --dry-run
```

Send for real:

```bash
set -a; . ./.env; set +a
python3 news_digest.py
```

### Environment variables

| Variable | Required | Default | Notes |
|---|---|---|---|
| `DISCORD_WEBHOOK_URL` | yes | — | Discord → Server Settings → Integrations → Webhooks → New Webhook |
| `RSS_FEEDS` | no | Google News RSS (`q=AI`) + TechCrunch AI | Space-separated feed URLs; quote the value if it contains `&` |
| `NEWS_KEYWORDS` | no | `AI,artificial intelligence,ChatGPT,OpenAI,Claude,Gemini,LLM,Anthropic` | Comma-separated, case-insensitive |
| `LLM_API_URL` | no | — | OpenAI-compatible `/v1/chat/completions` URL |
| `LLM_API_KEY` | no | — | API key for the above |
| `LLM_MODEL` | no | — | Model name |
| `STATE_PATH` | no | `state/last_run.json` | Duplicate-send guard |

LLM summarization is used only when all three `LLM_*` variables are set; otherwise the script falls back to the top 3 headlines.

## Cron schedule

See `cron.example`. For 7:00 AM every day:

```cron
0 7 * * * cd /home/pi/pi-news-digest && set -a && . ./.env && set +a && /usr/bin/python3 news_digest.py >> digest.log 2>&1
```

Cron uses the system timezone — check with `timedatectl` (for KST: `sudo timedatectl set-timezone Asia/Seoul`).

Flags:

- `--dry-run` — print the message without sending.
- `--force` — send again even if today's message was already sent.

## Notes

- Keep `.env` in `.gitignore`; never commit real keys or webhook URLs.
- If a feed fails, the script logs a warning to stderr and moves on to the next one.

---

Guide: https://litt.ly/24h.pi.lab
