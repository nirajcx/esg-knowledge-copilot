# Private local inference on Apple Silicon

The terminal client runs the pinned Qwen2.5-1.5B-Instruct revision with the single exported Stage B adapter. The Stage B weights already include continued pretraining. Loading the CPT adapter again would apply the wrong update. No optimizer, recovery checkpoint, model merging, training or external inference service is involved.

## Start

Use Python 3.12 on an Apple Silicon Mac with Metal available. The project owner needs three private artifacts, all ignored by Git.

- `data/artifacts/sft/esg-sft-20261222-200057/` must contain the verified adapter configuration and safetensors file.
- `data/training/521d39b01a6bc145/esg_cpt.zip` supplies the search corpus.
- `data/training/d747c663e6f7dcf0/esg_sft.zip` is used only for the fixed diagnostic.

From the repository root, install the optional group and fetch the public model once. The fetch command checks the adapter first, downloads approximately 3.1 GB into the ignored cache and verifies each file before use. It sends no questions, customer records or adapters.

```sh
uv sync --locked --group inference
uv run --locked --group inference python -m ml.inference.assets
```

The following commands use the local cache. Run the interactive client to keep the model in memory across questions. Each question is independent. Type `/quit` to exit.

```sh
uv run --offline --locked --group inference python -m ml.inference.local
```

For a single question or a replay of the first Stage B validation prompt, run either command.

```sh
uv run --offline --locked --group inference python -m ml.inference.local --ask "What are Scope 2 emissions?"
uv run --offline --locked --group inference python -m ml.inference.local --demo
```

Use general ESG questions only. Command arguments may be stored in shell history. Keep model files, the internal corpus and generated outputs private. The fixed diagnostic has known evidence and is unsuitable for estimating real-world accuracy.

## How to read a result

1. The CLI searches 1,165 internal Stage A training passages with BM25 and a phrase bonus. It excludes the validation partition and customer folders. It passes up to two matching records into the same system and user prompt format used during supervised training.
2. The first question with usable evidence loads the model. The local base uses FP16 on Apple's Metal backend. Colab used 4-bit NF4, so generated text can differ. Generation is greedy, limited to 128 new tokens, with an input budget of 1,024 tokens.
3. A `candidate` includes citations and passes basic label and literal-number checks. Compare the displayed excerpt with the claim. These checks cannot prove semantic support, select the right unit or confirm arithmetic. A page locator identifies the original passage's starting page.
4. A missing record or unverified reporting year produces `not_found`. The prose index has no structured reporting-year field, so explicit year requests abstain until verified factor records are available. Multiple years request clarification. Invalid citations and new numbers produce `unsupported`.

This is a single-user diagnostic. It does not index customer data, implement access control, resolve prior turns, serve HTTP requests or run emissions calculations.

## Observed local run

On the 16 GB Apple M2, PyTorch 2.16.0 loaded all 1,089,536 SFT adapter parameters onto MPS in inference mode. A restricted sandbox failed during native PyTorch startup. The normal macOS terminal run succeeded. The fixed refrigerant prompt reproduced the Colab reference answer and its S1 label with a 23.1 second first load and 27.06 seconds total. This is a replay, not an independent accuracy measurement.

The interactive process loaded in 7.3 seconds on a subsequent run. Single observations below include generation and basic response checks. The first answer also includes loading. These timings are not throughput benchmarks.

| Question | Observed behavior | Seconds |
|---|---|---:|
| What are Scope 2 emissions? | Cited the EPA electricity guidance, page 4 | 9.80 |
| What is a circular economy? | Cited both EPA and ESRS evidence | 4.48 |
| What are Scope 1 emissions? | Cited BRSR guidance, page 24, but softened required inclusion of releases into optional language | 4.14 |
| Which UK electricity factor applies for 2023? | Returned not_found before generation | <0.01 |

The Scope 1 example shows why reviewers must compare the answer against the displayed passage. Correct citation labels do not establish faithful wording.
