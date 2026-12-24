# Stage B SFT v2 preparation

**24 December 2026** · Internal candidate prepared. Hosted training and reload completed. See [measured results](../TRAINING.md). Independent review is pending. The live adapter is unchanged.

## Verified candidate

Use only `data/training/027bd65c0ddf1f8e/`. Earlier exploratory builds are superseded. The ZIP SHA-256 is `87edeb1dadf5157f5fad18a7eb39dcccf76fe38a8fc8468d3dba5fb1f24ea738`.

| Target | Train | Validation |
|---|---:|---:|
| Extractive guidance | 141 | 23 |
| Two documents | 43 | 6 |
| Related evidence missing the requested detail | 24 | 8 |
| Factor and scope lookup | 60 | 8 |
| Synthetic behavior, routing and clarification | 29 | 1 |
| Total | 297 | 46 |

Rebuild from the repository root with the pinned private V1 and CPT archives, original Stage A adapter, local Qwen tokenizer and three frozen evaluation files available.

```sh
uv run --offline --locked --group inference python -m ml.data_preparation.sft_v2
```

The builder fails on a missing or changed reservation. It checks 86 reserved questions using normalized token-set Jaccard similarity at 0.8. It also checks train/validation question similarity, source locations and normalized 20-token evidence windows, including distractors. The new 18-case reservation was frozen before generation and is AI-authored synthetic material. Independent human validation and semantic leakage review remain open. Repeated source sentences within a split are intentional. Compound questions reuse two same-split prompts, so these counts do not measure distinct facts or synthesis ability.

All 213 prose targets passed the application verifier, including 56 multi-sentence targets. Workbook targets were reconstructed from cited rows using the existing unit formatter. The 32 negative questions share records with answerable questions, half with a second distractor. The notebook reader and masking helper accepted all 343 rows. Maximum lengths including EOS were 97 target tokens and 354 total tokens against budgets of 128 and 768. Two builds produced identical ZIP bytes.

## Run and evaluation procedure

1. Review the private `review.md` against the sources, especially negative pairs, historic guidance and compound questions. Confirm permissions for the intended hosted session. Keep review files and all evaluation data local.
2. Only after authorization, use the matching `03_sft_v2.ipynb` and `esg_sft.zip` in a fresh private interactive free GPU session. Training defaults off. The notebook starts from Stage A, saves every ten updates and at completion, and uses a separate v2 run prefix. The 38 updates for one epoch are an estimate from the batch configuration.
3. Score the exact uncited `NOT_FOUND` sentinel separately in offline evaluation before considering serving integration. The live verifier still requires citations for factual replies. Measure false abstentions, workbook regressions and raw versus repaired results separately. No accuracy gain has been measured.

## V1 motivation

Inspecting the Stage B training archive (`d747c663e6f7dcf0`) and running a controlled offline Apple MPS prompt experiment identified risks worth testing.

1. **100% citation-format mismatch in training data:** Out of `1,531` multi-sentence examples in `sft_train.jsonl`, **`1,531 / 1,531` (`100%`) had partial/trailing-only citations** and **`0 / 1,531`** had per-sentence inline `[S1]`/`[S2]` tags.
2. **Task skew:** `1,928` workbook-style examples vs only `117` guidance examples and `62` abstention/refusal/clarification examples (`54` missing + `3` missing_information + `5` out_of_domain_refusal).
3. **Out-of-distribution prompt penalty:** Adding explicit verbatim/per-sentence instructions at serving time (Treatment A) **dropped** valid citation syntax from **`16/18 → 12/18`** and **increased** median latency from **`3.373 s → 4.045 s`** (`p95`: `6.043 s → 6.852 s`), while still paraphrasing `11/18` drafts (`1/18` exact-span repaired, `0/6` abstained).

## Experiment design

1. **Per-sentence inline citations:** Use `ml/data_preparation/sft_v2.py` so every factual sentence in every multi-sentence training target carries its exact supporting `[S1]` / `[S2]` tag.
2. **Verbatim extractive grounding:** For prose guidance targets, teach the model to copy exact supporting sentence spans verbatim (preserving numbers, units, dates, negations, exceptions, and obligations).
3. **Balanced task mix:** Expand `guidance`, `cross_document`, and **adversarial near-match abstention (`NOT_FOUND`)** examples so workbook lookups no longer dominate 92.4% of validation targets.
4. **Hard evaluation gate:** Hold out a brand-new untouched independent evaluation set before generating SFT v2 data; evaluate `base` vs `Stage B v1` vs `Stage B v2` on **raw accepted answers**, **repaired answers**, **abstention**, **adversarial false positives**, and **blinded human grades**.
5. **Reproducible Colab run:** Continue from the pinned Stage A CPT adapter (`esg-cpt-20261222-192632`, SHA-256 `b5bfc266...d293`) on free T4 with checkpoint recovery enabled every 10 updates. Do **not** overwrite Stage B v1 artifacts.
