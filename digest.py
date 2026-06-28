#!/usr/bin/env python3
"""
technews-digest — a daily Telegram digest of quality tech/ML blogs.

Each run sends the N newest unseen posts plus a couple of random ones from
anywhere in the blogs' archives. No LLM, no API key — pure RSS, delivered
through the Telegram bot.

Usage:
    python digest.py            # fetch, send to Telegram, record what was sent
    python digest.py --dry-run  # build the digest and print it (no send, no state)
    python digest.py --check    # validate every feed and print a health report

Config: feeds.yaml. Secrets come from the environment (TELEGRAM_BOT_TOKEN,
TELEGRAM_CHAT_ID) — on the server these are sourced from /root/.openclaw/.env
by run.sh.
"""

import argparse
import html
import json
import os
import random
import re
import sys
import time
from pathlib import Path

import feedparser
import requests
import yaml

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).with_name(".env"))
except ImportError:
    pass  # optional; env vars may already be set

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "feeds.yaml"
STATE_PATH = HERE / "state.json"
MAX_SEEN = 8000
TELEGRAM_LIMIT = 4096


# ── config / state ───────────────────────────────────────────────────────
def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def load_state() -> set:
    if STATE_PATH.exists():
        return set(json.loads(STATE_PATH.read_text()).get("seen", []))
    return set()


def save_state(seen: set) -> None:
    STATE_PATH.write_text(json.dumps({"seen": list(seen)[-MAX_SEEN:]}))


# ── fetching ─────────────────────────────────────────────────────────────
def clean(text: str, limit: int = 300) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def fetch_feed(blog: dict, lookback_days: int):
    """Return (items, error). Each item carries a timestamp and a `recent` flag."""
    cutoff = time.time() - lookback_days * 86400
    parsed = feedparser.parse(blog["url"])
    if parsed.bozo and not parsed.entries:
        return [], f"{type(parsed.bozo_exception).__name__}: {parsed.bozo_exception}"

    items = []
    for e in parsed.entries:
        ts = e.get("published_parsed") or e.get("updated_parsed")
        tsf = time.mktime(ts) if ts else 0.0
        items.append({
            "id": e.get("id") or e.get("link") or e.get("title", ""),
            "title": clean(e.get("title", "(untitled)")),
            "url": e.get("link", ""),
            "source": blog["name"],
            "site": blog.get("site", ""),
            "ts": tsf,
            "recent": tsf >= cutoff,
        })
    return items, None


def fetch_all(cfg: dict):
    items = []
    for blog in cfg["blogs"]:
        feed_items, err = fetch_feed(blog, cfg["lookback_days"])
        if err:
            print(f"  warn: {blog['name']} failed: {err}", file=sys.stderr)
            continue
        items.extend(feed_items)
    return items


# ── message building / sending ───────────────────────────────────────────
def esc(s: str) -> str:
    return html.escape(s, quote=False)


def line(it: dict) -> str:
    blog = f'<a href="{esc(it["site"])}">{esc(it["source"])}</a>' if it["site"] else esc(it["source"])
    return f'• <a href="{esc(it["url"])}">{esc(it["title"])}</a> — {blog}'


def build_message(new_picks: list, rand_picks: list) -> str:
    today = time.strftime("%a, %b %d")
    lines = [f"<b>📰 Tech digest — {today}</b>", "", "🆕 <b>New posts</b>"]
    if new_picks:
        lines += [line(it) for it in new_picks]
    else:
        lines.append("• Nothing new today.")
    if rand_picks:
        lines += ["", "🎲 <b>From the archives</b>"]
        lines += [line(it) for it in rand_picks]
    return "\n".join(lines)


def chunk(text: str, limit: int = TELEGRAM_LIMIT):
    out, cur = [], ""
    for ln in text.split("\n"):
        if len(cur) + len(ln) + 1 > limit:
            out.append(cur)
            cur = ln
        else:
            cur = f"{cur}\n{ln}" if cur else ln
    if cur:
        out.append(cur)
    return out


def send_telegram(text: str) -> None:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    for part in chunk(text):
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": part,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=30,
        )
        if not r.ok:
            sys.exit(f"Telegram error {r.status_code}: {r.text}")
        time.sleep(0.5)


# ── commands ─────────────────────────────────────────────────────────────
def cmd_check(cfg: dict) -> None:
    print("Feed health check:\n")
    for blog in cfg["blogs"]:
        items, err = fetch_feed(blog, cfg["lookback_days"])
        if err:
            print(f"  ✗ {blog['name']:<26} ERROR — {err}")
        else:
            recent = sum(1 for it in items if it["recent"])
            print(f"  ✓ {blog['name']:<26} {len(items)} items ({recent} in last {cfg['lookback_days']}d)")


def pick_diverse(pool: list, n: int) -> list:
    """Pick up to n items, preferring one-per-blog so a chatty blog can't
    dominate. Falls back to filling from the rest if fewer than n blogs posted.
    `pool` must already be sorted best-first (here: newest-first)."""
    picks, used = [], set()
    for it in pool:
        if len(picks) >= n:
            break
        if it["source"] not in used:
            picks.append(it)
            used.add(it["source"])
    if len(picks) < n:  # not enough distinct blogs — fill with the next newest
        for it in pool:
            if len(picks) >= n:
                break
            if it not in picks:
                picks.append(it)
    return picks


def run(cfg: dict, dry_run: bool) -> None:
    seen = load_state()
    all_items = fetch_all(cfg)

    # newest posts that are recent AND not seen before, at most one per blog
    new_pool = [it for it in all_items if it["recent"] and it["id"] not in seen]
    new_pool.sort(key=lambda x: x["ts"], reverse=True)
    new_picks = pick_diverse(new_pool, cfg["new_count"])

    # 2 random posts from anywhere in the archives (excluding today's new picks)
    chosen = {it["id"] for it in new_picks}
    pool = [it for it in all_items if it["id"] not in chosen]
    rand_picks = random.sample(pool, min(cfg["random_count"], len(pool))) if pool else []

    message = build_message(new_picks, rand_picks)
    print(f"\n{len(new_picks)} new + {len(rand_picks)} random "
          f"(from {len(all_items)} items across {len(cfg['blogs'])} blogs)\n")

    if dry_run:
        print(message)
        print("\n[dry-run: not sending, not saving state]")
        return

    send_telegram(message)
    save_state(seen | chosen)   # only mark the posts we actually sent as "new"
    print("Sent ✓")


def main() -> None:
    ap = argparse.ArgumentParser(description="Daily tech-blog digest → Telegram")
    ap.add_argument("--check", action="store_true", help="validate feeds and exit")
    ap.add_argument("--dry-run", action="store_true", help="build digest, print, don't send")
    args = ap.parse_args()

    cfg = load_config()
    if args.check:
        cmd_check(cfg)
    else:
        run(cfg, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
