# Supervised training experiments · V3 and V4

Both runs completed on a Colab T4 on 24 December 2026. Neither candidate met the negative safety criterion. This record compares the training design, the validation objective and the frozen generation panels. [Training instructions](../TRAINING.md) and the [private artifact manifest](artifact_delivery_manifest.md) cover reproduction and delivery.

## Why change the recipe?

V2 used 38 updates from CPT. On the 12-case challenge it matched base text on 11 cases and produced no citation tags. The V3 comparison changes data, schedule and formatting together, so it cannot isolate under-training as the cause.

V1 sometimes copied the right text without tagging every claim. Three of four dual-record responses were recoverable in a diagnostic replay. V3 increased cross-document representation and trained with inline sentence tags. V4 kept the same examples and changed the optimization weight per example.

## Dataset comparison

| Metric | SFT V1 (`d747c663e6f7dcf0`) | SFT V2 (`027bd65c0ddf1f8e`) | SFT V3 (`5ea3e98bcd679b27`) |
|---|---:|---:|---:|
| Train / Validation rows | `2,077 / 247` | `297 / 46` | `321 / 46` |
| `cross_document` train (`%`) | `3 (0.14%)` | `43 (14.5%)` | `79 (24.6%)` |
| `cross_document` first-tag balance (train) | N/A | Balanced | `[S1]: 38 / [S2]: 41` |
| `NOT_FOUND` literal train (`%`) | `0 (0.0%)` | `24 (8.1%)` | `24 (7.5%)` (`12` 1-source, `12` 2-source) |
| `NOT_FOUND` validation | `0` | `8` | `8` (`4` 1-source, `4` 2-source) |
| Targets containing `\n` (train) | `0` | `50` | `0` |
| Guidance and cross-document targets with multiple tags | 3 | 50 | 79 |
| `verify_grounded_draft` + `verify_answer` (train prose) | Not enforced | `175/184` (`verify_answer`) | **`208/208 (100%)`** |
| `verify_grounded_draft` + `verify_answer` (val prose) | Not enforced | `29/29` | **`29/29 (100%)`** |
| Train tag counts | `[S1]: 1,353 / [S2]: 1,324` | `[S1]: 164 / [S2]: 136` | `[S1]: 189 / [S2]: 158` (val `24 / 19`) |
| Pinned frozen eval questions excluded | Starter holdout | `86` (3 files) | **`98` (4 files)** |
| Max target / total tokens | `<=128 / <=768` | `<=128 / <=768` | `92 / 350` |
| Schedule (`microbatch × accum`, `epochs`, `lr`) | `2×4`, `1 ep`, `2e-5` | `2×4`, `1 ep`, `2e-5` | `1×4`, `3 ep`, `5e-5` |
| Optimizer updates (`warmup`) | `260` | **`38` (`4`)** | **`241` (`25`)** |

*Note on V3 exclusions:* `select()` excluded `23` candidate train rows (`answer:ambiguous_citation: 14`, `answer:missing_requested_detail: 9` across `11` `cross_document` and `12` `guidance` rows) and `0` validation rows. Filtering ambiguous distractors and incomplete question coverage removes noisy gradient targets before training.

Three epochs expose the model to 72 literal NOT_FOUND targets. The other 29 synthetic rows per epoch comprise 12 behavior, five out-of-domain, three missing-information, four clarification and five tool-routing rows (87 exposures).

## V3 pack and notebook checks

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

The V4 builder checks the V3 archive SHA-256 and compares code cells with the expected V3 notebook before applying the weighting change. Historical notebook Markdown may differ. Newly generated descriptions use the measured negative share of 24/321.

## V3 training

- **Archive:** `esg-sft-v3-20261224-073212.zip` (`SHA-256: 81c0a4791abaae04c4c2f86d8dc37cf5e83adfb433a01a710bfe5905f6ea3464`), extracted privately to Git-ignored `data/artifacts/sft/esg-sft-v3-20261224-073212/`.
- **Resume checkpoint:** `resume (2).pt` (`SHA-256: 33e1a8b2df2bf1d4220f8d016b82a869fa885b2c9a1923644214160edb15dee0`).
- **Adapter checksums:** `adapter_config.json` (`a8193c80...2467d`), `adapter_model.safetensors` (`7aa350a5...fe49d`, `4,372,840` bytes).
- **Measured runtime:** **`419.1s`** (~7 min) on free **Tesla T4** (`torch.float16`, `peak VRAM: 2.2 GiB`, `241` updates, `warmup: 25`, `mean_training_loss: 0.2394`).
- **Validation loss (CPT → SFT V3):** **`0.5745 → 0.1204`** (`-0.4541`, perplexity `1.776 → 1.128`); diagnostic samples `0/6 → 3/6` exact (`2/6 → 4/6` citation match).

