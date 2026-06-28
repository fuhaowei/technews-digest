# technews-digest

A daily Telegram digest of quality tech & ML blogs. Each morning it sends the
**newest posts** plus a couple of **random ones from the archives** — no LLM, no
API key, pure RSS, delivered through a Telegram bot.

```
RSS feeds ──▶ dedupe vs state ──┬─ newest unseen posts (max 1 per blog)
                                └─ random posts (from anywhere in the archives)
                                          │
                          Telegram bot ◀──┘  (direct sendMessage)
```

## Deploy on any VPS

```sh
git clone https://github.com/fuhaowei/technews-digest.git
cd technews-digest

./install.sh --cron        # venv + deps + .env scaffold + daily 08:30 cron
nano .env                  # add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID

./run.sh --check           # validate every feed
./run.sh                   # send today's digest now
```

That's it — the cron then sends it daily. `install.sh` without `--cron` just sets
up the venv and `.env` (schedule it yourself). On a fresh Debian/Ubuntu box you
may first need `sudo apt install -y python3-venv`.

### Getting the two secrets
- **`TELEGRAM_BOT_TOKEN`** — from [@BotFather](https://t.me/BotFather): `/mybots` → your bot → *API Token*.
- **`TELEGRAM_CHAT_ID`** — message your bot, then open
  `https://api.telegram.org/bot<TOKEN>/getUpdates` and read `result[].message.chat.id`.

## Configure

Everything lives in **`feeds.yaml`**:
- `blogs` — the curated list (name, site, RSS url). Add/remove freely.
- `new_count` / `random_count` — how many of each to send (default 3 + 2).
- `lookback_days` — a post counts as "new" if published within this many days.

## How it works
- `digest.py` fetches each feed, drops anything already in `state.json`, picks the
  newest unseen posts (one per blog so a chatty blog can't dominate) plus a random
  handful, formats an HTML message, and POSTs it to Telegram's `sendMessage`.
- `run.sh` is a thin wrapper: load `.env`, run `digest.py` in the venv.
- State (`state.json`) records only the posts actually sent in the "new" section,
  so a backlog drains a few per day and nothing repeats.

## Commands
| Command | Effect |
|---|---|
| `./run.sh --check` | Validate feeds, print item counts |
| `./run.sh --dry-run` | Build the digest and print it — no send, no state change |
| `./run.sh` | Send to Telegram and record what was sent |

## Notes
- No Anthropic / OpenAI / any LLM — selection is purely newest-unseen + random.
- Too sparse? add blogs or raise `lookback_days`. Too noisy? trim `blogs` or lower `new_count`.
- Stateless per run, so a weekly cron (`0 8 * * 1`) just batches a week — no code change.
