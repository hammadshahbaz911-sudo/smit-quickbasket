"""Vercel FastAPI entrypoint."""

import os

# Vercel Functions have a read-only filesystem except for /tmp.
# Keep SQLite and JSONL logs in /tmp when running on Vercel.
if os.getenv("VERCEL"):
    os.environ.setdefault("DB_PATH", "/tmp/quickbasket.db")
    os.environ.setdefault("LOG_PATH", "/tmp/copilot.jsonl")

from copilot.api import create_app

app = create_app()
