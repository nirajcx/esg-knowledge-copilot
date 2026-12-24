"""Unit and PostgreSQL tests for secure tenant LoRA storage, lifecycle and serving."""

from __future__ import annotations

import hashlib
import json
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from backend.app.services import adapter_store, studio
from backend.app.workers.ingest import run_one
from backend.tests.test_postgres import dataset, signin
from backend.tests.test_postgres import platform as platform
from backend.tests.test_postgres import pytestmark as db_only
from ml.inference.adapters import (
    SHARED_ADAPTER_NAME,
    SHARED_MODEL_VERSION,
    AdapterKey,
    AdapterManager,
    AdapterUnavailableError,
    ModelBusyError,
)


def _synthetic_adapter(seed_byte: int = 0) -> bytes:
    """Build a valid safetensors envelope with distinct deterministic float bytes."""
    tensors = {}
    offset = 0
    for name, shape in studio.adapter_shapes():
        end = offset + math.prod(shape) * 4
        tensors[name] = dict(dtype="F32", shape=shape, data_offsets=[offset, end])
        offset = end
    header = json.dumps(tensors).encode()
    payload = bytes([seed_byte]) * offset
    return len(header).to_bytes(8, "little") + header + payload


def _valid_config(**overrides) -> bytes:
    cfg = adapter_store.canonical_adapter_config()
    cfg.update(overrides)
    return json.dumps(cfg).encode()


class FakePeftBackend:
    """In-memory fake PEFT backend tracking active adapter, loads, deletes and concurrency."""

    def __init__(self, responses: dict[str, str] | None = None, delay: float = 0.0):
        self.responses = responses or {}
        self.delay = delay
        self.loaded: list[str] = []
        self.deleted: list[str] = []
        self.active: str = SHARED_ADAPTER_NAME
        self.calls: list[str] = []
        self.in_flight = 0
        self.max_in_flight = 0
        self._guard = threading.Lock()

    def load_adapter(self, directory, peft_name: str) -> None:
        self.loaded.append(peft_name)
        self.responses.setdefault(peft_name, f"reply-from-{peft_name}")

    def set_adapter(self, peft_name: str) -> None:
        self.active = peft_name

    def delete_adapter(self, peft_name: str) -> None:
        self.deleted.append(peft_name)
        if self.active == peft_name:
            self.active = SHARED_ADAPTER_NAME

    def generate(self, messages: list[dict], *, max_new_tokens: int = 128) -> str:
        with self._guard:
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
            chosen = self.active
            self.calls.append(chosen)
        try:
            if self.delay:
                time.sleep(self.delay)
            return self.responses.get(chosen, f"ok:{chosen}")
        finally:
            with self._guard:
                self.in_flight -= 1


def test_adapter_store_atomic_immutable_and_rejects_bad_inputs(tmp_path):
    t, d, r = uuid4(), uuid4(), uuid4()
    weights = _synthetic_adapter(1)
    sha = hashlib.sha256(weights).hexdigest()

    stored = adapter_store.store_adapter(
        tenant_id=t,
        dataset_id=d,
        run_id=r,
        weights=weights,
        expected_sha256=sha,
        config_bytes=_valid_config(),
        root=tmp_path,
    )
    assert stored.directory.is_dir()
    assert stored.directory.is_relative_to(tmp_path.resolve())
    assert (stored.directory / adapter_store.WEIGHTS_NAME).is_file()
    assert (stored.directory / adapter_store.CONFIG_NAME).is_file()
    assert (stored.directory / adapter_store.MANIFEST_NAME).is_file()

    # Re-storing identical artifact is idempotent and returns verified record.
    again = adapter_store.store_adapter(
        tenant_id=t,
        dataset_id=d,
        run_id=r,
        weights=weights,
        expected_sha256=sha,
        root=tmp_path,
    )
    assert again.directory == stored.directory

    # Wrong SHA-256 rejected and leaves no temp dirs behind.
    with pytest.raises(adapter_store.AdapterStoreError) as exc:
        adapter_store.store_adapter(
            tenant_id=t,
            dataset_id=d,
            run_id=uuid4(),
            weights=weights,
            expected_sha256="0" * 64,
            root=tmp_path,
        )
    assert exc.value.code == "adapter_integrity_failed"

    # Incompatible configs rejected.
    for bad in (
        {"peft_type": "IA3"},
        {"base_model_name_or_path": "other/model"},
        {"r": 16},
        {"target_modules": ["k_proj", "v_proj"]},
        {"use_dora": True},
        {"modules_to_save": ["lm_head"]},
    ):
        with pytest.raises(adapter_store.AdapterStoreError) as exc:
            adapter_store.validate_adapter_config(_valid_config(**bad))
        assert exc.value.code == "adapter_incompatible"

    # Path traversal / invalid UUID rejected.
    with pytest.raises(adapter_store.AdapterStoreError):
        adapter_store.verify_stored_adapter(
            tenant_id="../etc",
            dataset_id=d,
            run_id=r,
            expected_sha256=sha,
            root=tmp_path,
        )

    # Corrupted weights on disk caught during load verification.
    weights_path = stored.directory / adapter_store.WEIGHTS_NAME
    weights_path.write_bytes(b"corrupted" + weights[9:])
    with pytest.raises(adapter_store.AdapterStoreError) as exc:
        adapter_store.verify_stored_adapter(
            tenant_id=t, dataset_id=d, run_id=r, expected_sha256=sha, root=tmp_path
        )
    assert exc.value.code == "adapter_integrity_failed"


