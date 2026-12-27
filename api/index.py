"""Vercel FastAPI entrypoint."""

from copilot.api import create_app

app = create_app()
