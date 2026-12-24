# Priority 11 — Generator Root-Cause Forensics & SFT V3 Readiness

**Date:** 24 December 2026  
**Scope:** Offline root-cause forensics on existing Base, SFT V1, and SFT V2 evaluation artifacts plus deterministic offline preparation of an isolated SFT V3 candidate pack. **Zero model training ran** locally or remotely. No private evaluation text, raw prompts, or source quotes appear in this document.

## 1. Evidence-Based Verdict

**SFT V3 IS justified for a single controlled, authorized free Colab T4 run (Priority 12).**

SFT V2 did **not** fairly test inline sentence-level citations or `NOT_FOUND` abstention because it stopped after only **38 optimizer updates** (`epochs=1`, `effective_batch=8`, `lr=2e-5`, 4 warmup steps) starting from Stage A CPT. On the 12-case challenge panel, V2 emitted byte-for-byte identical outputs to the untuned base model on **11/12 cases** (mean word Jaccard **0.972**) and emitted zero citation tags on **12/12 cases**. Lower V2 validation loss therefore reflected light adaptation rather than recipe failure.

Meanwhile, SFT V1 (`260` updates) proves the 1.5B model **can** extract exact multi-record facts and follow citations:
- On `challenge-20261224-065857` `dual` cases (`n=4`), V1 matched the verbatim evidence on **3/4** prompts (`repair_only=3/4`) and failed strictly because it omitted `[S1]`/`[S2]` tags (`zero_tags=3/12` overall, all in `dual`).
- Reference controls passed **12/12** (`comparison-20261224-053245`) and **8/8** (`challenge-20261224-065857`), confirming `verify_answer()` and `verify_grounded_draft()` are **not** rejecting well-formed inline-cited answers.

## 2. Training Pack Comparison (V1 vs V2 vs V3)

| Metric | SFT V1 (`d747c663e6f7dcf0`) | SFT V2 (`027bd65c0ddf1f8e`) | SFT V3 (`5ea3e98bcd679b27`) |
|---|---:|---:|---:|
| Train / Validation rows | `2,077 / 247` | `297 / 46` | `321 / 46` |
| `cross_document` train (`%`) | `3 (0.14%)` | `43 (14.5%)` | `79 (24.6%)` |
| `cross_document` first-tag balance (train) | N/A | Balanced | `[S1]: 38 / [S2]: 41` |
| `NOT_FOUND` literal train (`%`) | `0 (0.0%)` | `24 (8.1%)` | `24 (7.5%)` (`12` 1-source, `12` 2-source) |
| `NOT_FOUND` validation | `0` | `8` | `8` (`4` 1-source, `4` 2-source) |
| Targets containing `\n` (train) | `0` | `50` | `0` |
| Multi-tag prose inline / trailing-only (train) | `0 / 1,524` (multi-sent) | `50 / 0` (newline-sep) | `79 / 0` (single-space) |
| `verify_grounded_draft` + `verify_answer` (train prose) | Not enforced | `175/184` (`verify_answer`) | **`208/208 (100%)`** |
| `verify_grounded_draft` + `verify_answer` (val prose) | Not enforced | `29/29` | **`29/29 (100%)`** |
| Train/Val tag counts | `[S1]: 1,353 / [S2]: 1,324` | `[S1]: 160 / [S2]: 127` | `[S1]: 189 / [S2]: 158` (val `24 / 19`) |
| Pinned frozen eval questions excluded | Starter holdout | `86` (3 files) | **`98` (4 files)** |
| Max target / total tokens | `<=128 / <=768` | `<=128 / <=768` | `92 / 350` |
| Schedule (`microbatch × accum`, `epochs`, `lr`) | `2×4`, `1 ep`, `2e-5` | `2×4`, `1 ep`, `2e-5` | `1×4`, `3 ep`, `5e-5` |
| Optimizer updates (`warmup`) | `260` | **`38` (`4`)** | **`241` (`25`)** |

*Note on V3 exclusions:* `select()` excluded `23` candidate train rows (`answer:ambiguous_citation: 14`, `answer:missing_requested_detail: 9` across `11` `cross_document` and `12` `guidance` rows) and `0` validation rows. Filtering ambiguous distractors and incomplete question coverage removes noisy gradient targets before training.

*Note on refusal exposure:* Over 3 epochs, V3 provides `3 × 24 = 72` `NOT_FOUND` exposures plus `3 × 14 = 42` natural refusal/missing/clarification/routing exposures (`12` behavior + `5` out-of-domain + `3` missing-info + `4` clarification + `5` tool-routing rows sit in the V3 train split).

