# Stage B SFT v2 Training Plan (Authorized Colab T4 Only — Not Executed)

**Status:** Recommendation only. **No training has been started.** All training requires an explicitly authorized, private, interactive free Google Colab or Kaggle GPU session.

## Why Additional Training Is Genuinely Necessary

Prompt engineering alone cannot fix Stage B's acceptance rate (`0/18` raw accepted answers on the 18-case regression benchmark). Inspecting the Stage B training archive (`d747c663e6f7dcf0`) and running a controlled offline Apple MPS prompt experiment revealed exact structural root causes:

1. **100% citation-format mismatch in training data:** Out of `1,531` multi-sentence examples in `sft_train.jsonl`, **`1,531 / 1,531` (`100%`) had partial/trailing-only citations** and **`0 / 1,531`** had per-sentence inline `[S1]`/`[S2]` tags.
2. **Task skew:** `1,928` workbook-style examples vs only `117` guidance examples and `62` abstention/refusal/clarification examples (`54` missing + `3` missing_information + `5` out_of_domain_refusal).
3. **Out-of-distribution prompt penalty:** Adding explicit verbatim/per-sentence instructions at serving time (Treatment A) **dropped** valid citation syntax from **`16/18 → 12/18`** and **increased** median latency from **`3.373 s → 4.045 s`** (`p95`: `6.043 s → 6.852 s`), while still paraphrasing `11/18` drafts (`1/18` exact-span repaired, `0/6` abstained).

## Recommended Dataset & Training Changes for SFT v2

1. **Per-sentence inline citations:** Update `ml/data_preparation/sft.py` so every factual sentence in every multi-sentence training target carries its exact supporting `[S1]` / `[S2]` tag.
2. **Verbatim extractive grounding:** For prose guidance targets, teach the model to copy exact supporting sentence spans verbatim (preserving numbers, units, dates, negations, exceptions, and obligations).
3. **Balanced task mix:** Expand `guidance`, `cross_document`, and **adversarial near-match abstention (`NOT_FOUND`)** examples so workbook lookups no longer dominate 92.4% of validation targets.
4. **Hard evaluation gate:** Hold out a brand-new untouched independent evaluation set before generating SFT v2 data; evaluate `base` vs `Stage B v1` vs `Stage B v2` on **raw accepted answers**, **repaired answers**, **abstention**, **adversarial false positives**, and **blinded human grades**.
5. **Reproducible Colab run:** Continue from the pinned Stage A CPT adapter (`esg-cpt-20261222-192632`, SHA-256 `b5bfc266...d293`) on free T4 with checkpoint recovery enabled every 10 updates. Do **not** overwrite Stage B v1 artifacts.
