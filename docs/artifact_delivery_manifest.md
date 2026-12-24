# Artifact Delivery Manifest (Non-Confidential Metadata)

**Date:** 24 December 2026
**Rule:** Contains metadata and SHA-256 digests only. No raw artifacts, private questions, credentials, customer data, or personal filesystem paths are included. Do **not** upload or distribute privately held materials without explicit authorization.

## 1. Pinned Base & Embedding Models

| Model | Identifier | Pinned Revision | License |
|---|---|---|---|
| Generator base | `Qwen/Qwen2.5-1.5B-Instruct` | `989aa7980e4cf806f80c7fef2b1adb7bc71aa306` | Apache 2.0 |
| Embedding encoder | `BAAI/bge-small-en-v1.5` | See `ml/inference/embeddings.py` | MIT |

## 2. Verified Training Datasets & Semantic Index

| Artifact (relative path outside Git) | Size (bytes) | SHA-256 (verified 24 Dec 2026) | Status |
|---|---:|---|---|
| `data/training/521d39b01a6bc145/esg_cpt.zip` | 305,766 | `294587371a7d1a308dfaf8859052df9b884a43bf7a749edb8e6cfa736cdfe8ae` | Verified |
| `data/training/521d39b01a6bc145/shared_bge_small_v15.f32` | 1,789,440 | `2ad7cbda82068f6e1bf8602eaf215f23d54592acbfc3925c2a9aec334d1e7fa7` | Verified (float32, zero pickle) |
| `data/training/d747c663e6f7dcf0/esg_sft.zip` | 4,333,071 | `e2ebef6e9392e3a7199f58cd8aa50d73e6ebf8f0100b9a66d57d4af594dac872` | Verified |
| `data/training/027bd65c0ddf1f8e/esg_sft.zip` | 4,095,754 | `87edeb1dadf5157f5fad18a7eb39dcccf76fe38a8fc8468d3dba5fb1f24ea738` | Verified internal v2 pack |

## 3. Verified Model Adapters & Checkpoints

| Artifact | Size (bytes) | SHA-256 (verified 24 Dec 2026) | Availability |
|---|---:|---|---|
| Smoke ZIP (`esg-smoke-20261222-182331.zip`) | 4,025,927 | `3926f32122e87b6515bc11332878da35307ca5cf62af5deae108ed4b2648eb45` | Local ignored `data/artifacts/smoke/` |
| Stage A CPT ZIP (`esg-cpt-20261222-192632.zip`) | 4,135,535 | `b5bfc266adfaae7f89220add63d4905ca4915b04d61a4beee91aef934117d293` | Local ignored `data/artifacts/cpt/` |
| Stage A CPT `adapter_model.safetensors` | 4,372,840 | `41a37417ee3d89e543c2ea923ae329f8d63da49de64dec00de85ead53d921a4c` | Local ignored `data/artifacts/cpt/` |
| Stage A CPT `resume.pt` | 13,217,907 | `073d37b9ddb1b504a45d9ee58ba87c821c22dfe328cb10d7d1c0cbd6083a5676` | Digest verified only (not deserialized on Mac) |
| Stage B SFT ZIP (`esg-sft-20261222-200057.zip`) | 4,139,322 | `352d25f618f3a52eba5154aab4fad030067e044d3c3da8529b0626c8fbb3a758` | Local ignored `data/artifacts/sft/` |
| Stage B SFT `adapter_model.safetensors` | 4,372,840 | `a5582a9702d732126ce4b7735a21214ded88dbf94ec0e7316763d146436a2410` | Local ignored `data/artifacts/sft/` |
| Stage B SFT `resume.pt` | — | `f079de0107f19790d8e579c5b805fc12af08eddb5ff76c209ed06c4314a2fa4e` (Colab log) | Not available locally |
| Synthetic tenant T4 `adapter_model.safetensors` (`068f71ec...`) | 4,372,840 | `4284d21c62aa4d6fc663ae92c041265ed62137c9862d3a4265bcd9942143d800` | Verified outside Git; tested via 3-way Apple MPS |
| Synthetic tenant T4 `adapter_config.json` (`068f71ec...`) | 978 | `a9b1c0f1a6a80b5197c1b836d11e1097b2f872a24869c023f8a2d9423ebb49ad` | Verified outside Git |
| Synthetic tenant T4 step-10 `resume.pt` | 13,210,047 | `94298a3384b3acf0f24716b09af26434f22f9c0c10ba5cd1ba569a1e31fdaeab` | Verified in [TRAINING.md](../TRAINING.md) |

