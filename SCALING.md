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