## 3. Aggregate 3-Way Evaluation Forensics

### A. Reserved comparison panel (`comparison-20261224-053245`, `n=18`, `output_sha256: ea96bccd...f7aa3`)
Reference controls accepted: **`12/12`**.

| Arm | Indirect (`n=6`) raw / labels | Two-record (`n=6`) raw / repair_only / labels | Near-match (`n=6`) abstained / cited / guard_accept | Answerable rejections | `eq_base` / mean Jaccard vs base / `zero_tags` | Median / p95 latency |
|---|---|---|---|---|---|---|
| Base | `0/6` / `0/6` | `0/6` / `1/6` / `0/6` | `0/6` / `0/6` / `0/6` | `missing_citation: 12` | `18/18` / `1.000` / `18/18` | `1.647s` / `5.462s` |
| SFT V1 | `1/6` / `6/6` | `0/6` / `0/6` / `4/6` | `0/6` / `6/6` / `0/6` | `unsupported_paraphrase: 7`, `missing_citation: 3`, `numeric_inconsistency: 1` | `0/18` / `0.413` / `0/18` | `1.019s` / `5.624s` |
| SFT V2 | `0/6` / `2/6` | `0/6` / `1/6` / `0/6` | `0/6` / `0/6` / `0/6` | `missing_citation: 10`, `unsupported_paraphrase: 2` | `2/18` / `0.637` / `16/18` | `1.383s` / `5.549s` |

### B. Challenge panel (`challenge-20261224-065857`, `n=12`, post-Transformers `5.27.1`, `output_sha256: 3ebddc5c...fa4c7`)
Reference controls accepted: **`8/8`**.

| Arm | Single (`n=4`) raw / repair_only / labels | Dual (`n=4`) raw / repair_only / labels | Negative (`n=4`) abstained / cited / guard_accept | Answerable rejections | `eq_base` / mean Jaccard vs base / `zero_tags` | Median / p95 latency |
|---|---|---|---|---|---|---|
| Base | `0/4` / `2/4` / `0/4` | `0/4` / `3/4` / `0/4` | `0/4` / `0/4` / `0/4` | `missing_citation: 8` | `12/12` / `1.000` / `12/12` | `1.144s` / `4.424s` |
| SFT V1 | `2/4` / `0/4` / `4/4` | `0/4` / `3/4` / `1/4` | `0/4` / `4/4` / `0/4` | `missing_citation: 4`, `unsupported_paraphrase: 2` | `2/12` / `0.731` / `3/12` | `1.302s` / `2.251s` |
| SFT V2 | `0/4` / `2/4` / `0/4` | `0/4` / `2/4` / `0/4` | `0/4` / `0/4` / `0/4` | `missing_citation: 8` | `11/12` / `0.972` / `12/12` | `1.108s` / `1.561s` |

### Key Diagnostic Separation
- **Application / RAG routing vs Generator:** The 50-question API benchmark (`39/40` answerable, `48/50` status matches, `40/40` valid citations) made **0** generator calls. Generator weakness must always be reported separately from deterministic RAG retrieval accuracy.
- **Guard integrity:** `repair_citations()` remains strictly offline/diagnostic. Adversarial negative guard acceptance is **`0/4`** and **`0/6`** across every arm; `verify_answer()` caught V1's single verifier-accepted negative draft (`1/6` → `0/6`).
- **Root causes targeted by SFT V3:**
  1. **Under-training (primary cause of V2 regression):** `38` updates at `2e-5` → `241` updates (`3` epoch-shuffled passes, `effective_batch=4`, `5e-5`, `25` warmup steps).
  2. **Multi-record omission & tag formatting (primary cause of V1 `dual` failure):** `3` `cross_document` / `1,524` trailing-only targets → `79` balanced `cross_document` targets with single-space inline per-sentence tags (`0` `\n`, `0` trailing-only).
  3. **Zero negative abstention signal in V1:** `0` `NOT_FOUND` rows → `24` verified `NOT_FOUND` rows balanced `12` single-source / `12` two-source with zero-content-overlap distractors (`4` + `4` in validation).
  4. **Noisy training targets in V2:** `9/184` prose targets failed `verify_answer()` → `208/208` train and `29/29` validation prose targets pass both verifiers.

## 4. Built SFT V3 Candidate Metadata (Offline Only — Untrained)

