"""Bounded synthetic FastAPI benchmark (in-process, no inference). No external targets."""

import argparse
import json
import resource
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from statistics import median
from time import perf_counter

from backend.app.workers.ingest import run_one
from ml.evaluation.application import isolated, login


def _rss_mib() -> float:
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes; Linux reports KiB.
    return round(raw / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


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


def run_once(sizes: tuple[int, int] = (50, 1500), count: int = 32) -> list[dict]:
    results = []
    with isolated() as (client, worker, passwords):
        settings = client.app.state.settings
        settings.enable_inference = settings.enable_embeddings = settings.enable_shared = False
        for tenant, size in zip(("northwind", "contoso"), sizes, strict=True):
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
                results.append(
                    dict(rows=size, endpoint=label, **measure(call, concurrency, count=count))
                )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--count", type=int, default=32)
    parser.add_argument("--small", type=int, default=50)
    parser.add_argument("--large", type=int, default=1500)
    args = parser.parse_args()
    if args.runs < 1 or args.count < 1 or args.small < 1 or args.large < 1:
        parser.error("Arguments must be positive integers")

    all_runs = [run_once((args.small, args.large), count=args.count) for _ in range(args.runs)]
    if args.runs == 1:
        print(json.dumps(all_runs[0], indent=2))
        if any(r["failures"] for r in all_runs[0]):
            raise SystemExit(1)
        return

    grouped: dict[tuple[int, str, int], list[dict]] = defaultdict(list)
    for run in all_runs:
        for row in run:
            grouped[(row["rows"], row["endpoint"], row["concurrency"])].append(row)
    summary = [
        {
            "rows": sz,
            "endpoint": ep,
            "concurrency": conc,
            "runs": args.runs,
            "requests_total": sum(v["requests"] for v in vals),
            "failures_total": sum(v["failures"] for v in vals),
            "median_qps": round(median(v["qps"] for v in vals), 2),
            "median_p50_ms": round(median(v["median_ms"] for v in vals), 1),
            "median_p95_ms": round(median(v["p95_ms"] for v in vals), 1),
            "max_p95_ms": round(max(v["p95_ms"] for v in vals), 1),
        }
        for (sz, ep, conc), vals in sorted(grouped.items())
    ]
    print(
        json.dumps(
            {
                "mode": "in_process_no_inference",
                "peak_rss_mib": _rss_mib(),
                "summary": summary,
            },
            indent=2,
        )
    )
    if any(r["failures_total"] for r in summary):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
