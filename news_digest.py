#!/usr/bin/env python3
"""24h_pi_lab · Lab #1 — 7:00 AM AI news in 3 lines -> Discord webhook

- Python 3 standard library only (no pip installs)
- Secrets come from environment variables (.env) only. Never write real values
  into code, docs, or screenshots.
- --dry-run : print the message without sending it to Discord
- --force   : send again even if today's message was already sent
"""
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
USER_AGENT = "24h-pi-lab/1.0 (Raspberry Pi news digest)"
STATE_PATH = Path(os.environ.get("STATE_PATH", "state/last_run.json"))
DEFAULT_FEEDS = [
    "https://news.google.com/rss/search?q=AI&hl=en-US&gl=US&ceid=US:en",
    "https://techcrunch.com/category/artificial-intelligence/feed/",
]
DEFAULT_KEYWORDS = "AI,artificial intelligence,ChatGPT,OpenAI,Claude,Gemini,LLM,Anthropic"


def now_kst():
    return dt.datetime.now(KST)


def http_get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.status, res.read()


def http_post_json(url, payload, headers=None, timeout=30):
    data = json.dumps(payload).encode("utf-8")
    h = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.status, res.read()


def strip_tags(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def child_text(item, name):
    """Return a child element's text, ignoring RSS/Atom namespaces."""
    for child in list(item):
        if child.tag.split("}")[-1] == name:
            return strip_tags("".join(child.itertext()))
    return ""


def title_matches(title, keywords):
    """Short ASCII keywords like 'AI' must match a whole word (so 'said' doesn't hit)."""
    low = title.lower()
    for k in keywords:
        kl = k.lower()
        if kl.isascii() and kl.isalnum() and len(kl) <= 3:
            if re.search(rf"(?<![a-z0-9]){re.escape(kl)}(?![a-z0-9])", low):
                return True
        elif kl in low:
            return True
    return False


def fetch_headlines(feeds, keywords, limit=10):
    """Collect titles from RSS/Atom and filter by keyword. Skip failed feeds and keep going."""
    items = []
    seen = set()
    for feed in feeds:
        try:
            _, body = http_get(feed)
            root = ET.fromstring(body)
        except Exception as exc:  # network or XML error: log it and move to the next feed
            print(f"[warn] feed fetch failed: {feed} ({exc})", file=sys.stderr)
            continue
        for item in root.iter():
            if not (item.tag.endswith("item") or item.tag.endswith("entry")):
                continue
            title = child_text(item, "title")
            if not title or title in seen:
                continue
            if keywords and not title_matches(title, keywords):
                continue
            seen.add(title)
            items.append({
                "title": title,
                "link": child_text(item, "link"),
                "pubDate": child_text(item, "pubDate") or child_text(item, "updated"),
            })
            if len(items) >= limit:
                return items
    return items


def summarize_with_llm(headlines):
    """3-line summary via OpenAI-compatible chat/completions. Returns None if no key or on failure."""
    api_url = os.environ.get("LLM_API_URL", "").strip()
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    model = os.environ.get("LLM_MODEL", "").strip()
    if not (api_url and api_key and model) or not headlines:
        return None
    lines = "\n".join(f"- {h['title']}" for h in headlines)
    prompt = (
        "From the AI headlines below, pick the 3 most important stories today "
        "and summarize each in one line of English (20 words or fewer).\n"
        "Use exactly three lines, '1. ...', '2. ...', '3. ...', and nothing else.\n\n"
        f"Headlines:\n{lines}"
    )
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_tokens": 300,
    }
    try:
        _, body = http_post_json(
            api_url, payload, {"Authorization": f"Bearer {api_key}"}
        )
        data = json.loads(body.decode("utf-8"))
        text = data["choices"][0]["message"]["content"].strip()
        picked = [
            ln.strip() for ln in text.splitlines()
            if re.match(r"^\s*[123][.)]\s+", ln)
        ]
        if len(picked) >= 3:
            return picked[:3]
        print(f"[warn] LLM response had a different format; using fallback: {text[:120]!r}", file=sys.stderr)
    except Exception as exc:
        print(f"[warn] LLM summarize failed: {exc}", file=sys.stderr)
    return None


def build_message(headlines, summary):
    today = now_kst().strftime("%Y-%m-%d (%a)")
    if summary:
        body = "\n".join(summary)
        mode = "AI summary"
    else:
        body = "\n".join(f"{i}. {h['title']}" for i, h in enumerate(headlines[:3], 1))
        mode = "3 headlines (fallback mode)"
    return (
        f"☀️ **7:00 AM AI News in 3 Lines** · {today}\n"
        f"{body}\n"
        f"— {mode} · 24h_pi_lab Lab #1"
    )


def already_sent_today():
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return state.get("last_date") == now_kst().strftime("%Y-%m-%d")


def mark_sent():
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state = {
        "last_date": now_kst().strftime("%Y-%m-%d"),
        "sent_at": now_kst().isoformat(timespec="seconds"),
    }
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


def send_discord(webhook_url, content):
    payload = {"content": content[:2000], "allowed_mentions": {"parse": []}}
    status, _ = http_post_json(webhook_url, payload)
    if not 200 <= status < 300:
        raise RuntimeError(f"Discord webhook HTTP {status}")


def main(argv):
    dry_run = "--dry-run" in argv
    force = "--force" in argv
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook_url:
        print("[error] DISCORD_WEBHOOK_URL is empty. Check your .env file.", file=sys.stderr)
        return 2
    if not dry_run and not force and already_sent_today():
        print(f"[skip] Already sent today ({now_kst().strftime('%Y-%m-%d')}). Use --force to resend.")
        return 0

    feeds_text = os.environ.get("RSS_FEEDS", " ".join(DEFAULT_FEEDS)).strip()
    feeds = [u for u in re.split(r"\s+", feeds_text) if u]
    keywords = [
        k.strip()
        for k in os.environ.get("NEWS_KEYWORDS", DEFAULT_KEYWORDS).split(",")
        if k.strip()
    ]
    headlines = fetch_headlines(feeds, keywords)
    if not headlines:
        print("[error] No news collected. Check the RSS URLs and your network.", file=sys.stderr)
        return 1

    summary = summarize_with_llm(headlines[:8])
    message = build_message(headlines, summary)
    mode = "llm" if summary else "fallback"
    print(
        f"[{now_kst().isoformat(timespec='seconds')}] "
        f"headlines={len(headlines)} mode={mode}"
    )

    if dry_run:
        print("----- dry-run (nothing sent) -----")
        print(message)
        return 0

    send_discord(webhook_url, message)
    mark_sent()
    print(f"[{now_kst().isoformat(timespec='seconds')}] sent to Discord OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
