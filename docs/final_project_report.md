# ESG Knowledge Copilot
*Engineering report · 24 December 2026*

## What the system can answer

A facility analyst needs to know which rule applied, where the evidence came from and how a value was calculated. The application therefore keeps three decisions separate. Access rules determine which records the analyst can see. Deterministic code resolves quantities and units. A verifier checks generated claims against the selected evidence before display.

On the development benchmark, the application answered **39 of 40 answerable questions**, up from three. The final run made no calls to the generator. The improvement came from routing, extraction and calculation changes. The separate model experiments below explain why the experimental adapters remain unpublished.

## From documents to an answer

```mermaid
flowchart LR
  Browser["Next.js Web UI"] -->|HttpOnly SameSite=Strict Cookie| Proxy["Next.js Route Allowlist Proxy"]
  Proxy -->|Bearer JWT| API["FastAPI Backend"]
  API -->|Live RBAC + RLS| DB[(PostgreSQL 17 + pgvector)]
  DB -->|SKIP LOCKED Lease| Worker["Ingestion Worker"]
  Worker -->|Masked Passages + BGE Vectors| DB
  API -->|Hybrid BM25 + BGE RRF| Ret["Retriever"]
  API -->|Exact Dimensions| Calc["Decimal Calculator"]
  API -->|Bounded LRU + Single Lock| AM["AdapterManager (Qwen 1.5B + LoRA)"]
  AM -->|SHA-256 Verified| Store["data/tenant_adapters/"]
  Ret -->|Eligible evidence| AM
  AM --> Verify["Per-Sentence Evidence Verifier"]
  Calc -->|Checked inputs and units| Output["Response"]
  Verify --> Output
  Output -->|Checked SSE or JSON| Browser
```

The source record retains the original file checksum and a page, section or spreadsheet row. The importer masks sensitive fields and screens suspicious instructions. Seven customer starter files produced 87 passages. Two reference files were reserved. Customer data stayed separate from the shared training corpus.

The retriever combines lexical and vector ranks when embeddings are enabled. Eligibility checks exclude inaccessible or mismatched evidence before prompt construction. A follow-up can carry a facility or reporting period into a new lookup. The service reads the values again under current permissions.

For example, a request about an estimated reading and its replacement deadline needs both a flagged measurement and an applicable rule. A value without its estimate flag can mislead an analyst. The service preserves that qualifier and limits its answer when either source is missing. The [case review](../problems_and_ans.md) covers the related policy and classification failures.

## What training changed

Rank-eight QLoRA adapters let the team adapt Qwen2.5-1.5B-Instruct on a free Colab T4 and share one frozen base across versions. Training from scratch would have required substantially more data and compute. Separate full model copies would have increased memory use as tenants added versions.

| Experiment | Observation | Interpretation |
|---|---|---|
| Continued pretraining | 1,165 training passages. Validation perplexity fell from 13.3984 to 12.3660. | The model predicted held-out domain text more reliably. |
| Original supervised training | 2,077 training examples. Validation answer loss fell from 1.3815 to 0.5661. | Workbook answers dominated target tokens. The aggregate loss says little about policy synthesis. |
| V2 and V3 | V2 passed no strict single-record cases on the combined panels. V3 passed all ten after several changes to data and training. | The experiment cannot isolate which change produced the gain. |
| V4 | With the original guard, equal example weighting reduced negative guard accepts from five to three out of ten. Strict multi-record support stayed at zero out of ten. | Better validation loss still left unsupported answers. |

[Training settings and timings](../TRAINING.md) and [experiment details](sft_v3_readiness.md) distinguish hosted runs from offline checks. Billing was not independently metered.

## How a tenant version reaches review

Studio groups related examples, preserves manual reservations and excludes test cases from the exported snapshot. An operator runs the notebook on a permitted GPU and registers the result. Studio checks the parent, digests and progress history. The local comparison uses frozen questions and a blinded review packet.

```mermaid
flowchart LR
  Q["queued (local snapshot)"] --> E["exported (notebook handoff)"]
  E -->|Register report + safetensors| C["candidate (stored + auto-eval pending)"]
  C -->|Blinded human grade + gate pass| P["published (active_releases pointer)"]
  P -->|Rollback / replaced| C
  C -->|Retire or source delete| R["retired (evicted from MPS)"]
  Q -->|Cancel or source delete| X["cancelled"]
  E -->|Cancel or source delete| X
```

The first synthetic tenant run resumed after ten of twelve updates. A later eight-update run initialized from shared SFT. It produced a final checkpoint but did not test cross-session recovery. Its four Studio cases completed without invoking the generator. In a separate 36-call diagnostic, both the parent and candidate passed two of eight supported questions. There is no measured gain to justify publishing this candidate.

## How to read the evidence

- **Application quality.** The [paired regression](evaluation.md#priority-14-verification) matched the expected status on 48 of 50 cases. All 40 cited replies passed link checks. A valid link does not establish that the answer covered the full question.
- **Generator quality.** The [guard replay](evaluation.md#guard-replay) separates repairable formatting from unsupported content. Previously inspected cases serve as regression tests. The [developer review](evaluation.md#developer-human-review) found that 28 of 54 generator responses were correct but lacked sufficient support. Independent grades are pending.
- **Isolation.** Live role checks, tenant-scoped database policies and source rechecks protect document access. The [serving test](end_to_end_verification.md) confirmed distinct adapter identities and eviction. The [security review](../SECURITY.md) describes limitations around deployment, masking and retention.
- **Capacity.** [Synthetic search measurements](../SCALING.md) show latency growing with the visible corpus. The benchmark excludes generation and network traffic. Production latency, cost and uptime targets remain unverified.

## Next decision

Demonstrate the local prototype with synthetic records. The follow-up [60-case benchmark](evaluation.md#benchmark-v2--fresh-60-case-synthetic-split--dev-baseline-24-december-2026) evaluated a frozen dev split and a one-shot sealed holdout (see [exact holdout metrics](evaluation.md#e-one-shot-sealed-holdout-evaluation-24-december-2026--no-post-holdout-tuning)), while [SCALING.md](../SCALING.md) records the repeated local benchmarks (`1,500`-row search `c=4`: `93.60 → 130.36 QPS`; `3,000`-row `overview` RLS bottleneck flagged). Before releasing a model, eliminate the remaining `1/10` holdout guard leak, improve raw multi-document generation and clarification routing, and obtain independent human grading. Before deploying, validate mixed HTTP/GPU traffic, shared quotas, encrypted storage and deletion under load.

[Setup](../README.md) · [Architecture](../ARCHITECTURE.md) · [Assignment coverage](assignment_compliance_matrix.md) · [Test record](final_submission_audit.md) · [AI disclosure](../AI_USAGE.md)
