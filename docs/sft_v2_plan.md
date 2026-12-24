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
2. Only after authorization, use the matching `03_sft_v2.ipynb` and `esg_sft.zip` in a fresh private interactive free GPU session. Training defaults off. The notebook starts from Stage A, saves every ten updates and at completion, and uses a separate v2 run prefix. The completed run recorded 38 updates for one epoch.
3. Score the exact uncited `NOT_FOUND` sentinel separately in offline evaluation before considering serving integration. The live verifier still requires citations for factual replies. Measure false abstentions, workbook regressions and raw versus repaired results separately. No accuracy gain has been measured.

## Interpretation

The V2 dataset introduced inline citations and literal abstention examples. The shorter run changed several variables at once. See [the later comparison](sft_v3_readiness.md) for the data mix and frozen results, and [the evaluation record](evaluation.md) for the prompt experiment.