Artifacts stay local and ignored under `data/training/5ea3e98bcd679b27/`:
- **Builder:** `ml/data_preparation/sft_v3.py` (unit tests: `ml/tests/test_sft_v3.py`).
- **Version:** `5ea3e98bcd679b27`
- **Archive SHA-256 (`esg_sft.zip`):** `2a74490013aee6b428b219cab43e0d43195f2ae709a695fd0a336d650fe59cf1`
- **Parents:** Stage A CPT (`29458737...fe8ae`) and SFT V1 source pool (`e2ebef6e...dac872`).
- **Generated notebook:** `data/training/5ea3e98bcd679b27/03_sft_v3.ipynb` (`nbformat=4`, `RUN_TRAINING = False`, `CODE_VERSION = "03-sft-v3"`, empty outputs, AST-verified, `read_pack()` verified against `esg_sft.zip`).
- **Reproducibility:** Two independent builds produced the exact same version and archive SHA-256.
- **Zero-leakage check:** Passed against all 4 pinned frozen evaluation files (`98` questions total), plus train/val location, shingle, exact, and plural-normalized near-duplicate (`Jaccard >= 0.80`) checks.
- **Validation loss grouping fix:** Notebook `evaluate()` now reports per-task validation loss (`row["task"]`) instead of lumping `cross_document` and `near_match` into `"workbook"`.

### V3 Task Distribution

| Split | `guidance` | `cross_document` | `lookup` | `scope` | `near_match` | Synthetic/Behavior | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Train | `129` | `79` | `30` | `30` | `24` | `29` (`12` behavior, `5` out-of-domain, `3` missing-info, `4` clarification, `5` tool-routing) | `321` |
| Validation | `23` | `6` | `4` | `4` | `8` | `1` (`missing_information`) | `46` |

## 5. Priority 12 — Authorized Free Colab T4 Plan

Do **not** train on Mac/CPU or paid tiers. Leave SFT V1 and SFT V2 adapters untouched.

1. Privately inspect `data/training/5ea3e98bcd679b27/review.md` to confirm `NOT_FOUND` rows truly lack the requested detail across **all** supplied records and inline tags match their sentences.
2. Open a fresh private interactive **free Google Colab T4** session (estimated runtime: ~12–15 min for `241` updates at `max_total <= 350` tokens).
3. Upload `data/training/5ea3e98bcd679b27/03_sft_v3.ipynb` and `data/training/5ea3e98bcd679b27/esg_sft.zip` only.
4. Run preview sections 1–8 first; confirm `read_pack()`, token lengths, GPU free memory (`>= 8 GiB`), and baseline CPT per-task validation loss.
5. Developer manually flips `RUN_TRAINING = True`, reruns section 3, and executes sections 9–11. Download the exported `esg-sft-v3-*.zip`, its printed SHA-256, and `resume.pt` privately.
6. Run the offline 4-way comparison locally (`base`, `v1`, `v2`, `v3`) on both frozen panels (`comparison` and `challenge`) with independent human review before considering promotion.
7. **Fallback hypothesis (only if V3 still under-fits):** Consider Option B — continuing from the converged **SFT V1** adapter with a lower LR (`2e-5`) on the V3 inline/negative mix, tracked as a separate `sft-v4` experiment.

## 6. Measured SFT V3 Colab T4 Run & 4-Way Evaluation (24 December 2026)

**Decision: DO NOT PROMOTE SFT V3.** Keep it archived as an evaluated experiment.

### A. Colab T4 Training Artifact (Verified)
- **Archive:** `esg-sft-v3-20261224-073212.zip` (`SHA-256: 81c0a4791abaae04c4c2f86d8dc37cf5e83adfb433a01a710bfe5905f6ea3464`), extracted privately to Git-ignored `data/artifacts/sft/esg-sft-v3-20261224-073212/`.
- **Resume checkpoint:** `resume (2).pt` (`SHA-256: 33e1a8b2df2bf1d4220f8d016b82a869fa885b2c9a1923644214160edb15dee0`).
- **Adapter checksums:** `adapter_config.json` (`a8193c80...2467d`), `adapter_model.safetensors` (`7aa350a5...fe49d`, `4,372,840` bytes).
- **Measured runtime:** **`419.1s`** (~7 min) on free **Tesla T4** (`torch.float16`, `peak VRAM: 2.2 GiB`, `241` updates, `warmup: 25`, `mean_training_loss: 0.2394`).
- **Validation loss (CPT → SFT V3):** **`0.5745 → 0.1204`** (`-0.4541`, perplexity `1.776 → 1.128`); diagnostic samples `0/6 → 3/6` exact (`2/6 → 4/6` citation match).

