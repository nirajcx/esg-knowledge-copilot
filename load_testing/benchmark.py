"""Bounded synthetic FastAPI benchmark. No external targets or customer records."""

import json
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from statistics import median
from time import perf_counter

from backend.app.workers.ingest import run_one
from ml.evaluation.application import isolated, login


def measure(call, concurrency, count=32):
    def timed(i):
        start = perf_counter()
        ok = call(i)
        return (perf_counter() - start) * 1000, ok

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        start = perf_counter()
        results = list(pool.map(timed, range(count)))
        elapsed = perf_counter() - start
    times = sorted(t for t, _ in results)
    return dict(
        concurrency=concurrency,
        requests=count,
        failures=sum(not ok for _, ok in results),
        qps=round(count / elapsed, 2),
        median_ms=round(median(times), 1),
        p95_ms=round(times[ceil(count * 0.95) - 1], 1),
    )


def main():
    results = []
    with isolated() as (client, worker, passwords):
        settings = client.app.state.settings
        settings.enable_inference = settings.enable_embeddings = settings.enable_shared = False
        for tenant, size in (("northwind", 50), ("contoso", 1500)):
            admin = login(client, passwords, tenant + ".admin")
            reader = login(client, passwords, tenant + ".analyst")
            datasets = client.get("/api/datasets", headers=admin).json()
            key = next(d["id"] for d in datasets if d["access_group"] == "staff")
            data = "meter,site\n" + "".join(f"gauge{i},plant{i}\n" for i in range(size))
            upload = client.post(
                f"/api/datasets/{key}/files",
                headers=admin,
                files={"file": (tenant + ".csv", data.encode())},
            )
            upload.raise_for_status()
            if not run_one(worker, embeddings=False):
                raise RuntimeError("No ingestion job")
            job = client.get("/api/jobs/" + upload.json()["id"], headers=admin).json()
            if job["passage_count"] != size:
                raise RuntimeError("Unexpected corpus size")

            def search(i, auth=reader, name=tenant):
                query = f"gauge{i}"
                response = client.post("/api/search", headers=auth, json={"question": query})
                if not response.is_success:
                    return False
                hits = response.json()
                return bool(
                    hits
                    and f"meter={query} |" in hits[0]["quote"]
                    and all(h["filename"] == name + ".csv" for h in hits)
                )

            def control(i, auth=reader):
                return client.get("/api/overview", headers=auth).is_success

            for label, call, concurrency in [
                ("overview", control, 4),
                ("search", search, 1),
                ("search", search, 4),
            ]:
                if not call(0):
                    raise RuntimeError("Warmup failed")
                results.append(dict(rows=size, endpoint=label, **measure(call, concurrency)))
    print(json.dumps(results, indent=2))
    if any(r["failures"] for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
