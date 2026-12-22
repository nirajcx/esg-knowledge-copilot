# ESG Knowledge Copilot

- The developer owns Git staging, commits and pushes. Leave changes unstaged.
- Keep code and documentation in English. Explain design choices and ML concepts to the developer in Hinglish.
- Run all model training, including smoke tests and single optimizer steps, only in interactive free Kaggle or Google Colab GPU notebooks. Stop if no compatible GPU is available. Never fall back to the Mac, CPU, paid tiers or another cloud service.
- Use local Python 3.12 and uv for ingestion, data checks, application development and unit tests. Keep GPU dependencies in the hosted environment.
- Keep raw files, derived private data, checkpoints, model weights, secrets and notebook outputs out of Git. Do not upload customer documents, evaluation cases or confidential examples to external services without explicit authorization.
- Keep shared domain data separate from tenant data. Verify source permissions and provenance before training. Reserve test questions before generating examples.
- Run `uv run --locked pytest -q`, `uv run --locked ruff check .` and `uv run --locked ruff format --check .` after changes. Check notebook structure and syntax locally without running training cells.
- Distinguish synthetic smoke tests from domain evaluation. Report only measured training results backed by artifacts.