### Additional private artifacts

| File | Bytes | SHA-256 | Scope |
|---|---:|---|---|
| `esg_sft.zip` | 4,099,543 | `2a74490013aee6b428b219cab43e0d43195f2ae709a695fd0a336d650fe59cf1` | Shared V3/V4 training pack |
| `esg-sft-v3-20261224-073212.zip` | 4,128,732 | `81c0a4791abaae04c4c2f86d8dc37cf5e83adfb433a01a710bfe5905f6ea3464` | Experimental V3 |
| `esg-sft-v4-20261224-080415.zip` | 4,134,038 | `6b88e462a85fba0acbb85fdf4e1eea90a49a44711fd416fcf6c6b1574f0aec37` | Experimental V4 archive |
| `esg-sft-v4-20261224-080415/adapter_model.safetensors` | 4,372,840 | `92c0584c86bbb9a1a014548c19829203af8ebf3dabc4510aa3f30e0c9ff09333` | Experimental V4 weights (read-only verified) |
| `esg-sft-v4-20261224-080415/adapter_config.json` | 979 | `9e55b184d172b9bc93880a92b12806b318d609901de8b157ed0d01af05eef0f4` | Experimental V4 LoRA config |
| `tenant-run-b-shared-sft.zip` | 16,201,604 | `e8a7f9e411c744fbc24880c3160fc7b765e60ff7732fc5147da391a69170d25d` | Synthetic `shared_sft` Run B |
| `resume.pt` | 13,210,239 | `a8e030adcbcc8e0cfdcc9d008274fd976f5e3222297ff0d9b08725fe88b1cdd6` | Run B checkpoint, digest only |
| `NB04-step10.zip` | 16,194,034 | `5ce597ef6a6edbef34c16c7679a1988a8eed29eb9aa862203fbaab0635cb0f8d` | Shared-parent recovery, partial |
| `NB04-final12.zip` | 16,193,365 | `f48334bbc345f6df0e5b16714b15ba595d6f11d6e9d1fbcd643a387dbed65a76` | Shared-parent recovery, final candidate |

The experimental SFT v2 ZIP `esg-sft-v2-20261224-051448.zip` is 4,104,036 bytes. Local SHA-256 is `26a5a0c75fc606435a1bc1d2d5143e8bbfebdf0a6d2ec0983bbf529150f48876`. Adapter SHA-256 is `75b604321727195ae12391f729e51d715a8f1a39869b63cc1c530f3fa345c821`. No v2 optimizer recovery file is available locally.

## 4. Evaluation Result Artifacts (Ignored / Outside Git)

