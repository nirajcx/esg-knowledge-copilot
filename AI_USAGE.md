# AI assistance and review

OpenAI Codex assisted with the ESG Copilot implementation, including backend services, the web interface, training notebooks, evaluation scripts, automated tests and documentation. The developer directed milestones and owns source control and submission decisions.

## Evidence and limits

- [Training records](TRAINING.md) distinguish measured hosted runs (including the synthetic Colab T4 tenant checkpoint-resume trial) from proposed production work.
- [Evaluation](docs/evaluation.md) separates model-only answers from retrieval, application controls and arithmetic. The qualitative judgments were AI-assisted and need independent human review. Passing application tests does not establish factual accuracy.
- [Training Studio](docs/training_studio.md) generates draft examples using templates and source excerpts. An administrator must verify permission, provenance, relevance and answer support before approval.
- Private source files, evaluation cases, local credentials and weights belong outside Git. The documented default login is for a loopback demo only.

## Human review before submission

No independent sign-off is claimed. Review the changes and generated examples, reproduce the documented setup and tests, inspect incorrect answers and access boundaries, verify source licenses and artifact digests, and check the final submission for secrets and private files.

## Release workflow review

Gemini in Antigravity assisted with registry, grading, deletion, dataset splitting, notebook handoff, feedback review, analytics and documentation. Codex reviewed those changes and corrected export boundaries, frozen test coverage, parent verification, quota checks, feedback privacy and telemetry. Codex audited the integration, tightened rollback and history handling, updated browser routing and extended synthetic tests. Human review remains open for the changes, evidence quality, source permissions and final claims. Synthetic fixture values are excluded from model results.

## Final integration

Antigravity assisted with tenant inference, citation checks, evaluation scheduling, dashboard changes and submission materials. Codex reviewed the integration and corrected queued grading, the browser baseline fixture, mobile overflow and test pacing. Independent grading and developer sign-off remain outstanding.

## Priority 5 grading disclosure

Codex assessed the 104 development response cards against supplied evidence at the developer's request. These are AI judgments, with prior knowledge of the project and earlier failure analysis. The human forms remain ungraded. The [AI-assisted review](docs/evaluation.md#priority-5--ai-assisted-development-review) is separate from independent human evaluation and cannot authorize release.
