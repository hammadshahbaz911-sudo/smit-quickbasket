"""Tests for the Vercel FastAPI entrypoint."""

from __future__ import annotations

import importlib
import sys


def test_vercel_entrypoint_exports_created_app(monkeypatch) -> None:
    import copilot.api

    sentinel = object()
    monkeypatch.setattr(copilot.api, "create_app", lambda: sentinel)
    sys.modules.pop("api.index", None)

    entrypoint = importlib.import_module("api.index")

    assert entrypoint.app is sentinel