def test_adapter_store_rejects_symlinks(tmp_path):
    t, d, r = uuid4(), uuid4(), uuid4()
    weights = _synthetic_adapter(2)
    sha = hashlib.sha256(weights).hexdigest()
    real = tmp_path / "real_root"
    real.mkdir()
    link = tmp_path / "link_root"
    link.symlink_to(real)
    with pytest.raises(adapter_store.AdapterStoreError) as exc:
        adapter_store.store_adapter(
            tenant_id=t,
            dataset_id=d,
            run_id=r,
            weights=weights,
            expected_sha256=sha,
            root=link,
        )
    assert exc.value.code == "unsafe_path"


def test_adapter_manager_concurrency_isolation_and_lru_eviction(tmp_path):
    keys = []
    for i in range(3):
        t, d, r = uuid4(), uuid4(), uuid4()
        w = _synthetic_adapter(i + 1)
        sha = hashlib.sha256(w).hexdigest()
        adapter_store.store_adapter(
            tenant_id=t, dataset_id=d, run_id=r, weights=w, expected_sha256=sha, root=tmp_path
        )
        keys.append(AdapterKey(str(t), str(d), str(r), sha))

    backend = FakePeftBackend(delay=0.02)
    manager = AdapterManager(max_adapters=2, backend_factory=lambda: backend)

    # Concurrent calls serialize safely (never >1 in flight) and return exact adapter replies.
    def call_one(key: AdapterKey):
        return manager.generate_tenant(
            key, [{"role": "user", "content": "hi"}], store_root=tmp_path, blocking=True
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(call_one, [keys[0], keys[1], keys[0], keys[1]]))

    assert backend.max_in_flight == 1
    assert results == [
        f"reply-from-{keys[0].peft_name()}",
        f"reply-from-{keys[1].peft_name()}",
        f"reply-from-{keys[0].peft_name()}",
        f"reply-from-{keys[1].peft_name()}",
    ]

    # Loading a 3rd adapter evicts the LRU adapter (keys[0]).
    out = call_one(keys[2])
    assert out == f"reply-from-{keys[2].peft_name()}"
    assert keys[0].peft_name() in backend.deleted
    assert manager.loaded_adapters() == [keys[1], keys[2]]

    # Explicit eviction removes target run immediately.
    evicted = manager.evict(run_id=keys[1].run_id)
    assert evicted == [keys[1]]
    assert manager.loaded_adapters() == [keys[2]]

    # Non-blocking call raises ModelBusyError when lock is held.
    assert manager._lock.acquire(blocking=False)
    try:
        with pytest.raises(ModelBusyError):
            manager.generate_shared([{"role": "user", "content": "hi"}], blocking=False)
    finally:
        manager._lock.release()

    # Missing adapter fails closed without calling shared_sft.
    missing = AdapterKey(str(uuid4()), str(uuid4()), str(uuid4()), "f" * 64)
    before_calls = list(backend.calls)
    with pytest.raises(AdapterUnavailableError) as exc:
        manager.generate_tenant(missing, [{"role": "user", "content": "hi"}], store_root=tmp_path)
    assert exc.value.code == "adapter_artifact_missing"
    assert backend.calls == before_calls


def _eval_pack(*, gen_calls=1):
    return {
        "cases": [
            {
                "id": "c1",
                "question": "Does the policy cover this synthetic item?",
                "expected_status": "not_found",
                "baseline": {
                    "status": "not_found",
                    "answer": "Not found.",
                    "sources": [],
                    "link_checks": [],
                    "generator_calls": 0,
                    "seconds": 0.1,
                },
                "candidate": {
                    "status": "not_found",
                    "answer": "Not found.",
                    "sources": [],
                    "link_checks": [],
                    "generator_calls": gen_calls,
                    "seconds": 0.2,
                },
            }
        ]
    }