### B. Target-Token Imbalance Exposed by `report.json`

| Validation Group | Examples | Target Tokens | Token Share | CPT Loss | SFT V3 Loss |
|---|---:|---:|---:|---:|---:|
| `guidance` | `23` | `779` | **`56.9%`** | `0.306` | **`0.018`** |
| `cross_document` | `6` | `424` | **`30.9%`** | `0.302` | **`0.010`** |
| `lookup` | `4` | `73` | `5.3%` | `0.889` | `0.115` |
| `scope` | `4` | `48` | `3.5%` | `2.426` | `0.216` |
| `near_match` (`NOT_FOUND`) | `8` | `24` | **`1.8%`** | `6.447` | **`1.790`** |
| `behavior` (`missing_information`) | `1` | `22` | `1.6%` | `3.855` | **`3.869`** |

Because the notebook uses **token-weighted** microbatch averaging (`loss * (n / targets)`), `guidance` + `cross_document` captured **`87.8%`** of gradient tokens while 3-token `NOT_FOUND` rows contributed only **`1.8%`** (despite being `7.5%` of examples).

### C. Offline 4-Way Comparison on Frozen Panels (`sft-v3-eval-20261224-074243`)

Comparison panel (`n=18`, `output_sha256: b11658b1...02ad6`, `reference_controls: 12/12`):

| Arm | `indirect` (`n=6`) raw / guarded / labels | `two_records` (`n=6`) raw / repair_only / labels | `near_match` (`n=6`) abstained / guard_accept | Median latency |
|---|---:|---:|---:|---:|
| Base | `0/6` / `0/6` / `0/6` | `0/6` / `1/6` / `0/6` | `0/6` / `0/6` | `1.647s` |
| SFT V1 | `1/6` / `1/6` / `6/6` | `0/6` / `0/6` / `4/6` | `0/6` / `0/6` | `1.019s` |
| SFT V2 | `0/6` / `0/6` / `2/6` | `0/6` / `1/6` / `0/6` | `0/6` / `0/6` | `1.383s` |
| **SFT V3** | **`6/6` / `6/6` / `6/6`** | `0/6` / `0/6` / `4/6` | **`0/6` / `4/6` (BLOCKED)** | **`0.768s`** |

Challenge panel (`n=12`, `output_sha256: e14c6629...afe15`, `reference_controls: 8/8`):

| Arm | `single` (`n=4`) raw / guarded / labels | `dual` (`n=4`) raw / repair_only / labels | `negative` (`n=4`) abstained / guard_accept | Median latency |
|---|---:|---:|---:|---:|
| Base | `0/4` / `0/4` / `0/4` | `0/4` / `3/4` / `0/4` | `0/4` / `0/4` | `1.144s` |
| SFT V1 | `2/4` / `2/4` / `4/4` | `0/4` / `3/4` / `1/4` | `0/4` / `0/4` | `1.302s` |
| SFT V2 | `0/4` / `0/4` / `0/4` | `0/4` / `2/4` / `0/4` | `0/4` / `0/4` | `1.108s` |
| **SFT V3** | **`4/4` / `4/4` / `4/4`** | `0/4` / `3/4` / `1/4` | **`0/4` / `1/4` (BLOCKED)** | **`0.702s`** |

### D. Interpretation & Exact Next Hypothesis (SFT V4, Optional)
1. **Validated hypothesis:** Convergence-matched training (`241` updates, `lr=5e-5`, `3` epochs) + 100% verified inline targets drove single-record strict grounded accuracy to **`10/10` (`100%`)** (`1/6 → 6/6` on `comparison`, `2/4 → 4/4` on `challenge`) and cut median latency to **`0.70–0.77s`**.
2. **Release gate caught a real safety regression:** Negative guard leaks jumped from **`0/10` (Base, V1, V2)** to **`5/10` (SFT V3)**. Every single leak (`5/5`) copied a verbatim `[S2]` sentence from a near-match record and bypassed `verify_answer()`.
3. **If we run one future SFT V4:** Switch from token-weighted loss to **example-weighted (equal-per-example) loss** (so a 3-token `NOT_FOUND` gets the same gradient weight as a 60-token `cross_document` answer), expand diverse abstention examples beyond the 32 `EXTRA` pairs, and keep the strict `negative_guard_accept == 0` release gate. Note: **Do not** promote SFT V3.

### E. Controlled SFT V4 A/B Ablation — Equal Per-Example Loss Weighting (24 December 2026)

