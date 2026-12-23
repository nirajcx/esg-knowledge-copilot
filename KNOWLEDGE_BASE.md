# ESG knowledge base

The shared corpus covers selected UK greenhouse gas accounting, water, resource use and reporting topics. It is a starting point for domain adaptation. It does not cover Indian BRSR requirements comprehensively. The 2019 guidance supplies historical concepts and the 2025 workbook supplies factors specific to that year and context. Always match location, reporting period, activity and units before using a factor.

## Shared sources

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). The pipeline targets selected prose and factual rows. Exclude logos, personal information and material with separate third-party rights. Recheck the terms and content before adding sources.

| Source and publisher | Version | Cache date (UTC) | Format and size | Use |
|---|---|---|---|---|
| [GHG methodology, DESNZ](https://assets.publishing.service.gov.uk/media/6846b0870392ed9b784c0187/2025-GHG-CF-methodology-paper.pdf) | 2025 | 2026-12-22 | PDF, 157 pages | Domain prose, definitions, guidance and multi-source answers |
| [Environmental reporting guidelines, Defra and BEIS](https://assets.publishing.service.gov.uk/media/67161e8696def6d27a4c9ab3/environmental-reporting-guidance-secr-march-2019.pdf) | March 2019 | 2026-12-22 | PDF, 152 pages | Environmental management and historical reporting concepts |
| [Company reporting factors, DESNZ](https://assets.publishing.service.gov.uk/media/6846b6ea57f3515d9611f0dd/ghg-conversion-factors-2025-flat-format.xlsx) | 2025 v1 | 2026-12-22 | XLSX, 8,748 sheet rows including headers | Evidence-based selection, units, lookup and calculator inputs |

The [source registry](ml/data_preparation/sources.py) pins each download URL and SHA-256. The local `data/public/manifest.json` records publisher, version, size, URL, digest, access, eligibility and use. Its timestamp comes from cached file modification time, which is an approximation of the download time. Two previously downloaded 2025 files were reused after digest checks. Publisher pages provide context for the [2025 factors](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) and [reporting guidance](https://www.gov.uk/government/publications/environmental-reporting-guidelines-including-mandatory-greenhouse-gas-emissions-reporting-guidance).

## Reproduce locally

Place the nine unmodified reference files directly in the ignored `data/raw/` directory. Use Python 3.12 from the repository root.

```sh
uv run --locked python -m scripts.prepare_data
uv run --locked python -m ml.data_preparation.dataset
```

The first command indexes seven tenant sources into 87 passages and keeps the restricted finance document separate. The README and starter questions are reserved. Source hashes, file names, access groups and parsing warnings stay under `data/processed/northwind/manifests/`. None of the tenant sources qualify for shared training.

The second command needs only the original starter CSV from the private directory. It reserves the ten questions and 40 additional checks locally before preparing any examples. Missing government files are downloaded from the registry. A digest mismatch stops the build. All outputs stay under ignored `data/`.

## Dataset c4a7cc125bab0cfc

| Objective | Train | Validation |
|---|---:|---:|
| Causal language modeling on short PDF passages | 328 | 88 |
| Supervised question answering | 2,013 | 235 |

- The same PDF page partition applies to both objectives. Page numbers are one-based PDF positions. Answers extracted from guidance must occur on the designated whitespace-normalized page.
- Factor examples use positive aggregate kg CO2e rows from the Factors by Category sheet. Rows for alternative units of an activity share a split. The evidence preserves original spreadsheet row numbers and nonempty cell values. Present this evidence to the model for workbook questions. Arithmetic belongs in an application tool.
- Three training questions pair a methodology passage with a workbook row. Twelve authored behavior examples cover clarification, abstention, privacy and scope. These have no source quotation.
- The build checks unsafe patterns, duplicate normalized questions, source locations, quotations, numerical support and word-set overlap of at least 80% with a held-out question. Similarity checks can miss paraphrases. The final evaluation remains local in `data/evaluation/heldout.jsonl`. The extra cases include source pointers or grading criteria and still need human scoring review. The upload case needs a synthetic fixture and the follow-up case needs its preceding turn.
- The training set contains 1,928 single-workbook examples, 70 guidance questions, three cross-document questions and 12 behavior examples. Repeated structures make performance on this validation split a weak proxy for general ESG ability. Review coverage, source applicability and answer quality before training. A configurable generation provider and a full review interface remain future work.

Inspect `data/training/c4a7cc125bab0cfc/review.md` for one example per available task and split. The complete JSONL files are in the same directory. The original combined pilot archive was `public_esg.zip`, containing four JSONL files and their public manifest. Its SHA-256 on the verified build is `15c44d68dc6803b34c982477ffdaeba0fe8898b2bc13781031b0063c2733e803`. The version is the first 16 hex characters of the manifest digest. Each JSONL has a separate checksum so compression differences can be distinguished from data changes.


## Internal continued pretraining build

Use `uv run --locked python -m ml.data_preparation.cpt` from the repository root with both original archives, their raw source caches and the starter questions present. The importer pins both parent ZIPs, checks raw source digests and accepts only domain records. The expansion input is `esg-data-expansion/esg_domain_expansion.zip`. Keep the expansion, the resulting ZIP and model artifacts private. The developer confirmed permission for internal use of the Indian materials. No public redistribution is assumed.

The [builder](ml/data_preparation/cpt.py) produces `data/training/521d39b01a6bc145/esg_cpt.zip` with SHA-256 `294587371a7d1a308dfaf8859052df9b884a43bf7a749edb8e6cfa736cdfe8ae`. It contains two domain JSONL files and a source manifest. The local audit.json records source counts and exclusion reasons outside the archive.

| Selection from 2,714 candidate passages | Count |
|---|---:|
| Table or template sources excluded | 106 |
| Noisy, unsafe or incomplete passages excluded | 289 |
| Duplicates or shared sequences of 20 normalized words excluded | 388 |
| EU training examples omitted for balance | 476 |
| Training passages | 1,165 |
| Validation passages | 290 |

The merge preserves parent partitions and prioritizes validation passages when text repeats. It keeps contiguous prose from expansion records and limits EU training words to twice the non-EU total. EU text still contributes 71,795 of 107,700 whitespace-separated training words. Validation is not reweighted. The counts are independent of the Qwen tokenizer. Source page fields identify the original passage's starting page. Automated overlap checks cannot exclude semantic paraphrases. Historical regulatory material requires current source checks for live answers. The 50 evaluation cases and all SFT records remain outside this pack.

An optional offline semantic index (`shared_bge_small_v15.f32`, `1,165 × 384` float32, `1,789,440` bytes, SHA-256 `2ad7cbda82068f6e1bf8602eaf215f23d54592acbfc3925c2a9aec334d1e7fa7`) is built from this immutable training partition only by `uv run --offline --locked --group inference python -m scripts.build_shared_index`. It stays outside Git beside the archive and is verified against both the CPT digest and pinned BGE revision/checksum on load.

## Internal supervised dataset

Build with `uv run --locked python -m ml.data_preparation.sft` after restoring the two original parent ZIPs, original UK source cache, private starter CSV, internal CPT archive and the verified Stage A adapter ZIP. The [builder](ml/data_preparation/sft.py) pins the inputs and rechecks the workbook values, units, source locations, extraction answers and original cross-document bridges. It checks normalized prompts against the 50 reserved questions and rejects shared source locations or normalized 20-word evidence sequences across splits.

The 4,526 candidates yielded 2,077 training and 247 validation records. The 2,248 original pairs are joined by 58 [rewritten questions](ml/data_preparation/curation.py) targeting literal matching passages from the same Stage A partition and 18 selected synthetic situations with newly authored responses. The other 2,202 candidates remain in the ignored pending_review.jsonl, including all 141 automatically paired cross-document examples. The three original cross-document examples retain verified links to two sources. The synthetic examples have no citations.

Source order is shuffled deterministically. Single-source questions can include a second, competing record from the same split. References such as [S1] are local to the prompt. A serving layer must map these labels to authorized records and verify factual support. The training distribution includes 1,928 single-workbook prompts, 117 extractive guidance prompts, 3 cross-document cases and 29 behavioral examples. Repeated patterns and only one behavioral validation example limit generalization claims. The selection is automated with authored edits and has no human approval claim.

The private `data/training/d747c663e6f7dcf0/esg_sft.zip` contains two JSONL files, manifest, CPT adapter configuration and weights. Its SHA-256 is `e2ebef6e9392e3a7199f58cd8aa50d73e6ebf8f0100b9a66d57d4af594dac872`. Local review samples are in review.md beside the archive. Never commit or publish this directory.