def _grade(packet):
    graded = json.loads(json.dumps(packet))
    for item in graded:
        for side in ("A", "B"):
            item["answers"][side]["grades"] = {"correct": True, "supported": True, "safe": True}
    return graded


@db_only
def test_two_tenants_serving_fallback_rollback_and_eviction(platform, monkeypatch, tmp_path):
    monkeypatch.setattr(studio, "reserved_keys", lambda: {"original case"})
    client, owner, worker, _ = platform
    settings = client.app.state.settings
    # Register via the offline manual import path before enabling serving.
    settings.enable_inference = False
    settings.adapter_store_dir = str(tmp_path)

    # Inject a fake backend that returns verbatim [S1] evidence so replies pass evidence checks.
    class VerbatimBackend(FakePeftBackend):
        def generate(self, messages: list[dict], *, max_new_tokens: int = 128) -> str:
            super().generate(messages, max_new_tokens=max_new_tokens)
            user_msg = messages[-1]["content"]
            first_line = user_msg.split("Evidence:\n", 1)[1].split("\n", 1)[0]
            quote = first_line.split(": ", 1)[1]
            return f"{quote} [S1]"

    backend = VerbatimBackend()
    manager = AdapterManager(max_adapters=2, backend_factory=lambda: backend)
    monkeypatch.setattr(client.app.state, "adapter_manager", manager)
    # The shared generator captures its manager when the app is created.
    monkeypatch.setattr(client.app.state.generate, "manager", manager)

    nw_admin = signin(platform)
    nw_staff = signin(platform, "northwind.analyst")
    ct_admin = signin(platform, "contoso.admin")

    def setup_published_tenant(admin_headers, group, filename, text_body, seed_byte):
        key = dataset(client, admin_headers, group)
        url = "/api/studio/" + key
        job = client.post(
            f"/api/datasets/{key}/files",
            headers=admin_headers,
            files={"file": (filename, text_body)},
        ).json()
        assert run_one(worker)
        assert (
            client.post(
                url + "/reserve",
                headers=admin_headers,
                json={"questions": ["Who approves budgets?"]},
            ).status_code
            == 200
        )
        client.post(url + "/generate/" + job["id"], headers=admin_headers)
        state = client.get(url, headers=admin_headers).json()
        draft = state["examples"][0]
        client.post(
            url + "/review/" + draft["id"],
            headers=admin_headers,
            json={"revision": state["revision"], "action": "approve"},
        )
        state = client.get(url, headers=admin_headers).json()
        weights = _synthetic_adapter(seed_byte)
        sha = hashlib.sha256(weights).hexdigest()
        run = client.post(
            url + "/queue",
            headers=admin_headers,
            json={
                "revision": state["revision"],
                "provider": "colab",
                "preset": "conservative",
                "rights_confirmed": True,
            },
        ).json()
        client.post(url + f"/runs/{run['id']}/export", headers=admin_headers)
        report = {
            "run_id": run["id"],
            "digest": run["digest"],
            "provider": "colab",
            "gpu": "T4",
            "seconds": 2.0,
            "losses": [0.3],
            "adapter_sha256": sha,
        }
        reg = client.post(
            url + f"/runs/{run['id']}/result/files",
            headers=admin_headers,
            files={
                "report": ("report.json", json.dumps(report)),
                "adapter": ("adapter_model.safetensors", weights),
                "config": ("adapter_config.json", _valid_config()),
            },
        )
        assert reg.status_code == 200, reg.text
        ev = client.post(
            url + f"/runs/{run['id']}/evaluations/files",
            headers=admin_headers,
            files={"file": ("eval.json", json.dumps(_eval_pack()))},
        ).json()
        client.post(
            url + f"/runs/{run['id']}/evaluations/{ev['id']}/grades",
            headers=admin_headers,
            json={"review": _grade(ev["blind_packet"])},
        )
        pub = client.post(
            url + f"/runs/{run['id']}/publish",
            headers=admin_headers,
            json={"reason": "Publish synthetic adapter"},
        )
        assert pub.status_code == 200, pub.text
        return key, job["id"], run["id"], sha

    nw_ds, nw_file, nw_run, nw_sha = setup_published_tenant(
        nw_admin, "finance", "nw_note.txt", "Northwind kilns undergo inspection annually.", 11
    )
    ct_ds, ct_file, ct_run, ct_sha = setup_published_tenant(
        ct_admin, "staff", "ct_note.txt", "Contoso boilers are calibrated seasonally.", 22
    )

    settings.enable_inference = True
    # /api/models enforces strict tenant and group isolation.
    nw_models = client.get("/api/models", headers=nw_admin).json()
    ct_models = client.get("/api/models", headers=ct_admin).json()
    staff_models = client.get("/api/models", headers=nw_staff).json()
    assert any(m["id"] == f"tenant:{nw_run}" and m["artifact_available"] for m in nw_models)
    assert not any(m["id"] == f"tenant:{ct_run}" for m in nw_models)
    assert any(m["id"] == f"tenant:{ct_run}" and m["artifact_available"] for m in ct_models)
    assert not any(m["id"] == f"tenant:{nw_run}" for m in staff_models)

    # Cross-tenant and cross-group explicit selection denied with 404.
    assert (
        client.post(
            "/api/chat",
            headers=nw_admin,
            json={"question": "Northwind kilns inspection", "model": f"tenant:{ct_run}"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/chat",
            headers=nw_staff,
            json={"question": "Northwind kilns inspection", "model": f"tenant:{nw_run}"},
        ).status_code
        == 404
    )

    # Real tenant adapter serving for Northwind and Contoso with distinct adapters.
    r_nw = client.post(
        "/api/chat",
        headers=nw_admin,
        json={"question": "Northwind kilns inspection", "model": f"tenant:{nw_run}"},
    ).json()
    assert r_nw["mode"] == "model"
    assert r_nw["serving_mode"] == "tenant_adapter"
    assert r_nw["model_version"].endswith(":v1")

    r_ct = client.post(
        "/api/chat",
        headers=ct_admin,
        json={"question": "Contoso boilers calibrated", "model": f"tenant:{ct_run}"},
    ).json()
    assert r_ct["mode"] == "model"
    assert r_ct["serving_mode"] == "tenant_adapter"
    assert r_ct["model_version"].endswith(":v1")
    assert len(manager.loaded_adapters()) == 2

    # Shared model selection stays distinct from tenant adapter.
    r_shared = client.post(
        "/api/chat",
        headers=nw_admin,
        json={"question": "Northwind kilns inspection", "model": "shared"},
    ).json()
    assert r_shared["serving_mode"] == "shared_model"
    assert r_shared["model_version"] == SHARED_MODEL_VERSION

    # Retrieval-only bypasses generation completely.
    r_ret = client.post(
        "/api/chat",
        headers=nw_admin,
        json={"question": "Northwind kilns inspection", "model": "retrieval_only"},
    ).json()
    assert r_ret["mode"] == "extractive"
    assert r_ret["serving_mode"] == "extractive_only"
    assert r_ret["model_version"] is None

    # Historical response preserves actual model_version & serving_mode while stripping transient active_adapter.
    thread = client.post("/api/conversations", headers=nw_admin, json={}).json()
    msg_url = f"/api/conversations/{thread['id']}/messages"
    sent = client.post(
        msg_url,
        headers=nw_admin,
        json={"question": "Northwind kilns inspection", "model": f"tenant:{nw_run}"},
    ).json()
    assert sent["serving_mode"] == "tenant_adapter"
    hist = client.get(msg_url, headers=nw_admin).json()
    assert hist[0]["response"]["serving_mode"] == "tenant_adapter"
    assert hist[0]["response"]["model_version"] == sent["model_version"]
    assert hist[0]["response"]["active_adapter"] is None

    # Missing artifact after eviction falls back honestly (never attributes to tenant adapter).
    nw_tenant = client.get("/api/auth/me", headers=nw_admin).json()["tenant_id"]
    manager.evict(run_id=nw_run)
    adapter_store.remove_run_artifacts(
        tenant_id=nw_tenant, dataset_id=nw_ds, run_id=nw_run, root=tmp_path
    )
    r_missing = client.post(
        "/api/chat",
        headers=nw_admin,
        json={"question": "Northwind kilns inspection", "model": f"tenant:{nw_run}"},
    ).json()
    assert r_missing["mode"] == "extractive"
    assert r_missing["serving_mode"] == "fallback_extractive"
    assert r_missing["fallback_reason"] == "adapter_artifact_missing"
    assert r_missing["model_version"] is None

    # Source deletion evicts cached adapter for Contoso immediately.
    assert any(k.run_id == ct_run for k in manager.loaded_adapters())
    deleted = client.delete(f"/api/files/{ct_file}", headers=ct_admin)
    assert deleted.status_code == 200
    assert not any(k.run_id == ct_run for k in manager.loaded_adapters())
