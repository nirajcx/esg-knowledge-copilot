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
| `esg-sft-v4-20261224-080415.zip` | 4,134,038 | `6b88e462a85fba0acbb85fdf4e1eea90a49a44711fd416fcf6c6b1574f0aec37` | Experimental V4 |
| `tenant-run-b-shared-sft.zip` | 16,201,604 | `e8a7f9e411c744fbc24880c3160fc7b765e60ff7732fc5147da391a69170d25d` | Synthetic shared_sft Run B |
| `resume.pt` | 13,210,239 | `a8e030adcbcc8e0cfdcc9d008274fd976f5e3222297ff0d9b08725fe88b1cdd6` | Run B checkpoint, digest only |

The experimental SFT v2 ZIP `esg-sft-v2-20261224-051448.zip` is 4,104,036 bytes. Local SHA-256 is `26a5a0c75fc606435a1bc1d2d5143e8bbfebdf0a6d2ec0983bbf529150f48876`. Adapter SHA-256 is `75b604321727195ae12391f729e51d715a8f1a39869b63cc1c530f3fa345c821`. No v2 optimizer recovery file is available locally.

## 4. Evaluation Result Artifacts (Ignored / Outside Git)

- AI-reviewed API run `application-20261224T053437973004Z` and three-arm run `comparison-20261224-053245` have separate private AI review results. [Aggregate scores](evaluation.md#priority-5--ai-assisted-development-review) do not constitute independent grades.
- 50-case paired development runs under `data/evaluation/` (`closed-20261223T160342990230Z`, `application-20261223T160703651638Z`, `application-20261223T174119769087Z`, `application-20261223T204655845789Z`). Human grades: **pending (`0/100`)**.
- 18-case shared-generator regression runs stored privately outside Git (`challenge-20261223`, `challenge-20261223-bge`). Human grades: **pending (`0/36`)**.

- The post-review API regression and 12-case frozen shared-generator panel are documented in [evaluation.md](evaluation.md). The 36-side two-arm form above is historical. The newer review covers 50 API pairs and 54 three-arm responses.

## 5. Reproduction & Licensing Constraints

- Verify third-party publisher redistribution terms before sharing any source PDFs/XLSXs from [KNOWLEDGE_BASE.md](../KNOWLEDGE_BASE.md).
- Reproduce local setup with `make backend` and `npm --prefix frontend run dev`. Verify digests with `shasum -a 256 <file>`.
- Deliver permitted private archives only through an approved private channel designated by the hiring team.

## Integration review additions

Retain the private 50-case results ending in `065327246181Z` and `065632565681Z`, and the 12-case panel with run `challenge-20261224-065857`. See [measurement scope](evaluation.md#post-integration-regression). Include only permitted questions and results in the private delivery. Never include the blinded mapping in a grader's packet.
