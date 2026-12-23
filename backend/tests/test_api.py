"""Fast tests require neither a database nor the optional inference environment."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.services.uploads import temporary_source


@pytest.fixture
def client():
    settings = Settings(_env_file=None, api_password="unused", jwt_secret="x" * 32)
    with TestClient(create_app(settings)) as api:
        yield api


def test_live_and_auth_boundary(client):
    live = client.get("/health/live")
    assert live.status_code == 200
    assert UUID(live.headers["x-request-id"])
    assert live.headers["cache-control"] == "no-store"
    for headers in ({}, {"Authorization": "Bearer invalid"}):
        assert client.get("/api/datasets", headers=headers).status_code == 401
    assert "/api/search" in client.get("/openapi.json").json()["paths"]


def test_no_echo_or_oversized_input(client):
    invalid = client.post(
        "/api/auth/login", json={"username": "name", "password": "hidden", "role": "admin"}
    )
    assert invalid.status_code == 422 and "hidden" not in invalid.text
    assert client.post("/api/auth/login", content=b"x" * 8193).status_code == 413
    assert (
        client.post("/api/auth/login", headers={"Transfer-Encoding": "chunked"}).status_code == 411
    )


@pytest.mark.parametrize(
    "name",
    [
        "../foo.txt",
        r"..\foo.txt",
        ".env",
        "starter_test_questions.csv",
        "logged@example.org.txt",
        "pairs.jsonl",
        "malware.exe",
        "<|role.txt",
    ],
)
def test_invalid_source_paths(name):
    with pytest.raises(ValueError), temporary_source(name, b"test"):
        pytest.fail("Unsafe path accepted")


def test_limits_are_scoped_and_reset(monkeypatch):
    from fastapi import HTTPException

    from backend.app.core.limits import RequestLimits

    limits = RequestLimits()
    monkeypatch.setattr("backend.app.core.limits.time.monotonic", lambda: 65)
    limits.check("user", "a", 1)
    limits.check("user", "b", 1)
    limits.check("tenant", "a", 1)
    with pytest.raises(HTTPException) as caught:
        limits.check("user", "a", 1)
    assert caught.value.status_code == 429 and caught.value.headers["Retry-After"] == "55"
    monkeypatch.setattr("backend.app.core.limits.time.monotonic", lambda: 121)
    limits.check("user", "a", 1)


@pytest.mark.parametrize(
    "overrides", [{"exp": 1}, {"iss": "wrong"}, {"aud": "wrong"}, {"sub": "bad-id"}]
)
def test_invalid_claims_never_reach_database(client, overrides):
    import time

    import jwt

    from backend.app.api.auth import AUDIENCE, ISSUER

    now = int(time.time())
    claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": str(UUID(int=1)), "iat": now, "exp": now + 60}
    token = jwt.encode(claims | overrides, "x" * 32, algorithm="HS256")
    assert (
        client.get("/api/auth/me", headers={"Authorization": "Bearer " + token}).status_code == 401
    )
