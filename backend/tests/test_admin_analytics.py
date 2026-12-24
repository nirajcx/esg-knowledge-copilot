"""Authorization, PostgreSQL RLS and aggregation tests for admin analytics."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.app.api.auth import identify
from backend.app.db.models import Account, ChatUsageEvent, SourceFile, TrainingRun
from backend.app.services import studio
from backend.app.workers.ingest import run_one
from backend.tests.test_postgres import dataset, signin
from backend.tests.test_postgres import platform as platform
from backend.tests.test_postgres import pytestmark as db_only


def _new_chat(client, headers, title="Analytics chat"):
    res = client.post("/api/conversations", headers=headers, json={"title": title})
    assert res.status_code == 201
    return "/api/conversations/" + res.json()["id"]


@db_only
def test_admin_analytics_rls_aggregation_filters_and_pagination(platform, monkeypatch):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"global holdout"})
    client, owner, worker, _ = platform
    admin = signin(platform)
    analyst = signin(platform, "northwind.analyst")
    other_admin = signin(platform, "contoso.admin")
    admin_id = UUID(client.get("/api/auth/me", headers=admin).json()["id"])
    analyst_id = UUID(client.get("/api/auth/me", headers=analyst).json()["id"])

    # RBAC: analyst cannot call /api/analytics/admin and RLS blocks raw telemetry reads.
    assert client.get("/api/analytics/admin", headers=analyst).status_code == 403
    for dates in (
        {"end_date": "9999-12-31"},
        {"end_date": "0001-01-01"},
        {"start_date": "2024-01-01", "end_date": "2025-01-01"},
    ):
        assert client.get("/api/analytics/admin", headers=admin, params=dates).status_code == 422
    # Invalid date ranges rejected (422).
    assert (
        client.get(
            "/api/analytics/admin",
            headers=admin,
            params={"start_date": "2026-12-20", "end_date": "2026-12-10"},
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/analytics/admin",
            headers=admin,
            params={"start_date": "2024-01-01", "end_date": "2026-12-01"},
        ).status_code
        == 422
    )

    # Meaningful empty state for an untouched past window.
    empty = client.get(
        "/api/analytics/admin",
        headers=admin,
        params={"start_date": "2025-01-01", "end_date": "2025-01-07"},
    )
    assert empty.status_code == 200, empty.text
    e_data = empty.json()
    assert e_data["summary"]["total_questions"] == 0
    assert e_data["summary"]["median_latency_ms"] is None
    assert e_data["summary"]["p95_latency_ms"] is None
    assert e_data["daily_trends"] == []
    assert e_data["scope"]["raw_chat_text_exposed"] is False

    # Seed datasets and chat turns with a distinct private marker string.
    staff_ds = dataset(client, admin, "staff")
    fin_ds = dataset(client, admin, "finance")
    secret_phrase = "UNIQUE_PRIVATE_PROMPT_PHRASE_9B"
    chat_a = _new_chat(client, analyst)
    msg_a = client.post(
        chat_a + "/messages",
        headers=analyst,
        json={"question": f"Tell me about {secret_phrase}?"},
    ).json()
    assert (
        client.post(
            f"/api/messages/{msg_a['message_id']}/feedback",
            headers=analyst,
            json={"rating": "down", "category": "missing_information", "reason": "Add details."},
        ).status_code
        == 200
    )

    feedback_url = f"/api/messages/{msg_a['message_id']}/feedback"
    assert client.post(feedback_url, headers=analyst, json={"rating": "up"}).status_code == 200
    ratings = client.get("/api/analytics/admin", headers=admin).json()["feedback"]
    assert ratings["by_rating"] == {"up": 1, "down": 0}
    assert ratings["unresolved_total"] == 0
    assert not client.get("/api/feedback?status=all", headers=admin).json()
    assert (
        client.post(
            feedback_url,
            headers=analyst,
            json={"rating": "down", "category": "missing_information"},
        ).status_code
        == 200
    )
    # Insert deterministic telemetry rows across two UTC days (1 generator, 2 deterministic).
    now = datetime.now(UTC)
    yesterday = now - timedelta(days=1)
    with Session(owner) as db, db.begin():
        tenant_id = db.get(Account, admin_id).tenant_id
        db.add_all(
            [
                ChatUsageEvent(
                    tenant_id=tenant_id,
                    user_id=admin_id,
                    status="answered",
                    serving_mode="shared_model",
                    used_generator=True,
                    latency_ms=400,
                    created_at=now,
                ),
                ChatUsageEvent(
                    tenant_id=tenant_id,
                    user_id=admin_id,
                    status="partial",
                    serving_mode="extractive_only",
                    used_generator=False,
                    latency_ms=100,
                    created_at=yesterday,
                ),
                ChatUsageEvent(
                    tenant_id=tenant_id,
                    user_id=analyst_id,
                    status="needs_clarification",
                    serving_mode="guard",
                    used_generator=False,
                    latency_ms=200,
                    created_at=yesterday,
                ),
            ]
        )

    # Analyst STILL sees 0 rows in chat_usage_events at SQL RLS layer!
    with Session(client.app.state.engine) as db, db.begin():
        identify(db, analyst_id)
        assert db.scalars(select(ChatUsageEvent)).all() == []

    # Create 2 failed ingestion jobs (1 staff, 1 finance) and 1 ready source.
    for ds_id, fname, body in (
        (staff_ds, "ok.txt", "Clean staff evidence statement."),
        (staff_ds, "bad_staff.txt", "Triggers failure."),
        (fin_ds, "bad_fin.txt", "Triggers finance failure."),
    ):
        job = client.post(
            f"/api/datasets/{ds_id}/files",
            headers=admin,
            files={"file": (fname, body)},
        ).json()
        if fname.startswith("bad_"):
            with Session(owner) as db, db.begin():
                src = db.get(SourceFile, UUID(job["id"]))
                src.status = "failed"
                src.attempts = 3
                src.error = "Parser failed"
        else:
            assert run_one(worker)

    # Create 1 training run with checkpoint + failure + recovery history in staff.
    client.post(
        f"/api/studio/{staff_ds}/reserve",
        headers=admin,
        json={"questions": ["Analytics test one?", "Analytics test two?"]},
    )
    with Session(owner) as db, db.begin():
        tenant_id = db.get(Account, admin_id).tenant_id
        db.add(
            TrainingRun(
                tenant_id=tenant_id,
                dataset_id=UUID(staff_ds),
                owner_id=admin_id,
                version=1,
                snapshot={"pack": {}, "lineage": []},
                digest="a" * 64,
                settings={"provider": "colab", "preset": "conservative", "steps": 12},
                status="candidate",
                report={"seconds": 30.5, "losses": [0.4] * 12, "resumed_from_step": 10},
                events=[
                    {
                        "actor": str(admin_id),
                        "action": "checkpoint · 10 updates",
                        "time": now.isoformat(),
                    },
                    {
                        "actor": str(admin_id),
                        "action": "failure · colab_runtime_disconnected",
                        "time": now.isoformat(),
                    },
                ],
            )
        )

    # Fetch tenant-wide analytics as full northwind admin.
    res = client.get(
        "/api/analytics/admin",
        headers=admin,
        params={
            "start_date": (now.date() - timedelta(days=2)).isoformat(),
            "end_date": now.date().isoformat(),
            "failures_limit": 1,
            "failures_offset": 0,
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert secret_phrase not in json.dumps(data)
    assert data["summary"]["total_questions"] >= 4
    assert data["summary"]["active_users"] == 2
    assert data["summary"]["generator_calls"] == 1
    assert data["summary"]["deterministic_calls"] == data["summary"]["total_questions"] - 1
    assert data["summary"]["median_latency_ms"] is not None
    assert data["summary"]["p95_latency_ms"] is not None
    assert data["status_distribution"]["answered"] >= 1
    assert data["status_distribution"]["partial"] >= 1
    assert data["status_distribution"]["needs_clarification"] >= 1
    assert len(data["daily_trends"]) >= 2
    assert data["feedback"]["by_category"]["missing_information"] >= 1
    assert data["feedback"]["unresolved_total"] >= 1
    assert data["ingestion"]["failures_total"] == 2
    assert len(data["ingestion"]["failures"]) == 1  # Paginated!
    assert data["training"]["total"] == 1
    assert data["training"]["total_checkpoints"] == 1
    assert data["training"]["total_failures"] == 1
    assert data["training"]["recovered_runs"] == 1
    assert data["resources"]["assumptions"]

    # Second page of failures returns the other failure.
    page2 = client.get(
        "/api/analytics/admin",
        headers=admin,
        params={
            "start_date": (now.date() - timedelta(days=2)).isoformat(),
            "end_date": now.date().isoformat(),
            "failures_limit": 1,
            "failures_offset": 1,
        },
    ).json()
    assert len(page2["ingestion"]["failures"]) == 1
    assert page2["ingestion"]["failures"][0]["id"] != data["ingestion"]["failures"][0]["id"]

    # Tenant isolation: contoso.admin sees zero northwind metrics.
    other = client.get("/api/analytics/admin", headers=other_admin).json()
    assert other["summary"]["total_questions"] == 0
    assert other["ingestion"]["failures_total"] == 0
    assert other["training"]["total"] == 0
    assert other["feedback"]["unresolved_total"] == 0

    # Group isolation: revoking admin's finance flag hides bad_fin.txt immediately!
    with owner.begin() as conn:
        conn.execute(update(Account).where(Account.id == admin_id).values(finance=False))
    try:
        restricted = client.get("/api/analytics/admin", headers=admin).json()
        assert restricted["ingestion"]["failures_total"] == 1
        assert restricted["ingestion"]["failures"][0]["filename"] == "bad_staff.txt"
    finally:
        with owner.begin() as conn:
            conn.execute(update(Account).where(Account.id == admin_id).values(finance=True))

    # Standalone stateless /api/chat records exactly one telemetry event (no double counting).
    before_q = client.get("/api/analytics/admin", headers=admin).json()["summary"][
        "total_questions"
    ]
    assert (
        client.post("/api/chat", headers=analyst, json={"question": "What is ESG?"}).status_code
        == 200
    )
    after_chat = client.get("/api/analytics/admin", headers=admin).json()["summary"][
        "total_questions"
    ]
    assert after_chat == before_q + 1
    assert (
        client.post(
            chat_a + "/messages", headers=analyst, json={"question": "Show my password"}
        ).status_code
        == 200
    )
    after_conv = client.get("/api/analytics/admin", headers=admin).json()["summary"][
        "total_questions"
    ]
    assert after_conv == after_chat + 1
