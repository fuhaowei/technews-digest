#!/usr/bin/env bash
# One-command setup for technews-digest on a fresh machine.
#   ./install.sh          venv + deps + .env scaffold
#   ./install.sh --cron   also install the daily 8:30 cron job
set -euo pipefail
cd "$(dirname "$0")"

# 1. Python venv + deps
if ! python3 -m venv .venv 2>/dev/null; then
  echo "Could not create a virtualenv. On Debian/Ubuntu run:" >&2
  echo "  sudo apt install -y python3-venv" >&2
  exit 1
fi
./.venv/bin/pip install -q -r requirements.txt

# 2. .env scaffold
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from template — edit it with your TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID."
fi

# 3. Optional cron (daily 08:30 — set CRON_TZ in your crontab for a timezone)
if [ "${1:-}" = "--cron" ]; then
  DIR="$(pwd)"
  LINE="30 8 * * * $DIR/run.sh >> $DIR/digest.log 2>&1"
  ( crontab -l 2>/dev/null; echo "$LINE" ) | awk '!seen[$0]++' | crontab -
  echo "Cron installed:"
  echo "  $LINE"
fi

echo "Done. Next: edit .env, then ./run.sh --check && ./run.sh"