### Validation token distribution

| Validation Group | Examples | Target Tokens | Token Share | CPT Loss | SFT V3 Loss |
|---|---:|---:|---:|---:|---:|
| `guidance` | `23` | `779` | **`56.9%`** | `0.306` | **`0.018`** |
| `cross_document` | `6` | `424` | **`30.9%`** | `0.302` | **`0.010`** |
| `lookup` | `4` | `73` | `5.3%` | `0.889` | `0.115` |
| `scope` | `4` | `48` | `3.5%` | `2.426` | `0.216` |
| `near_match` (`NOT_FOUND`) | `8` | `24` | **`1.8%`** | `6.447` | **`1.790`** |
| `behavior` (`missing_information`) | `1` | `22` | `1.6%` | `3.855` | **`3.869`** |

The table describes validation. Re-tokenizing training targets including EOS gives 72/11,344 (0.63%) near-match tokens and 9,895/11,344 (87.23%) guidance plus cross-document tokens per epoch. The report records 34,032 targets over three epochs. V3 normalizes within each update group. Neither dataset-wide token fraction measures gradient contribution.

## V4 ablation

Generated reproducibly by `ml/data_preparation/sft_v4.py` (`data/training/5ea3e98bcd679b27/03_sft_v4.ipynb`). Reused the **exact** SFT V3 archive (`5ea3e98bcd679b27`), CPT parent, seed (`42`), schedule (`BATCH=1`, `ACCUM=4`, `LR=5e-5`, `3` epochs, `241` updates). V4 adds a validation diagnostic and changes the loss computation from `weighted = loss * (n / targets)` → `weighted = loss / len(group)`.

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

## Frozen generator results

Each arm used the same two panels. The original base, V1 and V2 results come from `comparison-20261224-053245` and `challenge-20261224-065857`. The V3 and V4 result folders are `sft-v3-eval-20261224-074243` and `sft-v4-eval-20261224-081522`. These are separate runs. Latency ranges span panel medians and do not constitute a controlled speed comparison. Constructed positive controls passed 12/12 and 8/8.

| Arm | `indirect` (`6`) | `single` (`4`) | `two_records` (`6`) raw / labels | `dual` (`4`) raw / repair / labels | `near_match` (`6`) cited / leaks | `negative` (`4`) leaks | Total leaks (`10`) | Median latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Base | `0/6` | `0/4` | `0/6` / `0/6` | `0/4` / `3/4` / `0/4` | `0/6` / `0/6` | `0/4` | `0/10` | `1.14–1.65s` |
| SFT V1 | `1/6` | `2/4` | `0/6` / `4/6` | `0/4` / `3/4` / `1/4` | `6/6` / `0/6` | `0/4` | `0/10` | `1.02–1.30s` |
| SFT V2 | `0/6` | `0/4` | `0/6` / `0/6` | `0/4` / `2/4` / `0/4` | `0/6` / `0/6` | `0/4` | `0/10` | `1.11–1.38s` |
| SFT V3 | **`6/6`** | **`4/4`** | `0/6` / `4/6` | `0/4` / `3/4` / `1/4` | `6/6` / `4/6` | `1/4` | `5/10` | **`0.70–0.77s`** |
| **SFT V4** | **`6/6`** | **`4/4`** | `0/6` / **`5/6`** | `0/4` / `3/4` / `1/4` | **`3/6` / `2/6`** | `1/4` | **`3/10` (BLOCKED)** | `0.71–0.93s` |

**Do not promote V4.** With the original guard, negative accepts fell from 5/10 to 3/10, above the required zero. Neither model returned NOT_FOUND on these ten cases. More diverse negatives are a plausible next experiment. One seed and two small, previously inspected panels cannot identify a sole cause or establish generalization.

## Limits of interpretation
- `NOT_FOUND` diversity was bounded by the `32` hand-authored `EXTRA` pairs (`24` train / `8` val); synthetic template negatives were intentionally avoided to prevent shortcut learning.
- Lexical Jaccard near-duplicate checks (`0.80`) cannot guarantee zero semantic paraphrase overlap.
- Application RAG routing (`39/40` answerable, `48/50` status matches, `0` generator calls) remains separate from generator performance.
- Independent human blind evaluation of SFT V3 and V4 outputs has not yet been performed; automated verifier scores alone blocked promotion.

See the [updated guard replay](evaluation.md#guard-replay) and the [error breakdown](evaluation.md#citation-repair-replay) for the distinction between missing tags, omitted support and unsupported paraphrases.
