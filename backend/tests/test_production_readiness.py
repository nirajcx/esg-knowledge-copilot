"""Focused tests for BM25 fast-path parity, config bounds, timeouts, health, and safe logs."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from backend.app.core.config import Settings
from backend.app.main import _is_db_timeout, create_app
from ml.inference.retrieval import Index, Source, search_sources


@pytest.mark.parametrize(
    "query",
    [
        "gauge42",
        "scope 1 boiler emissions",
        "What is carbon dioxide equivalent?",
        "GWP",
        "   ",
        "nonexistentwordxyz",
        "retention policy 7 years",
    ],
)
def test_search_sources_matches_index_exactly(query: str):
    sources = [
        Source("a.txt", "1", "meter=gauge42 | site=plant42"),
        Source("b.txt", "2", "Scope 1 covers direct boiler emissions from onsite fuel."),
        Source("c.txt", "3", "Carbon dioxide equivalent (CO2e) normalizes greenhouse gases."),
        Source(
            "d.txt", "4", "Global warming potential (GWP) measures heat trapping over 100 years."
        ),
        Source("e.txt", "5", "Retention policy requires storing calibration logs for 7 years."),
        Source("f.txt", "6", "meter=gauge7 | site=plant7"),
    ]
    assert search_sources(sources, query, limit=4) == Index(sources).search(query, limit=4)


def test_config_rejects_unsafe_defaults_and_sets_pool_timeout(monkeypatch):
    captured = {}

    def fake_create_engine(url, **kwargs):
        captured["kwargs"] = kwargs
        return object()

    monkeypatch.setattr("backend.app.core.config.create_engine", fake_create_engine)
    base = {
        "api_password": "secret-password",
        "jwt_secret": "x" * 32,
    }
    cfg = Settings(**base)
    assert cfg.db_pool_size == 5 and cfg.db_statement_timeout_ms == 10_000
    cfg.connect()
    kw = captured["kwargs"]
    assert kw["pool_size"] == 5
    assert kw["max_overflow"] == 10
    assert kw["pool_timeout"] == 10
    assert kw["pool_recycle"] == 1800
    assert kw["hide_parameters"] is True
    assert kw["connect_args"] == {
        "connect_timeout": 3,
        "options": "-c statement_timeout=10000",
    }

    with pytest.raises(ValidationError):
        Settings(api_password="pw", jwt_secret=" " * 40)
    with pytest.raises(ValidationError):
        Settings(api_password="pw", jwt_secret="a" + " " * 32 + "b")
    with pytest.raises(ValidationError):
        Settings(**base, db_pool_size=0)
    with pytest.raises(ValidationError):
        Settings(**base, db_statement_timeout_ms=10)
    with pytest.raises(ValidationError):
        Settings(**base, db_port=99999)


def test_db_timeout_detection():
    assert _is_db_timeout(PoolTimeoutError("pool exhausted"))
    fake = OperationalError(
        "SELECT 1", {}, Exception("canceling statement due to statement timeout")
    )
    assert _is_db_timeout(fake)
    other = OperationalError("SELECT 1", {}, Exception("connection refused"))
    assert not _is_db_timeout(other)


def test_security_headers_and_secret_free_structured_http_log(caplog):
    app = create_app(Settings(api_password="pw", jwt_secret="s" * 32))
    with caplog.at_level(logging.INFO, logger="esg.http"):
        with TestClient(app) as client:
            resp = client.get(
                "/health/live?token=topsecret",
                headers={"Authorization": "Bearer super-secret-jwt"},
            )
    assert resp.status_code == 200
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["Referrer-Policy"] == "no-referrer"
    assert resp.headers["Cache-Control"] == "no-store"
    assert resp.headers["X-Request-ID"]
    entries = [json.loads(rec.message) for rec in caplog.records if rec.name == "esg.http"]
    assert entries
    entry = entries[-1]
    assert entry["event"] == "http_request" and entry["status"] == 200
    raw = json.dumps(entry)
    assert "topsecret" not in raw and "super-secret-jwt" not in raw
