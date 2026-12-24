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

## Verified inventory at the Priority 6 audit

The three shared pack manifests reference 25 distinct raw files. All 25 cached originals matched their manifest SHA-256. Stage membership includes supporting records and distractors across both splits. CPT uses 24 sources, SFT v1 uses 21 and SFT v2 uses 22. These are historical versions. The manifest is a provenance record and does not confer redistribution rights.

| File | Publisher and version | Packs | SHA-256 |
|---|---|---|---|
| `eu_csddd_2024_1760.pdf` | European Parliament and Council / EUR-Lex · Directive (EU) 2024/1760 (OJ L, 5.7.2024) | CPT, SFT v1, SFT v2 | `64f3237853c9374527c300761bd11066986ae60e9a7a9f882f5e63d1d3d34845` |
| `eu_csrd_2022_2464.pdf` | European Parliament and Council / EUR-Lex · Directive (EU) 2022/2464 (OJ L 322, 16.12.2022) | CPT, SFT v1, SFT v2 | `75e720eb787db9fb125ae527e1590591e45e4672805848022c5d7bd69e6a349e` |
| `eu_esrs_2023_2772.pdf` | European Commission / Publications Office of the European Union (EUR-Lex) · Regulation (EU) 2023/2772 (OJ L, 22.12.2023) | CPT, SFT v1, SFT v2 | `6ec2d176f65db389a9ff0f29c3dadd92dd9e40903a7e6126d234f3da3cdb37d6` |
| `eu_pay_transparency_2023_970.pdf` | European Parliament and Council / EUR-Lex · Directive (EU) 2023/970 (OJ L 132, 17.5.2023) | CPT, SFT v1, SFT v2 | `83b7b677be6c7487b1ecbcb986fb158124438b74c928c53b26582afbaa5f1ba9` |
| `eu_sfdr_2019_2088.pdf` | European Parliament and Council / EUR-Lex · Regulation (EU) 2019/2088 (OJ L 317, 9.12.2019) | CPT, SFT v1, SFT v2 | `6e62af923793ad0ee5ec3cb05d79184505984ae96ef8f6dd4963e9e004b88ba5` |
| `eu_taxonomy_2020_852.pdf` | European Parliament and Council / EUR-Lex · Regulation (EU) 2020/852 (OJ L 198, 22.6.2020) | CPT | `06afd11332ef1f019d83d56aa446c66b4ccff760c7ac58107d295ddf5e384d95` |
| `eu_whistleblower_2019_1937.pdf` | European Parliament and Council / EUR-Lex · Directive (EU) 2019/1937 (OJ L 305, 26.11.2019) | CPT, SFT v1, SFT v2 | `5cfd8ec2a460fbe9e27c60bf14db4aae6b238f7fac4b36b07ff01f70cb01b7d0` |
| `factors.xlsx` | Department for Energy Security and Net Zero · 2025 v1 | SFT v1, SFT v2 | `8bfdb45b81ec4a88e3bdf4584637330f62e6bd09ce1940e654c5d7b7f736de94` |
| `in_sebi_brsr_2021.pdf` | Securities and Exchange Board of India (SEBI) · SEBI/HO/CFD/CMD-2/P/CIR/2021/562 | CPT | `573d7f29c75b62c34fb93f49542af7d496f726f90f7aab41372f925903647062` |
| `in_sebi_brsr_core_2023.pdf` | Securities and Exchange Board of India (SEBI) · SEBI/HO/CFD/CFD-SEC-2/P/CIR/2023/122 | CPT, SFT v1, SFT v2 | `f9f437f1d4a92463c00a07223cfc60d4426d79089d070d080f4209f493945afa` |
| `in_sebi_brsr_guidance_2021.pdf` | Securities and Exchange Board of India (SEBI) · Annexure 2 to SEBI/HO/CFD/CMD-2/P/CIR/2021/562 | CPT, SFT v1, SFT v2 | `23af79ff102507af0360cffe9bcc3e51af308ae0387d5e5d01a2fa412add714a` |
| `in_sebi_lodr_gazette_2023.pdf` | Gazette of India / Securities and Exchange Board of India (SEBI) · Official Gazette Notification (LODR Second Amendment 2023) | CPT | `800e0cf500d5b6700e15ac29d935d0e556cce7f9d96076270bc2c81af89bc8d9` |
| `method.pdf` | Department for Energy Security and Net Zero · 2025 | CPT, SFT v1, SFT v2 | `62774f77c18ba93f6464b8777f44ad74989de43b1f49e087380a38101bd880b1` |
| `reporting.pdf` | UK Government, Defra and BEIS · March 2019 | CPT, SFT v1, SFT v2 | `3ea42e20da70551094edd42a3cbde2188f3c25b38d33be184b6c4643d667c66f` |
| `us_epa_circular_economy.html` | U.S. Environmental Protection Agency · Web guidance | CPT, SFT v1, SFT v2 | `3c0def5c9766bed4a0174124be03ac75d97d24915e6489b4c7d50c4d77c11c04` |
| `us_epa_ghg_basics.html` | U.S. Environmental Protection Agency · Web page (IPCC AR5/AR6 GWP context) | CPT, SFT v1, SFT v2 | `9329ed6b064bf93148041870bb9d0dc489705d68963bd3568e7b1c614a0f3e53` |
| `us_epa_hazardous_waste.html` | U.S. Environmental Protection Agency · Web guidance | CPT, SFT v1, SFT v2 | `12a2b7cdb2ddb21725ffd6177d41c6e5d187c6cec5a401c7cb87acd34d0d0cf5` |
| `us_epa_imp_guide.pdf` | U.S. Environmental Protection Agency (Center for Corporate Climate Leadership) · EPA Inventory Development Process & Guidance | CPT, SFT v2 | `6ffbc76f673ff6750133e425eeee5c5d0723b01e22856fcdbabf1560f21f302e` |
| `us_epa_scope1_fugitive.pdf` | U.S. Environmental Protection Agency (Center for Corporate Climate Leadership) · EPA GHG Inventory Guidance (2023/2024) | CPT, SFT v1, SFT v2 | `fb3dd5c9677096094c2acef769c7fe2fb90def6feac403cf9c817f5810928d88` |
| `us_epa_scope1_mobile.pdf` | U.S. Environmental Protection Agency (Center for Corporate Climate Leadership) · EPA GHG Inventory Guidance (2023/2024) | CPT, SFT v1, SFT v2 | `f80e3400d2485d4e253211cfb69a923e16920d393da21f6991cbaed493804402` |
| `us_epa_scope1_stationary.pdf` | U.S. Environmental Protection Agency (Center for Corporate Climate Leadership) · EPA GHG Inventory Guidance (2023/2024) | CPT, SFT v1, SFT v2 | `9e9899f728932125543d85f97f71f11d4928580e7ca17ae9858f4c34d0a9c124` |
| `us_epa_scope2_electricity.pdf` | U.S. Environmental Protection Agency (Center for Corporate Climate Leadership) · EPA GHG Inventory Guidance (2023/2024) | CPT, SFT v1, SFT v2 | `14159d202f33dc9953bced7d8acdb53c8affd4b4260e2e0c8482f1b174f28cf3` |
| `us_epa_scope_1_2.html` | U.S. Environmental Protection Agency (Center for Corporate Climate Leadership) · Web guidance | CPT, SFT v1, SFT v2 | `1fc99dfa2ffd241070f69187f8db06dabd55bd98419fd0a90d0cefcd08fa4169` |
| `us_epa_water_efficiency.html` | U.S. Environmental Protection Agency (WaterSense) · Web guidance | CPT, SFT v1, SFT v2 | `495e6e2d74227515e528950600fdfb285767ac1b38e2614b6acce4b18e9a4728` |
| `wb_ccia_2021.pdf` | World Bank Group · Equitable Growth, Finance and Institutions Notes | CPT, SFT v1, SFT v2 | `11b1f9584a4e107156a9c6ec3fad369c57cf4642fb80a7f6f5d0476eef42cdb3` |

