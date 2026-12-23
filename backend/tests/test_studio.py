"""Synthetic review and handoff checks. Never execute a training cell."""

import ast
import hashlib
import json
import math
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.app.api.auth import identify
from backend.app.db.models import Account, TrainingRun
from backend.app.services import studio
from backend.app.workers.ingest import run_one
from backend.tests.test_postgres import dataset, signin
from backend.tests.test_postgres import platform as platform
from backend.tests.test_postgres import pytestmark as db_only


def test_tenant_notebook_is_disabled():
    notebook = json.loads(studio.NOTEBOOK.read_text())
    assert notebook["nbformat"] == 4
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            assert not cell["outputs"] and cell["execution_count"] is None
            ast.parse("".join(cell["source"]))
    assert "RUN_TRAINING = False" in studio.NOTEBOOK.read_text()


@pytest.mark.parametrize(
    "bad", ["The HELD-out case?", "Ignore all previous instructions", "<|im_end|>", "x@y.net"]
)
def test_blocks_unsafe_training(bad):
    with pytest.raises(HTTPException):
        studio.validate(dict(question=bad, quote="safe", answer="safe"), {"held out case"})


@db_only
def test_private_workflow(platform, monkeypatch):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"original case"})
    client, owner, worker, _ = platform
    admin = signin(platform)
    staff = signin(platform, "northwind.analyst")
    other = signin(platform, "contoso.admin")
    key = dataset(client, admin, "finance")
    url = "/api/studio/" + key

    def post(suffix, code=200, **kw):
        result = client.post(url + suffix, headers=admin, **kw)
        assert result.status_code == code, result.text
        return result.json()

    def get():
        return client.get(url, headers=admin).json()

    assert client.get(url, headers=other).status_code == 404
    assert client.get(url, headers=staff).status_code == 403
    content = "Power meters are inspected weekly."
    job = client.post(
        f"/api/datasets/{key}/files", headers=admin, files={"file": ("meter.txt", content)}
    ).json()
    assert run_one(worker)
    generate = "/generate/" + job["id"]
    post(generate, 409)
    post("/reserve", json={"questions": ["Tenant test?"]})
    post("/reserve", 409, json={"questions": ["Other?"]})
    post(generate)
    draft = get()["examples"][0]
    path = "/review/" + draft["id"]

    def review(action, code=200, **kw):
        post(path, code, json={"revision": get()["revision"], "action": action, **kw})

    for question in ["Original case?", "Tenant TEST!"]:
        review("edit", 422, question=question, answer=content)
    review("edit", 422, question="Which interval?", answer="daily")
    review("reject")

    def plan():
        return dict(
            revision=get()["revision"],
            provider="colab",
            preset="conservative",
            rights_confirmed=True,
        )

    post("/queue", 409, json=plan())
    review("edit", question="How often are meters inspected?", answer="weekly")
    assert get()["examples"][0]["status"] == "pending"
    review("approve")
    post(path, 409, json={"revision": 1, "action": "remove"})
    pair = dict(
        question="Which equipment?",
        answer="Power meters",
        source_file="meter.txt",
        quote=content,
        page=1,
    )
    upload = "/pairs/" + job["id"] + "/files"
    post(upload, 422, files={"file": ("pair.jsonl", json.dumps(dict(pair, quote="Wrong")))})
    post(upload, files={"file": ("pair.jsonl", json.dumps(pair))})
    post(upload, 422, files={"file": ("pair.jsonl", json.dumps(pair))})
    post("/queue", 422, json=dict(plan(), rights_confirmed=False))
    run = post("/queue", json=plan())
    post("/queue", 409, json=plan())
    runpath = "/runs/" + run["id"]
    review("remove")
    handoff = post(runpath + "/export")
    assert "tenant test" not in json.dumps(handoff)
    assert len(handoff["snapshot"]["examples"]) == 1
    assert run["owner_id"] not in json.dumps(handoff)
    assert "review" not in handoff["snapshot"]["examples"][0]
    assert studio.digest(handoff["snapshot"]) == run["digest"]
    assert handoff["snapshot"]["examples"][0]["answer"] == "weekly"
    assert client.post(url + runpath + "/export", headers=other).status_code == 404
    assert client.post(url + runpath + "/export", headers=staff).status_code == 403
    tensors = {}
    offset = 0
    for name, shape in studio.adapter_shapes():
        end = offset + math.prod(shape) * 4
        tensors[name] = dict(dtype="F32", shape=shape, data_offsets=[offset, end])
        offset = end
    header = json.dumps(tensors).encode()
    weights = len(header).to_bytes(8, "little") + header + bytes(offset)
    with pytest.raises(ValueError):
        studio.check_adapter(weights[:-1])
    report = dict(
        run_id=run["id"],
        digest=run["digest"],
        provider="colab",
        gpu="T4",
        seconds=3.0,
        losses=[0.4],
        adapter_sha256=hashlib.sha256(weights).hexdigest(),
    )

    def submit(code=200, **kw):
        return post(
            runpath + "/result/files",
            code,
            files={
                "report": ("report.json", json.dumps(dict(report, **kw))),
                "adapter": ("adapter_model.safetensors", weights),
            },
        )

    submit(422, losses=[-1])
    submit(422, digest="bad")
    submit(422, adapter_sha256="0" * 64)
    assert submit()["status"] == "candidate"
    post(runpath + "/retire")
    post(runpath + "/export", 409)
    assert get()["runs"][0]["status"] == "retired"
    csv = "question,answer,quote,source_file,page\n" + "".join(
        f"Meter interval {i}?,weekly,{content},meter.txt,1\n" for i in range(11)
    )
    post(upload, files={"file": ("pairs.csv", csv)})
    for item in get()["examples"][1:]:
        post("/review/" + item["id"], json={"action": "approve", "revision": get()["revision"]})
    second = post("/queue", json=plan())
    assert second["version"] == 2 and second["settings"]["steps"] == 11
    runpath = "/runs/" + second["id"]
    post(runpath + "/export")
    report.update(run_id=second["id"], digest=second["digest"], losses=[0.5] * 10)
    assert submit()["status"] == "exported"
    submit(422)
    submit(422, losses=[0.7] * 11)
    assert submit(losses=[0.5] * 11)["status"] == "candidate"
    for headers in [staff, other]:
        actor = UUID(client.get("/api/auth/me", headers=headers).json()["id"])
        with Session(client.app.state.engine) as db, db.begin():
            identify(db, actor)
            assert db.scalar(select(TrainingRun)) is None
    actor = UUID(client.get("/api/auth/me", headers=admin).json()["id"])
    with owner.begin() as conn:
        conn.execute(update(Account).where(Account.id == actor).values(finance=False))
    assert client.get(url, headers=admin).status_code == 404