- AI-reviewed API run `application-20261224T053437973004Z` and three-arm run `comparison-20261224-053245` have separate private AI review results. [Aggregate scores](evaluation.md#priority-5--ai-assisted-development-review) do not constitute independent grades.
- **Developer blinded grading completed:** `104` Priority 4 response cards (50 API pairs + 54 three-arm responses) verified in [evaluation.md#developer-human-review](evaluation.md#developer-human-review). **Independent human grading deferred (`Pending`).**
- Latest 50-case paired API regression under `data/evaluation/`: `application-20261224T125214669655Z` (`0` answer, status or ordered evidence differences vs `123539059679Z`; `39/40` answered, `48/50` status, `59/59` valid links, `0` generator calls).
- Historical 50-case runs retained under `data/evaluation/`: `closed-20261223T160342990230Z`, `application-20261223T160703651638Z`, `application-20261223T174119769087Z`, `application-20261223T204655845789Z`, `application-20261224T114048182208Z`, `application-20261224T115155089979Z`, `application-20261224T120756421970Z`, `application-20261224T121127401177Z`.
- Fresh `benchmark-v2` synthetic bundle (stored outside Git, `0700`/`0600`, `60` cases = `30` dev / `30` sealed holdout, `ai_authored_synthetic`, `human_reviewed: false`): `bundle_sha256: 8c376f6376d8810e01020ee543bd79b752a5cbf83e2eb21b5b5fb3600058b259`.

| `benchmark-v2` Run (outside Git) | Output SHA-256 | Notes |
|---|---|---|
| `gen-development-20261224-125313` | `e66237e3f67c8509ff9320a595205be2e9497b485d761c81ffeb89c87c208af3` | Ordered generation, raw support 2/16 Base, 3/16 V1, 13/16 V4 |
| `app-development-20261224-125235` | `a06c0294ec7dc35c2ca2898207021fcb50c14259c444f1e00a349441c6f27434` | Ordered application, 23/30 statuses, 25/25 links |
| `prompt-ablation-bv2_dev-v4-20261224-124153` | `46dea62ba5bccdb8b25a92b12bd7bcbcc97e239a78320fcb8a0262b0ca805324` | V4 order and phrasing comparison on development cases |
| `gen-development-20261224-111829` | `cad6b2b3d6257839deb388a349c468128ec56a6451e965e461ff82da7f2675e6` | Dev generator baseline (no `FORMAT_LINE`) |
| `gen-development-20261224-122636` | `f05ca9db17f8cc4cd223b98c7bc7cf698815ff816386fdfa95cac7a03e9b31be` | Dev generator with `FORMAT_LINE` (`V4: 13/16`, `8/8` multi) |
| `app-development-20261224-112117` | `8aa0d007df812fed8c208e6708b717ba57464829c01b5beed341699322651a92` | Dev app initial baseline (`7/30`) |
| `app-development-20261224-112928` | `2a06950ca87a921da1adf4f606247e5fc391ad04e1641a6429d870aa7ce423d3` | Dev app after multi-doc & verification audit (`13/30`) |
| `app-development-20261224-121044` | `337900b923ce482cadc92c52574fbe3e579a8d3ce6754895fe558d016abc9206` | Dev app after routing/heading/typed-extractor fixes (`23/30`) |
| `app-development-20261224-123600` | `0d8234b58e426f08f6e4dd93ff5a05eb8f6d0d06ab8c9cd047d25035d3184123` | Post-review application run, 23/30 statuses, 25/25 links, 13 generator calls and one served model reply |
| `app-development-20261224-122832` | `10ecb3cd0223f8a49638d4295972ce1e44155ac5386399d1601d7e761aa0150a` | Pre-review dev app with `FORMAT_LINE` & `_ENTITY_MODIFIER` (`23/30`, `p95 2.57s`) |
| `gen-holdout-20261224-113737` | `f4e6711db28859853ee08ba34b910c421cfd536e1db54728db2a148e0865452d` | **Historical one-shot holdout (NOT rerun)** |
| `app-holdout-20261224-113944` | `693235a8e7ba5517802b59dac40ddb37d86cfa06975dc4e9c4533ab37aa25e73` | **Historical one-shot holdout (NOT rerun)** |
| `prompt-ablation-v4-20261224-121443` | `6420c1c560287a7e73fe010cd736a00fd4db8d350e935538693befcb9ed82155` | Dev ablation (`V4`, `bv2_dev`, 5 variants) |
| `prompt-ablation-bv2_dev-v4-20261224-121853` | `2f0501e33492f93ec2a0969feb8068569d83524eb5b37b8d94060b2e4e735f94` | Dev ablation (`V4`, reversed + cite-only) |
| `prompt-ablation-bv2_dev-v1-20261224-122037` | `3db719d27a2c2d58b2c484f4ddc92ce22d3f16d14d2ec459fddb5cdcdd49cbd4` | Dev ablation (`V1`, `bv2_dev`) |
| `prompt-ablation-archived_dev-v4-20261224-122308` | `7266e407875d79f5a51041a68236c185506d2fc03f6fd3d9962fd6c9df5c74b4` | Dev ablation (`V4`, `archived_dev`) |
| `prompt-ablation-archived_dev-v1-20261224-122430` | `b4fcd2fc2e3d3b348f7eed15d243dbdd5609df7e333bb9609a345dc76253c18f` | Dev ablation (`V1`, `archived_dev`) |

- The post-review API regression and 12-case frozen shared-generator panel are documented in [evaluation.md](evaluation.md). The 36-side two-arm form above is historical. The newer review covers 50 API pairs and 54 three-arm responses.

## 5. Reproduction & Licensing Constraints

- Verify third-party publisher redistribution terms before sharing any source PDFs/XLSXs from [KNOWLEDGE_BASE.md](../KNOWLEDGE_BASE.md).
- Reproduce local setup with `make backend` and `npm --prefix frontend run dev`. Verify digests with `shasum -a 256 <file>`.
- Deliver permitted private archives only through an approved private channel designated by the hiring team.

## Integration review additions

Retain the private 50-case results ending in `065327246181Z` and `065632565681Z`, and the 12-case panel with run `challenge-20261224-065857`. See [measurement scope](evaluation.md#post-integration-regression). Include only permitted questions and results in the private delivery. Never include the blinded mapping in a grader's packet.
