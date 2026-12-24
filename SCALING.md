# Scaling ESG Copilot

## Local baseline, 23 December 2026

After `make setup`, run `uv run --locked python -m load_testing.benchmark` from the repository root. The [driver](load_testing/benchmark.py) migrates a disposable loopback PostgreSQL database, seeds two tenants, ingests one synthetic CSV per tenant and removes the database on exit. No real documents, inference or training are involved.

Each row below covers 32 closed-loop requests after one warm-up. QPS uses wall time. Latencies include authenticated FastAPI TestClient and SQL work. Search checks the first meter and every returned filename. The dashboard control checks HTTP success. All 192 measured requests passed.

| Endpoint | Visible rows | Clients | QPS | Median ms | p95 ms |
|---|---:|---:|---:|---:|---:|
| Overview | 50 | 4 | 81.58 | 42.4 | 70.2 |
| Search | 50 | 1 | 141.54 | 7.0 | 7.7 |
| Search | 50 | 4 | 280.66 | 14.2 | 16.5 |
| Overview | 1,500 | 4 | 82.10 | 48.2 | 52.1 |
| Search | 1,500 | 1 | 22.04 | 37.5 | 63.5 |
| Search | 1,500 | 4 | 28.46 | 132.8 | 190.8 |

Search is the first observed scaling concern. At four clients p95 grew 11.6 times as visible rows grew 30 times. [Retrieval](backend/app/services/retrieval.py) materializes authorized passages and rebuilds a lexical index per query. Profile SQL fetch, object construction and ranking separately before attributing exact costs. This short, single-machine run excludes external HTTP, browser rendering, generation and sustained traffic. It cannot establish chat throughput, availability or production sizing.

## Repeat measurement · 24 December 2026

The same driver completed another 192 requests without a failed check. This is an in-process measurement with embeddings and model inference disabled.

| Endpoint | Visible rows | Clients | QPS | Median ms | p95 ms |
|---|---:|---:|---:|---:|---:|
| Overview | 50 | 4 | 180.71 | 16.8 | 54.2 |
| Search | 50 | 1 | 129.85 | 6.9 | 13.0 |
| Search | 50 | 4 | 275.74 | 14.0 | 17.2 |
| Overview | 1,500 | 4 | 74.09 | 50.1 | 74.3 |
| Search | 1,500 | 1 | 26.53 | 31.3 | 59.1 |
| Search | 1,500 | 4 | 26.77 | 152.4 | 201.9 |

An earlier run that day measured 30.19 QPS and 148.5 ms p95 for four clients searching 1,500 rows. The variability makes a single short run a poor capacity estimate. Compare repeated runs on the same machine and profile ranking, SQL and serialization independently.

### Search after reducing database reads

For non-prose search, rank authorized IDs and text first. Fetch complete citation records for the top two and recheck access and text. This avoids building full objects for every candidate. The lexical index is still rebuilt per request.

| Endpoint | Visible rows | Clients | QPS | Median ms | p95 ms |
|---|---:|---:|---:|---:|---:|
| Overview | 50 | 4 | 199.99 | 15.8 | 48.7 |
| Search | 50 | 1 | 128.43 | 7.7 | 9.0 |
| Search | 50 | 4 | 254.23 | 15.1 | 22.9 |
| Overview | 1,500 | 4 | 79.31 | 46.1 | 67.5 |
| Search | 1,500 | 1 | 68.73 | 11.8 | 35.7 |
| Search | 1,500 | 4 | 95.81 | 34.2 | 68.5 |

All 192 checks passed. Compared with the preceding repeat at four clients, search p95 fell from 201.9 to 68.5 ms at 1,500 rows but rose from 17.2 to 22.9 ms at 50 rows. Repeat across corpus sizes before choosing an indexing strategy.

## Production readiness hardening & repeated benchmarks · 24 December 2026

All measurements below are **in-process FastAPI TestClient with embeddings and model inference disabled** (`mode: "in_process_no_inference"`), on disposable loopback PostgreSQL databases with synthetic tenants only. They exclude network transport, TLS, browser rendering and GPU serving.

