# Reading the assignment

Use the [compliance matrix](assignment_compliance_matrix.md) for the current implementation, code references and open requirements. The [verification audit](final_submission_audit.md) records the original input hashes and the checks actually run.

## How the brief was interpreted

- **Question count.** Section 2.5 and Appendix D list 25 questions. Section 3.10 and the starter instructions require at least 40. The paired evaluation reserves 50 and reports both arms. The 40 answerable cases form a separate denominator.
- **Training data.** Section 3.3 specifies 2,000 to 10,000 question–answer pairs. The original supervised stage meets that range. The smaller V2–V4 experiments test specific hypotheses and are not replacements for the original training submission.
- **Self-service.** The UI covers preparation, handoff, registration and review. An operator still runs the hosted GPU notebook. Cancellation in Studio cannot stop a separate runtime.
- **Scale.** The capacity figures are design targets. Local load measurements cover a narrower workload.
- **Delivery.** The assignment asks for model files or a link, permitted training data, and questions with results. A hash manifest helps verify delivery but cannot replace access. A recording is optional. Independent grading is an internal release safeguard.

The weights in section 3.12 describe the reviewer’s rubric. They do not establish a completion percentage.