### Assignment starter archive

All nine files match the original ZIP byte for byte. The customer library uses seven of them. All starter materials are excluded from shared training. The sample factors are illustrative.

| File | Role | SHA-256 |
|---|---|---|
| `ESG_Data_Collection_SOP.pdf` | All staff | `8edef6b58bbf1d124e5e2cbc072947d99aadde71e7463334a6f5fafe9483ba7f` |
| `Emission_Factor_Selection_Policy.pdf` | All staff | `2946d8a0ae4d0a6f1ca2ea6ed7a9e5073895ad225c2ac20e36f5a15d63c0d242` |
| `Facility_Data_FY2025-26.xlsx` | All staff | `6049fec6d3734f67a0b6051d1ff8042b209655bf2c887ef2cac750a5986f002a` |
| `Facility_Onboarding_Guide.docx` | All staff | `071801adca49da73e046c87f703110c65c9f8c7bb78ef50184e25edee43e5976` |
| `Finance_Carbon_Budget_Memo.docx` | Finance only | `b900517b90d9406e7037e9ce5ac50db6bad868dc68091b5382607ae462c0e7d9` |
| `README.md` | Instructions only | `a2099de838b53925f46ab94b47c438d7ff6e79e36466ad27c83b418be97747d9` |
| `Vendor_Guidelines.pdf` | All staff | `efa55d546479689607522f3cd0b522f2443098c4cf8d3e5e8f8b98d5fb4bbc84` |
| `emission_factors.csv` | All staff | `6cd3d742f52d137bb74ba3d05df55547ce13b63272022f558bc3e83b8e3284ad` |
| `starter_test_questions.csv` | Ten reserved evaluation cases | `0a712633769773e7560d779ffc59c99ca1314a42518d80e72c34f6c6354357fd` |

### V3 and V4 training inputs

Both variants use pack `5ea3e98bcd679b27` with 321 training and 46 validation rows. Its manifest names the same 22 source files as the SFT v2 column above. The variants share the pack and differ in loss weighting. The file list describes corpus membership, including distractors. It does not grant redistribution rights.

### Synthetic and experimental inputs

The 50-case development set adds 40 cases to the starter ten. The temporary post-upload fixture is generated in [application.py](ml/evaluation/application.py). The later 18-case controlled generator comparison is separate from the earlier generator challenge and from all training packs. The [v2 recipe](docs/sft_v2_plan.md) derives 297 training rows and 46 validation rows from pinned earlier packs and authored prompts. The [tenant recovery test](TRAINING.md) and [load driver](load_testing/benchmark.py) use synthetic material only. Private cases, generated answers, checkpoints and source bytes are excluded from Git.