- **Cause of the apparent 50-row regression:** Repeating the benchmark `3` times showed the prior `17.2 → 22.9 ms` jump was single-run noise (3-run median baseline at 50 rows, `c=4`: **`11.9 ms` p50 / `15.4 ms` p95**, `317.87 QPS`).
- **Zero-cache retrieval improvement:** Micro-profiling 1,500 rows showed SQL fetch took `2.59 ms` while building full-vocabulary `Index` (`Counter` per passage + global `df`) took **`3.57 ms`**. Added `search_sources()` in [ml/inference/retrieval.py](ml/inference/retrieval.py) (exact mathematically identical BM25 scores, tracking `df` only for query terms and skipping `Counter` allocations for non-matching passages — **zero caching, zero cross-tenant state**).
- **Operational hardening (no new dependencies):** Validated DB pool settings (`pool_size`, `max_overflow`, `pool_timeout`, `pool_recycle`), `statement_timeout` (`10s` default → HTTP `504`), non-whitespace `jwt_secret`, privacy-safe structured JSON logs (`esg.http`, `esg.worker` — zero tokens/queries/filenames/contents), distinct `max_attempts_exceeded` worker error, security headers (`nosniff`, `no-referrer`), and least-privilege `/health/ready` checking core runtime tables (`passages`, `source_files`, `chat_usage_events`) without owner-only `alembic_version`.

### Repeated 3-run median comparison (`50` / `1,500` rows, `96` reqs/cell, `0` failures, peak RSS `201.0 MiB`)

| Rows | Endpoint | Clients | Before QPS (p50 / p95 ms) | **After QPS (p50 / p95 ms)** | Delta |
|---:|---|---:|---:|---:|---|
| 50 | Overview | 4 | 244.42 (15.4 / 21.2) | **249.77 (15.3 / 21.4)** | Flat |
| 50 | Search | 1 | 137.94 (7.1 / 8.1) | **135.17 (7.1 / 8.5)** | Flat |
| 50 | Search | 4 | 317.87 (11.9 / 15.4) | **329.10 (11.9 / 14.3)** | `p95 -7.1%` |
| 1,500 | Overview | 4 | 80.57 (46.2 / 71.9) | **81.10 (47.6 / 60.0)** | `p95 -16.6%` |
| 1,500 | Search | 1 | 74.67 (11.2 / 41.2) | **87.00 (9.8 / 34.7)** | **`+16.5%` QPS, `p95 -15.8%`** |
| 1,500 | Search | 4 | 93.60 (37.7 / 66.6) | **130.36 (26.5 / 53.9)** | **`+39.3%` QPS, `p50 -29.7%`, `p95 -19.1%`** |

### Isolated 2-run check at `3,000` rows (`64` reqs/cell, `0` failures, peak RSS `207.0 MiB`)

| Rows | Endpoint | Clients | Median QPS | Median p50 ms | Median p95 ms | Max p95 ms |
|---:|---|---:|---:|---:|---:|---:|
| 3,000 | Search | 1 | **55.22** | 14.8 | 41.4 | 42.9 |
| 3,000 | Search | 4 | **69.28** | 47.9 | 79.3 | 81.0 |
| 3,000 | Overview | 4 | **9.09** | **434.4** | **468.2** | **469.6** |

**New scaling finding (remaining limitation):** At `3,000` rows, single-client `overview` took `~385–393 ms` even with **`0` rows in `chat_turns`**. Isolating the four SQL statements pinpointed `activity(turns)` at **`375.09 ms`** (vs `1.51 ms` `visible_files`, `0.90 ms` `conversations`, `28.38 ms` `published_models`) — pointing to the PostgreSQL query plan for the `current_sources` RLS policy on `chat_turns` (nested `jsonb_array_elements` + `passages` check). Leave `current_sources` intact for security and investigate with `EXPLAIN ANALYZE` + tenant-safe indexing in future staging work.

**Remaining infrastructure limitations:** No distributed rate limiter, no TLS termination/OIDC/MFA, no ingestion-time inverted search index, no background dead-letter alert queue, no OpenTelemetry exporter, and no sustained multi-tenant HTTP + GPU serving load test. Do not claim production capacity, availability or cost numbers from these local benchmarks.

