#!/usr/bin/env bash
# Load .env sitting next to this script, then run the digest in its venv.
# Portable: works wherever the repo is checked out (no hardcoded paths).
cd "$(dirname "$0")"
set -a; [ -f .env ] && . ./.env; set +a
exec .venv/bin/python digest.py "$@"
