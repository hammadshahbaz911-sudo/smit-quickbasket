"""Tests for the Vercel FastAPI entrypoint."""

from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from copilot.api import create_app


def test_vercel_entrypoint_exports_created_app(monkeypatch) -> None:
    import copilot.api

    monkeypatch.delenv("DB_PATH", raising=False)
    monkeypatch.delenv("LOG_PATH", raising=False)
    sentinel = object()
    monkeypatch.setattr(copilot.api, "create_app", lambda: sentinel)
    sys.modules.pop("api.index", None)

    entrypoint = importlib.import_module("api.index")

    assert entrypoint.app is sentinel
    assert os.environ["DB_PATH"] == "/tmp/quickbasket.db"
    assert os.environ["LOG_PATH"] == "/tmp/copilot.jsonl"


def test_vercel_config_bundles_runtime_data_files() -> None:
    cfg = json.loads(Path("vercel.json").read_text(encoding="utf-8"))
    fn = cfg["functions"]["api/index.py"]
    includes = fn["includeFiles"]
    assert "data/**" in includes


def test_app_can_start_without_ai_settings(monkeypatch, tmp_path) -> None:
    for key in (
        "MODEL",
        "GOOGLE_API_KEY",
        "REQUESTY_API_KEY",
        "REQUESTY_BASE_URL",
        "STORE_TODAY",
        "EMBEDDING_MODEL",
        "EMBEDDING_DIM",
        "PINECONE_API_KEY",
        "PINECONE_INDEX",
        "MIN_SCORE",
        "MAX_MESSAGES_PER_10_MIN",
        "FRONTEND_ORIGIN",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "qb.db"))
    monkeypatch.setenv("LOG_PATH", str(tmp_path / "log.jsonl"))

    client = TestClient(create_app())

    assert client.get("/api/health").json() == {"status": "ok"}
    login = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"})
    assert login.status_code == 200
    token = login.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/tickets", headers=headers).json() == {"tickets": []}

    chat = client.post("/api/chat", headers=headers, json={"chat_id": "c1", "message": "hello"})
    assert chat.status_code == 503
    assert "not configured" in chat.json()["detail"].lower()

    details = client.get("/api/health?details=1").json()
    checks = details["checks"]
    assert checks["customers_loaded"] is True
    assert checks["data_files"]["customers.json"] is True
    assert "MODEL" in checks["missing_env"]
    assert "PINECONE_API_KEY" in checks["missing_env"]


def test_login_returns_503_when_customers_data_is_missing(monkeypatch, tmp_path) -> None:
    import copilot.api

    monkeypatch.setenv("DB_PATH", str(tmp_path / "qb.db"))
    monkeypatch.setenv("LOG_PATH", str(tmp_path / "log.jsonl"))

    def _boom(*args, **kwargs):
        raise FileNotFoundError("data/customers.json")

    monkeypatch.setattr(copilot.api, "load_customers", _boom)
    client = TestClient(create_app(), raise_server_exceptions=False)
    r = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"})
    assert r.status_code == 503
    assert "configuration error" in r.json()["detail"].lower()
