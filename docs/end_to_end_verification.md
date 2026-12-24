# Serving experiment · three inference modes

**Question.** Can a single local base model switch to a verified tenant adapter and remove it afterward? This historical check used a disposable adapter store on Apple Silicon.

Verified with the authorized synthetic Colab T4 tenant adapter (`run_id`: `068f71ec-48fa-4618-8f77-1e75e43c3932`, `adapter_model.safetensors` SHA-256 `4284d21c62aa4d6fc663ae92c041265ed62137c9862d3a4265bcd9942143d800`, `adapter_config.json` SHA-256 `a9b1c0f1a6a80b5197c1b836d11e1097b2f872a24869c023f8a2d9423ebb49ad`):

| Arm | Measured Latency | Runtime Identity | `layer0.q_proj.lora_B` Norm | Status |
|---|---:|---|---:|---|
| Base (no adapter) | `9.35 s` (incl. cold load) | adapter disabled | — | PASS |
| Shared Stage B SFT | `0.74 s` (warm) | `shared_sft` | `0.153205` | PASS |
| Tenant Colab T4 | `0.80 s` (warm) | `t_50f89ba7fcf86659f4a18228` | `0.017678` | PASS |

- `active_adapter` matched the expected tenant PEFT name exactly.
- `evict(run_id='068f71ec-48fa-4618-8f77-1e75e43c3932')` removed the tenant adapter cleanly: `['shared_sft', 't_50f89ba7fcf86659f4a18228'] → ['shared_sft']`.
- Distinct model weights and distinct wording confirmed across base, shared, and tenant arms.

The base measurement includes loading. The warm calls cannot be compared to it as a speedup. Distinct weights and successful eviction establish serving behavior. See the [separate quality diagnostic](evaluation.md#priority-14-verification) for the later shared-parent candidate and the [current audit](final_submission_audit.md) for integration tests.
