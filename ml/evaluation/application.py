"""Run the private benchmark through FastAPI and a disposable local PostgreSQL database."""

import json
import os
from contextlib import contextmanager, nullcontext
from secrets import token_urlsafe
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.config import OwnerSettings, Settings, WorkerSettings
from backend.app.main import create_app
from backend.app.workers.ingest import run_one
from ml.evaluation.paired import cases, new_run
from ml.inference.assets import ROOT, file_digest
from ml.inference.local import LocalModel
from scripts.seed_demo import seed


@contextmanager
def isolated():
    owner = OwnerSettings()
    if owner.db_host != "127.0.0.1":
        raise ValueError("Evaluation requires loopback PostgreSQL")
    name = "esg_eval_" + uuid4().hex
    control = owner.connect().execution_options(isolation_level="AUTOCOMMIT")
    with control.connect() as conn:
        conn.execute(text(f"CREATE DATABASE {name}"))
        try:
            with patch.dict(os.environ, ESG_DB_NAME=name):
                command.upgrade(Config("alembic.ini"), "head")
                passwords = {
                    f"{tenant}.{role}": token_urlsafe(22)
                    for tenant in ("northwind", "contoso")
                    for role in ("admin", "analyst", "finance")
                }
                admin = OwnerSettings().connect()
                worker = WorkerSettings().connect()
                try:
                    with Session(admin) as db, db.begin():
                        seed(db, passwords)
                    settings = Settings(
                        enable_inference=True,
                        enable_embeddings=True,
                        enable_shared=True,
                        facility_regions={},
                    )
                    with TestClient(create_app(settings)) as client:
                        yield client, worker, passwords
                finally:
                    worker.dispose()
                    admin.dispose()
        finally:
            conn.execute(text(f"DROP DATABASE {name}"))
    control.dispose()


def account(row):
    if row.get("tenant") == "second":
        return "contoso.analyst"
    if row["user_access_group"] == "Finance":
        return "northwind.finance"
    if row["user_access_group"] not in {"All staff", "Operations (not Finance)"}:
        raise ValueError("Unknown evaluation identity")
    return "northwind.analyst"


def login(client, passwords, user):
    result = client.post("/api/auth/login", json={"username": user, "password": passwords[user]})
    result.raise_for_status()
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def upload(client, worker, auth, group, filename, content):
    datasets = client.get("/api/datasets", headers=auth).json()
    target = next(r["id"] for r in datasets if r["access_group"] == group)
    result = client.post(
        f"/api/datasets/{target}/files", headers=auth, files={"file": (filename, content)}
    )
    result.raise_for_status()
    if not run_one(worker, embeddings=True):
        raise RuntimeError("Missing job")
    job = client.get("/api/jobs/" + result.json()["id"], headers=auth).json()
    if job["status"] != "ready" or any("Embeddings unavailable" in w for w in job["warnings"]):
        raise RuntimeError("Source processing failed")


def import_sources(client, worker, auth):
    manifests = list((ROOT / "data/processed/northwind/manifests").glob("*.json"))
    if len(manifests) != 1:
        raise ValueError("Expected one verified local reference manifest")
    files = json.loads(manifests[0].read_text())["files"]
    if len(files) != 7:
        raise ValueError("Expected seven reference sources")
    for item in files:
        p = ROOT / "data/raw" / item["file"]
        if (
            p.parent != ROOT / "data/raw"
            or item["kind"] != "source"
            or file_digest(p) != item["sha256"]
        ):
            raise ValueError("Reference mismatch")
        upload(client, worker, auth, item["group"], p.name, p.read_bytes())
    return file_digest(manifests[0])


class Capture:
    def __init__(self, model):
        self.model = model
        self.calls = []

    def __call__(self, chat):
        call = {"prompt": chat}
        self.calls.append(call)
        answer = self.model.generate(chat)
        call["draft"] = answer
        return answer


def check_source(client, headers, src):
    result = client.get(src["open_url"], headers=headers)
    if not result.is_success:
        return False
    if src["shared"]:
        return result.json() == src
    return any(p["id"] == src["passage_id"] and p["text"] == src["quote"] for p in result.json())


def evaluate(client, auth, row, capture, threads, variant):
    key = row["id"]
    headers = auth[account(row)]
    if row.get("previous_id"):
        url = threads[row["previous_id"]]
    else:
        thread = client.post("/api/conversations", headers=headers, json={})
        thread.raise_for_status()
        url = "/api/conversations/" + thread.json()["id"] + "/messages"
    threads[key] = url
    capture.calls.clear()
    start = perf_counter()
    response = client.post(
        url,
        headers=headers,
        json={
            "question": row["question"],
            "scope": "shared" if row["type"] == "domain" else "tenant",
        },
    )
    elapsed = perf_counter() - start
    response.raise_for_status()
    reply = response.json()
    # The local API's default display label refers to SFT. Record the actual experiment arm.
    reply["model_version"] = variant if capture.calls else None
    checks = [check_source(client, headers, s) for s in reply["sources"]]
    return {
        "id": key,
        "seconds": elapsed,
        "calls": list(capture.calls),
        "reply": reply,
        "link_checks": checks,
    }


def main():
    rows = cases()
    path = new_run("application")
    with isolated() as (client, worker, passwords):
        admin = login(client, passwords, "northwind.admin")
        tenant = client.get("/api/auth/me", headers=admin).json()["tenant_id"]
        client.app.state.settings.facility_regions = {tenant: "IN"}
        digest = import_sources(client, worker, admin)
        (path / "manifest.sha256").write_text(digest)
        model = LocalModel()
        capture = Capture(model)
        client.app.state.generate = capture
        threads = {"base": {}, "sft": {}}
        for variant in threads:
            (path / f"{variant}.jsonl").touch(exist_ok=False)
        # Raise only benchmark-local throughput limits. All authentication and RLS stay active.
        limits = client.app.state.limits
        check = limits.check
        limits.check = lambda scope, identity, maximum: check(scope, identity, 1000)
        auth = {user: login(client, passwords, user) for user in {account(r) for r in rows}}
        for row in rows:
            if row.get("requires_upload"):
                before = client.post(
                    "/api/chat", headers=auth[account(row)], json={"question": row["question"]}
                )
                before.raise_for_status()
                (path / "before-upload.json").write_text(before.text)
                upload(
                    client,
                    worker,
                    admin,
                    "staff",
                    "gauge.txt",
                    b"The newly registered synthetic rain gauge has verification tag RAIN-482.",
                )
            for variant in threads:
                with model.model.disable_adapter() if variant == "base" else nullcontext():
                    result = evaluate(client, auth, row, capture, threads[variant], variant)
                with (path / f"{variant}.jsonl").open("a") as out:
                    print(json.dumps(result), file=out)
                print(
                    row["id"], variant, result["reply"]["status"], len(result["calls"]), flush=True
                )


if __name__ == "__main__":
    main()