### Proposed deployment test

1. Use an authorized staging environment with synthetic tenants, distinct access groups and a separate load generator. Start with a low-rate smoke test. Stop on any isolation failure.
2. Exercise search, streaming chat, ingestion and comparison jobs together. Report cold and warm adapters separately. Measure time to first verified content, completion p95, errors, queue age and generator coverage.
3. Ramp toward the brief’s 200 QPS peak only with capacity and monitoring in place. Check the two-second first-content and ten-second completion objectives. Repeat with a worker restart, model unavailability and revoked access.
4. Verify per-tenant quotas and recovery after overload. Monitor uptime over a representative period before making an availability claim.

## Capacity plan

Design targets are 1,000 tenants, 50,000 users, one million documents, up to 100,000 examples per tenant, 200 training jobs per day and one million questions per day. That implies 11.6 average QPS and a 200 QPS peak about 17 times higher. At a hypothetical five-second mean service time, sustained peak traffic would require about 1,000 requests in flight. Benchmark the actual mix before choosing replica counts.

1. **Retrieval.** Move lexical indexing to ingestion. Partition by tenant hash with separate partitions for large tenants. Store documents in encrypted versioned object storage. Publish a new search generation only after ingestion completes. Retrieve indexed text and vector candidates with access filters, then recheck permissions and source hashes before answering. Key caches by tenant, access scope, permission revision, index generation, model version and query. Invalidate on revocation, replacement, deletion and rollback. Keep personal follow-ups out of shared caches.
2. **Serving.** Put stateless API replicas behind a load balancer with shared quotas and bounded database pools. Separate calculator, retrieval and inference capacity. Batch compatible inference requests, pin active adapters and evict idle adapters by least recent use within a fixed memory budget. Verify tenant and digest on load. Bound queue time, propagate deadlines and open a circuit breaker on repeated model failures. Return authorized excerpts when possible. Fail closed on permission errors.
3. **Training.** Replace bounded draft JSON with indexed example rows and immutable manifests. Fair queues need per-tenant limits, idempotent job IDs, leases, cancellation and checksum-verified recovery. Estimate daily GPU hours as 200 times measured mean job hours. Reserve inference capacity separately. Current interactive free notebooks cannot provide scheduled capacity. No unattended training is enabled.
4. **Operations.** Trace request IDs across authorization, retrieval, generation and verification. Alert on queue age, saturation, stale indexes, permission failures, error rate and latency. Target first verified answer content within two seconds, p95 completion below ten seconds and 99.9% availability (43.2 minutes of downtime per 30 days). Current buffered answers need separate first-content measurements. Test failover, restore backups and replay ingestion from manifests.
5. **Cost and validation.** Compute cost per 1,000 successful questions as 1,000 times total serving, storage, database and network cost divided by successful questions over the same period. Report training separately. **No production cost was measured.** For capacity planning only, the illustrative estimate below assumes self-hosted 4-bit 1.5B–3B base + LoRA serving on spot/reserved L4-class GPUs at roughly USD 0.35–0.70/GPU-hour, ~50% average utilization, ~35–50% of traffic resolved deterministically (calculator/direct facts/cache without GPU generation), and ~450 input + 120 output tokens per generated call:

| Cost component (planning assumption only) | Illustrative USD / 1,000 requests | Biggest cost driver |
|---|---:|---|
| Shared GPU inference (base + LoRA, batched) | USD 0.12 – 0.35 | Tail latency, unbatched traffic peaks and model parameter count |
| Embedding & hybrid search compute | USD 0.02 – 0.06 | Passage count per tenant and per-query index rebuilds (fix first!) |
| Managed PostgreSQL + pgvector + replicas | USD 0.04 – 0.12 | Read replica count, vector scan memory and write amplification |
| API replicas, object storage, logs & egress | USD 0.03 – 0.08 | Log retention, trace sampling and document download volume |
| **Illustrative total (serving only)** | **USD 0.21 – 0.61** | **GPU hours reserved for peak QPS when traffic is bursty** |

Validate planning ranges using sustained mixed HTTP traffic, GPU throughput, utilization and actual invoices. Track first content, completion, errors and resource use separately.