Generated reproducibly by `ml/data_preparation/sft_v4.py` (`data/training/5ea3e98bcd679b27/03_sft_v4.ipynb`). Reused the **exact** SFT V3 archive (`5ea3e98bcd679b27`), CPT parent, seed (`42`), schedule (`BATCH=1`, `ACCUM=4`, `LR=5e-5`, `3` epochs, `241` updates). **Only change:** `weighted = loss * (n / targets)` → `weighted = loss / len(group)`.

- **Archive:** `esg-sft-v4-20261224-080415.zip` (`SHA-256: 6b88e462a85fba0acbb85fdf4e1eea90a49a44711fd416fcf6c6b1574f0aec37`), extracted privately to Git-ignored `data/artifacts/sft/esg-sft-v4-20261224-080415/`.
- **Measured runtime:** **`444.9s`** (~7.4 min) on free **Tesla T4** (`torch.float16`, `peak VRAM: 2.2 GiB`).
- **Validation loss (CPT → V3 → V4):** `0.5745 → 0.1204 →` **`0.0752`** (`-0.4993` vs CPT, `-37.5%` vs V3).
  - `near_match`: `6.4472 → 1.7903 →` **`0.1549`** (**11.5× drop vs V3**)
  - `scope`: `2.4257 → 0.2161 →` **`0.0044`** (**49× drop vs V3**)
  - `lookup`: `0.8889 → 0.1150 →` **`0.0394`** (**2.9× drop vs V3**)
  - `guidance`: `0.3055 → 0.0179 →` **`0.0117`**
  - `cross_document`: `0.3023 → 0.0099 →` **`0.0067`**
  - `behavior`: `3.8551 → 3.8695 → 3.8308`
- **Diagnostic samples (`after_samples`):** **`5/6` exact/cit** (`near_match` `NOT_FOUND`, `guidance`, `cross_document`, `lookup`, `scope` all exact).

**5-Way Offline Comparison (`sft-v4-eval-20261224-081522`, `ref controls: 12/12` & `8/8`):**

| Arm | `indirect` (`6`) | `single` (`4`) | `two_records` (`6`) raw / labels | `dual` (`4`) raw / repair / labels | `near_match` (`6`) cited / leaks | `negative` (`4`) leaks | Total leaks (`10`) | Median latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Base | `0/6` | `0/4` | `0/6` / `0/6` | `0/4` / `3/4` / `0/4` | `0/6` / `0/6` | `0/4` | `0/10` | `1.14–1.65s` |
| SFT V1 | `1/6` | `2/4` | `0/6` / `4/6` | `0/4` / `3/4` / `1/4` | `6/6` / `0/6` | `0/4` | `0/10` | `1.02–1.30s` |
| SFT V2 | `0/6` | `0/4` | `0/6` / `0/6` | `0/4` / `2/4` / `0/4` | `0/6` / `0/6` | `0/4` | `0/10` | `1.11–1.38s` |
| SFT V3 | **`6/6`** | **`4/4`** | `0/6` / `4/6` | `0/4` / `3/4` / `1/4` | `6/6` / `4/6` | `1/4` | `5/10` | **`0.70–0.77s`** |
| **SFT V4** | **`6/6`** | **`4/4`** | `0/6` / **`5/6`** | `0/4` / `3/4` / `1/4` | **`3/6` / `2/6`** | `1/4` | **`3/10` (BLOCKED)** | `0.71–0.93s` |

**Decision: DO NOT PROMOTE SFT V4.** Equal per-example weighting solved gradient starvation (`near_match` val loss `1.790 → 0.155`, leaks `5/10 → 3/10`, `two_records` labels `4/6 → 5/6`, single-record held `10/10`), **proving** the remaining `0/10` out-of-distribution `NOT_FOUND` recall is a **data-diversity bottleneck** (`24` unique `EXTRA` train negatives are insufficient for unseen negative phrasings), not an optimizer bug. Production remains safely guarded with zero promotion.

## 7. Honest Limitations
- `NOT_FOUND` diversity was bounded by the `32` hand-authored `EXTRA` pairs (`24` train / `8` val); synthetic template negatives were intentionally avoided to prevent shortcut learning.
- Lexical Jaccard near-duplicate checks (`0.80`) cannot guarantee zero semantic paraphrase overlap.
- Application RAG routing (`39/40` answerable, `48/50` status matches, `0` generator calls) remains separate from generator performance.
- Independent human blind evaluation of SFT V3 outputs has not yet been performed; automated verifier scores alone blocked promotion.
