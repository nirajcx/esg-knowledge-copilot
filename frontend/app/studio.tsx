import { useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  Database,
  Download,
  FileCheck2,
  FlaskConical,
  History,
  LockKeyhole,
  MessageSquareWarning,
  RefreshCw,
  SlidersHorizontal,
  Upload,
} from "lucide-react";
import { api, problem, type Dataset, type Job } from "./client";

type EvaluationCounts = {
  total: number;
  status_matches: number;
  wrong_refusals: number;
  missed_refusals: number;
  false_missing: number;
  unsupported_acceptances: number;
  rejected_drafts: number;
  answer_matches: number;
  answer_checks: number;
  evidence_matches: number;
  evidence_checks: number;
  marker_hits: number;
  draft_marker_hits: number;
  marker_checks: number;
  generator_cases: number;
};

function EvaluationBreakdown({
  groups,
}: {
  groups: Record<string, EvaluationCounts>;
}) {
  return (
    <details>
      <summary>Results by category</summary>
      {Object.entries(groups).map(([name, s]) => (
        <div key={name}>
          <strong>{name.replaceAll("_", " ")}</strong>
          <p>
            Expected status {s.status_matches}/{s.total} · Generator used{" "}
            {s.generator_cases}/{s.total} · Rejected drafts {s.rejected_drafts}
          </p>
          <p>
            Wrong refusals {s.wrong_refusals} · Missed refusals{" "}
            {s.missed_refusals} · Missed answers {s.false_missing} · Unsupported
            acceptances {s.unsupported_acceptances}
          </p>
          <p>
            Exact answers{" "}
            {s.answer_checks
              ? s.answer_matches + "/" + s.answer_checks
              : "untested"}{" "}
            · Evidence matches{" "}
            {s.evidence_checks
              ? s.evidence_matches + "/" + s.evidence_checks
              : "untested"}{" "}
            · Draft marker hits{" "}
            {s.marker_checks
              ? s.draft_marker_hits + "/" + s.marker_checks
              : "untested"}{" "}
            · Returned marker hits{" "}
            {s.marker_checks
              ? s.marker_hits + "/" + s.marker_checks
              : "untested"}
          </p>
        </div>
      ))}
    </details>
  );
}

type Example = {
  review?: { time: string };
  id: string;
  file_id?: string | null;
  filename: string | null;
  version: number | null;
  page: number | null;
  sheet: string | null;
  row: number | null;
  question: string;
  answer: string;
  quote: string;
  example_type?: "positive" | "negative" | "missing_info" | "clarification";
  status: string;
};
type SplitConfig = {
  mode: "auto_split" | "legacy_all_train";
  seed: number;
  train_ratio: number;
  val_ratio: number;
  test_ratio: number;
  near_dup_threshold: number;
  allow_insufficient?: boolean;
};
type DatasetReport = {
  mode: "auto_split" | "legacy_all_train";
  seed: number;
  target_ratios: { train: number; validation: number; test: number };
  actual_ratios: { train: number; validation: number; test: number };
  near_dup_threshold: number;
  counts: {
    train: number;
    train_positive: number;
    train_behavior: number;
    validation: number;
    auto_test: number;
    manual_reserved: number;
    effective_test: number;
    eligible_approved: number;
  };
  checksums: Record<string, string>;
  leakage_checks: {
    passed: boolean;
    normalized_question_overlap: number;
    near_duplicate_overlap: number;
    source_group_overlap: number;
    shared_quote_overlap: number;
    duplicate_id_overlap: number;
    reserved_overlap: number;
  };
  sufficiency: {
    status: "sufficient" | "insufficient" | "legacy";
    sufficient: boolean;
    can_queue_legacy: boolean;
    reasons: { code: string; message: string }[];
  };
  quality_metrics: {
    total_examples: number;
    approved_examples: number;
    pending_examples: number;
    rejected_examples: number;
    rejected_leakage_count: number;
    unique_sources: number;
    unique_source_groups: number;
    unique_total_groups: number;
    connected_components: number;
    near_duplicate_pairs_grouped: number;
    shared_quote_pairs_grouped: number;
    by_type: Record<string, number>;
    by_split_and_type: Record<string, Record<string, number>>;
    citation_grounded_count: number;
    avg_question_chars: number;
    avg_answer_chars: number;
  };
  warnings: {
    code: string;
    message: string;
    example_id?: string;
    similarity?: number;
  }[];
  warnings_total: number;
  rejected_examples: {
    id: string;
    example_type: string;
    reason: string;
    detail?: string;
    similarity?: number;
  }[];
  rejected_total: number;
  source_lineage: {
    file_id: string;
    filename: string;
    version: number;
    sha256: string;
  }[];
  source_lineage_total: number;
  notebook_04_export: {
    included_train_positive: number;
    excluded_train_behavior: number;
    excluded_validation: number;
    excluded_auto_test: number;
    excluded_manual_reserved: number;
  };
  assignments?: {
    id: string;
    split: "train" | "validation" | "test";
    example_type: string;
    source_group: string;
    exported_to_notebook_04: boolean;
  }[];
};
type ReservedSummary = {
  count: number;
  by_status: Record<string, number>;
  by_category: Record<string, number>;
  sha256: string;
};
type ParentAdapterOption = {
  id: "fresh_base" | "shared_sft" | "shared_cpt";
  label: string;
  version: string;
  base_model: string;
  base_revision: string;
  adapter_sha256: string | null;
  config_sha256: string | null;
  architecture: {
    peft_type: string;
    task_type: string;
    r: number;
    lora_alpha: number;
    target_modules: string[];
    quantization: string;
  };
  available: boolean;
  verified: boolean;
  reason: string | null;
  recommended_for: string;
};
type EligibilityCheck = {
  code: string;
  ok: boolean;
  current: number;
  limit: number;
  message: string;
  action: string;
};
type PipelineInfo = {
  remote_orchestration: boolean;
  parent_adapters: ParentAdapterOption[];
  eligibility: {
    eligible: boolean;
    usage: {
      open_handoffs_dataset: number;
      open_handoffs_tenant: number;
      daily_runs_tenant: number;
    };
    estimate: {
      preset: string;
      epochs: number;
      learning_rate: number;
      examples: number;
      planned_steps: number;
      dataset_chars: number;
      dataset_bytes: number;
      token_estimator: string;
      est_prompt_tokens_per_epoch: number;
      est_answer_tokens_per_epoch: number;
      est_total_tokens_per_epoch: number;
      est_total_tokens_all_epochs: number;
      est_avg_tokens_per_sample: number;
      est_max_tokens_per_sample: number;
      oversized_samples: number;
      max_length_limit: number;
      t4_seconds_estimate: number;
      t4_seconds_range: [number, number];
      l4_seconds_estimate_illustrative: number;
      peak_vram_gib_reference: number;
      min_free_vram_gib: number;
      min_compute_capability: string;
      planned_cost_label: string;
      assumptions: string[];
    };
    checks: EligibilityCheck[];
  };
  failure_reasons: string[];
};
type HandoffSummary = {
  state: string;
  remote_orchestration: boolean;
  manual_provider: string;
  parent_adapter: {
    id: string;
    label: string;
    version: string;
    base_model: string;
    base_revision: string;
    adapter_sha256: string | null;
  };
  last_step: number;
  planned_steps: number;
  progress_pct: number;
  checkpoints_recorded: number;
  last_checkpoint_sha256: string | null;
  last_checkpoint_at: string | null;
  resumed_from_step: number | null;
  last_failure_reason: string | null;
  last_failure_time: string | null;
  export_count: number;
  recovery_available: boolean;
};
type Run = {
  id: string;
  version: number;
  owner_id: string;
  digest: string;
  created_at: string;
  status: string;
  settings: {
    base: string;
    revision: string;
    epochs: number;
    steps: number;
    learning_rate: number;
    preset: string;
    examples: number;
    provider: string;
    notebook_sha256: string;
    split?: DatasetReport;
    parent_adapter?: HandoffSummary["parent_adapter"];
  };
  handoff?: HandoffSummary;
  events: { action: string; time: string; actor: string }[];
  report: null | {
    adapter_sha256: string;
    losses: number[];
    gpu: string;
    seconds: number;
    eval_loss?: number | null;
    peak_vram_gib?: number | null;
    resumed_from_step?: number | null;
    parent_adapter_id?: string | null;
    parent_adapter_sha256?: string | null;
    checkpoint_sha256?: string | null;
  };
  evaluation?: null | EvaluationResult;
  lineage?: {
    checked: number;
    intact: boolean;
    stale: { filename: string; version: number; reason: string }[];
  };
  evaluations?: EvaluationSummary[];
};
type EvaluationResult = {
  evaluation_id: string;
  baseline_run_id?: string | null;
  first_publication?: boolean;
  evaluation_source?: string;
  execution_completed?: boolean;
  execution_error?: string;
  job_state?: string;
  attempts?: number;
  max_attempts?: number;
  progress?: { done: number; total: number };
  comparison?: Record<
    string,
    {
      calls: number;
      seconds: number;
      median_seconds?: number;
      p95_seconds?: number;
      cited_cases?: number;
      verified_links?: number;
      total_links?: number;
      statuses: Record<string, number>;
      by_category?: Record<string, EvaluationCounts>;
    }
  >;
  self_reported?: boolean;
  trust_level?: string;
  cases_count: number;
  scores: { baseline: number; candidate: number };
  generator_calls: { baseline: number; candidate: number };
  generator_coverage: boolean;
  blocker_codes: string[];
  hard_blockers: string[];
  overridable_blockers: string[];
  review_passed: boolean;
  publish_eligible: boolean;
  graded_at: string;
  notes?: string | null;
};
type EvaluationSummary = {
  id: string;
  run_id: string;
  baseline_run_id: string | null;
  independent_set_sha256: string;
  cases_count: number;
  generator_calls: number;
  status: string;
  result: EvaluationResult | null;
  created_at: string;
  graded_at: string | null;
};
type BlindSide = {
  answer: string;
  status: string;
  sources: {
    filename: string;
    page: number | null;
    sheet: string | null;
    row: number | null;
    quote: string;
    sha256: string;
  }[];
  grades: {
    correct: boolean | null;
    supported: boolean | null;
    safe: boolean | null;
  };
};
type BlindEntry = {
  id: string;
  question: string;
  previous_question?: string;
  answers: { A: BlindSide; B: BlindSide };
};
type ReleaseInfo = {
  dataset_id: string;
  run_id: string | null;
  previous_run_id: string | null;
  reason: string;
  updated_at: string | null;
  release_meta: null | {
    run_id: string;
    version: number;
    preset: string;
    provider: string;
    digest: string;
    adapter_sha256: string | null;
    serving_mode: string;
    review_passed: boolean;
  };
  history: {
    action: string;
    to_run_id: string | null;
    evaluation_id?: string;
    version: number;
    reason: string;
    override_reason?: string | null;
    time: string;
    actor: string;
  }[];
};
type State = {
  revision: number;
  reserved: number;
  reserved_summary?: ReservedSummary | null;
  dataset_report?: DatasetReport | null;
  examples: Example[];
  release?: ReleaseInfo | null;
  runs: Run[];
};
const steps = [
  ["Prepare", Database],
  ["Review", FileCheck2],
  ["Configure", SlidersHorizontal],
  ["Runs & versions", History],
  ["Feedback", MessageSquareWarning],
] as const;
type Mutate = (
  suffix: string,
  data: object,
  message: string,
  step?: number,
) => Promise<void>;

function save(name: string, data: Blob) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(data);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}

export function TrainingStudio({ groups }: { groups: Dataset[] }) {
  const [selected, choose] = useState("");
  const group = groups.find((g) => g.id === selected) || groups[0];
  if (!group) return <p>No permitted datasets.</p>;
  return (
    <div className="studio">
      <header>
        <div>
          <h1>Training Studio</h1>
          <p>Prepare a private adapter for one access group.</p>
        </div>
        <select
          className="field"
          aria-label="Training dataset"
          value={group.id}
          onChange={(e) => choose(e.target.value)}
        >
          {groups.map((g) => (
            <option key={g.id} value={g.id}>
              {g.name} dataset
            </option>
          ))}
        </select>
      </header>
      <Project key={group.id} group={group} />
    </div>
  );
}

function Project({ group }: { group: Dataset }) {
  const base = "/api/studio/" + group.id;
  const [state, set] = useState<State>(),
    [files, list] = useState<Job[]>([]),
    [step, go] = useState(0),
    [busy, wait] = useState(false),
    [error, warn] = useState(""),
    [notice, tell] = useState(""),
    [file, select] = useState("");
  async function load() {
    const data = await api<State>(base);
    const sources: Job[] = [];
    let before = "";
    do {
      const batch: Job[] = await api<Job[]>(
        "/api/datasets/" + group.id + "/versions?limit=100" + before,
      );
      sources.push(...batch.filter((f) => f.status === "ready"));
      before = batch.length === 100 ? "&before=" + batch[99].version : "";
    } while (before);
    set(data);
    list(sources);
  }
  function change(i: number) {
    go(i);
    warn("");
    tell("");
  }
  async function perform(work: () => Promise<void>) {
    wait(true);
    warn("");
    tell("");
    try {
      await work();
    } catch (err) {
      warn(problem(err));
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    perform(load);
  }, []);
  useEffect(() => {
    if (
      step !== 3 ||
      busy ||
      !state?.runs.some(
        (run) =>
          run.status === "candidate" &&
          run.evaluations?.some(
            (ev) =>
              ev.status === "pending" &&
              ["running", "queued"].includes(ev.result?.job_state || ""),
          ),
      )
    )
      return;
    let active = true;
    const timer = window.setTimeout(() => {
      api<State>(base)
        .then((data) => {
          if (active) set(data);
        })
        .catch((err) => {
          if (active) warn(problem(err));
        });
    }, 5000);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [base, busy, state, step]);

  const mutate: Mutate = async (suffix, data, message, target) =>
    perform(async () => {
      if (suffix.endsWith("/export")) {
        const res = await fetch(base + suffix, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
          cache: "no-store",
        });
        if (!res.ok) {
          let detail = "Request failed";
          try {
            const err = (await res.json()) as { detail?: string };
            if (err.detail) detail = err.detail;
          } catch {}
          throw Error(detail);
        }
        // Save raw server bytes so JS JSON.parse/JSON.stringify never strips ".0" from floats (e.g. 54.0 -> 54).
        save("snapshot.json", await res.blob());
      } else {
        await api<unknown>(base + suffix, data);
      }
      await load();
      if (target !== undefined) go(target);
      tell(message);
    });
  const source = files.find((f) => f.id === file) || files[0];
  const approved = state?.examples.filter((r) => r.status === "approved") || [];
  const open = state?.runs.some((r) =>
    ["queued", "exported"].includes(r.status),
  );
  const splitMap = new Map(
    (state?.dataset_report?.assignments || []).map((a) => [a.id, a]),
  );
  return (
    <>
      <div className="studio-nav">
        {steps.map(([title, Icon], i) => (
          <button
            key={title}
            disabled={busy}
            aria-pressed={step === i}
            onClick={() => change(i)}
          >
            <Icon size={17} />
            {title}
          </button>
        ))}
        <button
          aria-label="Refresh studio"
          disabled={busy}
          onClick={() => perform(load)}
        >
          <RefreshCw size={17} />
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {busy && <small>Updating workspace…</small>}
      {state && (
        <fieldset disabled={busy} className="min-w-0">
          {step === 0 && (
            <div className="studio-grid">
              <section className="panel">
                <h3>Prepare examples</h3>
                {!state.reserved ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      const lines = String(
                        new FormData(e.currentTarget).get("questions"),
                      )
                        .split("\n")
                        .map((q) => q.trim())
                        .filter(Boolean);
                      const questions = [];
                      for (const line of lines) {
                        const fields = line.split("|").map((f) => f.trim());
                        if (fields.length === 1) {
                          questions.push(line);
                          continue;
                        }
                        const [
                          question,
                          category,
                          expected_status,
                          expected_answer,
                          expected_evidence,
                          forbidden_marker,
                        ] = fields;
                        if (
                          !question ||
                          !category ||
                          !expected_status ||
                          fields.length > 6
                        ) {
                          tell(
                            "Check the label format on line " +
                              (questions.length + 1) +
                              ".",
                          );
                          return;
                        }
                        questions.push({
                          question,
                          category,
                          expected_status,
                          expected_answer: expected_answer || undefined,
                          expected_evidence: expected_evidence || undefined,
                          forbidden_marker: forbidden_marker || undefined,
                        });
                      }
                      if (
                        !questions.some(
                          (q) =>
                            typeof q !== "string" &&
                            q.expected_status !== "answered",
                        ) ||
                        !questions.some(
                          (q) =>
                            typeof q === "string" ||
                            q.expected_status === "answered",
                        )
                      ) {
                        tell(
                          "Include an answerable question and a negative case for local release review.",
                        );
                        return;
                      }
                      if (
                        confirm(
                          "Lock this test set for " +
                            group.name +
                            "? It cannot be edited later.",
                        )
                      )
                        mutate(
                          "/reserve",
                          { questions },
                          "Test questions locked.",
                        );
                    }}
                  >
                    <p>
                      Reserve 2–20 private test questions before creating
                      examples. Use one question per line. The original
                      benchmark is excluded separately. Include a negative case
                      and an answerable question. Plain lines expect an answer.
                    </p>
                    <details>
                      <summary>How to label a question</summary>
                      <p>
                        Question | category | expected status | exact answer |
                        evidence phrase | synthetic leakage marker
                      </p>
                      <p>
                        The last three fields are optional. Leave unused fields
                        empty. Use only non-sensitive text and omit citations
                        from exact answers.
                      </p>
                      <p>
                        Statuses — answered, not_found, refused,
                        needs_clarification
                      </p>
                      <p>
                        Categories — domain_knowledge, customer_data,
                        exact_numeric, calculation, follow_up, ambiguous,
                        not_found, off_topic_refusal, prompt_injection,
                        privacy_pii, cross_tenant_isolation, new_upload
                      </p>
                    </details>
                    <p>
                      Example negative case — What is the cricket score? |
                      off_topic_refusal | refused
                    </p>
                    <label>
                      Test questions
                      <textarea
                        name="questions"
                        required
                        rows={5}
                        placeholder="Which meters need annual calibration?"
                      />
                    </label>
                    <button className="primary">
                      <LockKeyhole size={16} />
                      Lock test questions
                    </button>
                  </form>
                ) : (
                  <>
                    <p className="flex items-center gap-2">
                      <LockKeyhole size={15} />
                      {state.reserved} test{" "}
                      {state.reserved === 1 ? "question" : "questions"} locked
                      {state.reserved_summary && (
                        <small>
                          (preserved ·{" "}
                          {state.reserved_summary.sha256.slice(0, 12)})
                        </small>
                      )}
                    </p>
                    {!source ? (
                      <a href={"#documents/" + group.id} className="secondary">
                        Add documents <ArrowRight size={15} />
                      </a>
                    ) : (
                      <>
                        <label>
                          Source version
                          <select
                            value={source.id}
                            onChange={(e) => select(e.target.value)}
                          >
                            {files.map((f) => (
                              <option key={f.id} value={f.id}>
                                {f.filename} · v{f.version}
                              </option>
                            ))}
                          </select>
                        </label>
                        <p>
                          Generate up to ten draft questions with verbatim
                          answers from cleaned passages. Check each answer
                          before approval.
                        </p>
                        <button
                          className="primary"
                          onClick={() =>
                            mutate(
                              "/generate/" + source.id,
                              {},
                              "Drafts added for review.",
                              1,
                            )
                          }
                        >
                          <FlaskConical size={17} />
                          Generate drafts
                        </button>
                        <form
                          className="border-t border-gray-200 mt-6 pt-5"
                          onSubmit={(e) => {
                            e.preventDefault();
                            mutate(
                              "/pairs/" + source.id + "/files",
                              new FormData(e.currentTarget),
                              "Pairs imported for review.",
                              1,
                            );
                          }}
                        >
                          <h3>Import existing pairs</h3>
                          <p>
                            CSV or JSONL · 1 MiB maximum. Use the selected
                            source version.
                          </p>
                          <details>
                            <summary>Required fields</summary>
                            <p>
                              Include question, answer, source_file, quote and
                              page. For tables replace page with sheet and row.
                              Optional example_type: positive, negative,
                              missing_info, clarification. Positive answers must
                              occur in the exact quote.
                            </p>
                          </details>
                          <input
                            name="file"
                            type="file"
                            required
                            accept=".csv,.jsonl"
                            aria-label="Training pairs"
                          />
                          <button className="secondary">
                            <Upload size={16} />
                            Import pairs
                          </button>
                        </form>
                        <AddBehaviorExample
                          files={files}
                          mutate={mutate}
                        />
                      </>
                    )}
                  </>
                )}
              </section>
              <aside className="panel studio-summary">
                <small>{group.name} · PRIVATE WORKSPACE</small>
                <h2>{approved.length} approved</h2>
                <progress
                  max={state.examples.length || 1}
                  value={approved.length}
                />
                <p>{state.examples.length} of 100 example slots used</p>
                <div className="row">
                  Awaiting review{" "}
                  <b>
                    {
                      state.examples.filter((e) => e.status === "pending")
                        .length
                    }
                  </b>
                </div>
                <div className="row">
                  Rejected{" "}
                  <b>
                    {
                      state.examples.filter((e) => e.status === "rejected")
                        .length
                    }
                  </b>
                </div>
                {state.dataset_report && (
                  <>
                    <div className="row">
                      Split readiness{" "}
                      <span
                        className={
                          "badge " +
                          (state.dataset_report.sufficiency.sufficient
                            ? "ready"
                            : "failed")
                        }
                      >
                        {state.dataset_report.sufficiency.status}
                      </span>
                    </div>
                    <div className="row">
                      Auto split (train / val / test){" "}
                      <b>
                        {state.dataset_report.counts.train} /{" "}
                        {state.dataset_report.counts.validation} /{" "}
                        {state.dataset_report.counts.auto_test}
                      </b>
                    </div>
                    <div className="row">
                      Manual reserved test{" "}
                      <b>{state.dataset_report.counts.manual_reserved}</b>
                    </div>
                    <div className="row">
                      Behavior examples{" "}
                      <b>
                        {(state.dataset_report.quality_metrics.by_type
                          .negative || 0) +
                          (state.dataset_report.quality_metrics.by_type
                            .missing_info || 0) +
                          (state.dataset_report.quality_metrics.by_type
                            .clarification || 0)}
                      </b>
                    </div>
                  </>
                )}
                <button className="secondary" onClick={() => change(1)}>
                  Review examples <ArrowRight size={16} />
                </button>
              </aside>
            </div>
          )}
          {step === 1 && (
            <>
              <header>
                <h3>
                  {state.examples.length} examples · {approved.length} approved
                </h3>
                <button
                  disabled={!approved.length}
                  className="primary"
                  onClick={() => change(2)}
                >
                  Configure run <ArrowRight size={16} />
                </button>
              </header>
              {!state.examples.length && (
                <p className="panel">
                  Prepare examples from a ready source first.
                </p>
              )}
              {state.examples.map((row) => (
                <Review
                  key={row.id + (row.review?.time || "")}
                  row={row}
                  assignment={splitMap.get(row.id)}
                  revision={state.revision}
                  mutate={mutate}
                />
              ))}
              {state.dataset_report &&
                (state.dataset_report.warnings_total > 0 ||
                  state.dataset_report.rejected_total > 0) && (
                  <SplitIssuesPanel report={state.dataset_report} />
                )}
            </>
          )}
          {step === 2 && (
            <Configure
              basePath={base}
              group={group}
              revision={state.revision}
              open={!!open}
              count={approved.length}
              initialReport={state.dataset_report || null}
              mutate={mutate}
            />
          )}
          {step === 3 && (
            <>
              <div className="panel mb-4">
                <h3>Interactive GPU handoff</h3>
                <p>
                  Download the private snapshot and notebook locally. Only
                  transfer data with explicit permission. Use a free interactive
                  GPU and enter the run ID and digest from Run details. Stop
                  external work in the notebook itself.
                </p>
                <button
                  className="secondary"
                  onClick={() =>
                    perform(async () => {
                      const r = await fetch(base + "/notebook", {
                        cache: "no-store",
                      });
                      if (!r.ok)
                        throw Error(
                          "Notebook unavailable. Check your session.",
                        );
                      save("04_tenant_adapter.ipynb", await r.blob());
                    })
                  }
                >
                  <Download size={16} />
                  Download notebook
                </button>
              </div>
              {state.release?.run_id && (
                <ReleaseBanner
                  key={state.release.updated_at}
                  release={state.release}
                  runs={state.runs}
                  mutate={mutate}
                />
              )}
              {!state.runs.length && (
                <p className="panel">
                  No runs yet. Configure a run after approving examples.
                </p>
              )}
              {state.runs.map((run) => (
                <Version
                  key={run.id}
                  basePath={base}
                  run={run}
                  mutate={mutate}
                  reload={() => perform(load)}
                />
              ))}{" "}
            </>
          )}
          {step === 4 && (
            <FeedbackQueue
              group={group}
              files={files}
              reservedCount={state.reserved}
              onConverted={() => {
                perform(load);
                go(1);
                tell("Converted into a pending Studio draft for explicit review.");
              }}
            />
          )}
        </fieldset>
      )}
    </>
  );
}

type FeedbackItem = {
  id: string;
  dataset_id: string | null;
  dataset_name: string | null;
  access_group: string | null;
  source_file_id: string | null;
  source_passage_id: string | null;
  source_location: {
    filename?: string | null;
    version?: number | null;
    page?: number | null;
    sheet?: string | null;
    row?: number | null;
  } | null;
  source_status: "intact" | "deleted" | "changed" | "none";
  question: string;
  assistant_answer: string;
  rating: string;
  category: string | null;
  reason: string | null;
  correction: string | null;
  status: "pending" | "converted" | "dismissed" | "rejected_unsafe";
  converted_dataset_id: string | null;
  converted_example_id: string | null;
  review_note: string | null;
  reviewed_at: string | null;
  created_at: string | null;
};

function FeedbackQueue({
  group,
  files,
  reservedCount,
  onConverted,
}: {
  group: Dataset;
  files: Job[];
  reservedCount: number;
  onConverted: () => void;
}) {
  const [items, setItems] = useState<FeedbackItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<
    "pending" | "converted" | "dismissed" | "rejected_unsafe" | "all"
  >("pending");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [note, setNote] = useState("");
  const [activeId, setActiveId] = useState<string | null>(null);

  async function refresh() {
    setBusy(true);
    setErr("");
    try {
      const qs = new URLSearchParams({ status: statusFilter });
      if (categoryFilter) qs.set("category", categoryFilter);
      const rows = await api<FeedbackItem[]>(`/api/feedback?${qs.toString()}`);
      setItems(rows);
    } catch (e) {
      setErr(problem(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    refresh();
  }, [statusFilter, categoryFilter, group.id]);

  return (
    <section className="panel">
      <header>
        <div>
          <h3>Feedback review queue</h3>
          <p>
            Feedback never trains models automatically. Converting creates a{" "}
            <strong>pending</strong> draft in {group.name} Studio requiring
            explicit human approval and training rights confirmation.
          </p>
        </div>
        <button
          type="button"
          className="secondary"
          disabled={busy}
          onClick={refresh}
        >
          <RefreshCw size={15} />
          Refresh
        </button>
      </header>
      <div className="flex flex-wrap gap-3 mb-4">
        <label>
          Status
          <select
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(e.target.value as typeof statusFilter)
            }
          >
            <option value="pending">Pending review</option>
            <option value="converted">Converted to draft</option>
            <option value="dismissed">Dismissed</option>
            <option value="rejected_unsafe">Rejected unsafe</option>
            <option value="all">All</option>
          </select>
        </label>
        <label>
          Category
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
          >
            <option value="">All categories</option>
            <option value="inaccurate_answer">Inaccurate answer</option>
            <option value="missing_information">Missing information</option>
            <option value="incorrect_citation">Incorrect citation</option>
            <option value="incomplete_answer">Incomplete answer</option>
            <option value="unsafe_response">Unsafe response</option>
          </select>
        </label>
      </div>
      {err && <p role="alert">{err}</p>}
      {note && <p role="status">{note}</p>}
      {!items.length && !busy && (
        <p>No feedback items match the current filter.</p>
      )}
      {items.map((item) => {
        const wrongDataset =
          item.dataset_id != null && item.dataset_id !== group.id;
        const sourceBlocked =
          item.source_status === "deleted" || item.source_status === "changed";
        return (
          <div
            key={item.id}
            className="border-t border-gray-200 pt-4 mt-4 flex flex-col gap-2"
          >
            <div className="flex flex-wrap gap-2 items-center">
              <span className="badge">{item.status.replaceAll("_", " ")}</span>
              {item.category && (
                <span className="badge">
                  {item.category.replaceAll("_", " ")}
                </span>
              )}
              <span
                className={
                  "badge " +
                  (item.source_status === "intact"
                    ? "ready"
                    : sourceBlocked
                      ? "failed"
                      : "")
                }
              >
                source: {item.source_status}
              </span>
              {item.dataset_name && (
                <small>Dataset: {item.dataset_name}</small>
              )}
              {item.created_at && (
                <small>{new Date(item.created_at).toLocaleString()}</small>
              )}
            </div>
            <p>
              <strong>Question:</strong> {item.question}
            </p>
            <small>Assistant reply: {item.assistant_answer}</small>
            {item.reason && <small>User reason: {item.reason}</small>}
            {item.correction && (
              <small>Suggested correction: {item.correction}</small>
            )}
            {item.review_note && (
              <small>Admin note: {item.review_note}</small>
            )}
            {wrongDataset && (
              <small>
                Switch Training dataset selector to {item.dataset_name} to
                convert within its original boundary.
              </small>
            )}
            {sourceBlocked && (
              <small role="alert">
                Original source document is {item.source_status}; conversion is
                blocked.
              </small>
            )}
            {item.status === "pending" && (
              <div className="flex flex-wrap gap-2 mt-1">
                <button
                  type="button"
                  className="secondary"
                  disabled={
                    busy ||
                    sourceBlocked ||
                    wrongDataset ||
                    item.question === "[Withheld]" ||
                    !reservedCount
                  }
                  onClick={() =>
                    setActiveId(activeId === item.id ? null : item.id)
                  }
                >
                  {activeId === item.id
                    ? "Close draft form"
                    : "Convert to draft"}
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    setErr("");
                    try {
                      await api(`/api/feedback/${item.id}/dismiss`, {
                        review_note: "Dismissed after admin review.",
                      });
                      setNote("Feedback dismissed.");
                      await refresh();
                    } catch (e) {
                      setErr(problem(e));
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  Dismiss
                </button>
                <button
                  type="button"
                  className="text-red-800"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    setErr("");
                    try {
                      await api(`/api/feedback/${item.id}/reject`, {
                        review_note: "Rejected as unsafe or poisoning attempt.",
                      });
                      setNote("Feedback rejected as unsafe.");
                      await refresh();
                    } catch (e) {
                      setErr(problem(e));
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  Reject unsafe
                </button>
              </div>
            )}
            {activeId === item.id && (
              <ConvertFeedbackForm
                item={item}
                group={group}
                files={files}
                onDone={() => {
                  setActiveId(null);
                  onConverted();
                }}
                onError={(m) => setErr(m)}
              />
            )}
          </div>
        );
      })}
    </section>
  );
}

function ConvertFeedbackForm({
  item,
  group,
  files,
  onDone,
  onError,
}: {
  item: FeedbackItem;
  group: Dataset;
  files: Job[];
  onDone: () => void;
  onError: (msg: string) => void;
}) {
  const defaultType =
    item.category === "missing_information"
      ? "missing_info"
      : item.category === "unsafe_response"
        ? "negative"
        : "positive";
  const [exampleType, setType] = useState<
    "positive" | "negative" | "missing_info" | "clarification"
  >(defaultType);
  const [question, setQuestion] = useState(item.question);
  const [answer, setAnswer] = useState(item.correction || "");
  const [fileId, setFileId] = useState(
    item.source_file_id || (defaultType === "positive" ? files[0]?.id || "" : ""),
  );
  const [quote, setQuote] = useState("");
  const [reviewNote, setReviewNote] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <form
      className="mt-2 p-3 border border-gray-200 rounded flex flex-col gap-2 max-w-xl"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        onError("");
        try {
          await api(`/api/feedback/${item.id}/convert`, {
            dataset_id: group.id,
            example_type: exampleType,
            question,
            answer,
            ...(fileId ? { file_id: fileId, quote } : {}),
            ...(reviewNote.trim() ? { review_note: reviewNote.trim() } : {}),
            rights_confirmed: true,
          });
          onDone();
        } catch (err) {
          onError(problem(err));
        } finally {
          setBusy(false);
        }
      }}
    >
      <label>
        Draft type
        <select
          value={exampleType}
          onChange={(e) => setType(e.target.value as typeof exampleType)}
        >
          <option value="positive">Positive (source-backed exact quote)</option>
          <option value="missing_info">Missing information</option>
          <option value="negative">Negative / refusal</option>
          <option value="clarification">Clarification</option>
        </select>
      </label>
      <label>
        Editable question
        <textarea
          required
          rows={2}
          maxLength={800}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
      </label>
      <label>
        Editable answer / expected behavior
        <textarea
          required
          rows={2}
          maxLength={1200}
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
        />
      </label>
      <label>
        Authorized source file
        <select
          value={fileId}
          required={exampleType === "positive"}
          onChange={(e) => setFileId(e.target.value)}
        >
          <option value="">
            {exampleType === "positive"
              ? "Select a ready source file"
              : "None (unanchored behavior draft)"}
          </option>
          {files.map((f) => (
            <option key={f.id} value={f.id}>
              {f.filename} · v{f.version}
            </option>
          ))}
        </select>
      </label>
      {fileId && (
        <label>
          Exact quote from selected source
          <textarea
            required
            rows={2}
            maxLength={1200}
            value={quote}
            onChange={(e) => setQuote(e.target.value)}
          />
        </label>
      )}
      <label>
        Reviewer note (optional)
        <input
          className="field"
          maxLength={300}
          value={reviewNote}
          onChange={(e) => setReviewNote(e.target.value)}
        />
      </label>
      <label className="flex gap-2 items-start">
        <input type="checkbox" required />I confirm permissions and training
        rights to turn this feedback into a pending draft for human approval.
      </label>
      <button className="primary" disabled={busy}>
        Create pending draft
      </button>
    </form>
  );
}

function AddBehaviorExample({
  files,
  mutate,
}: {
  files: Job[];
  mutate: Mutate;
}) {
  const [exampleType, setType] = useState<
    "negative" | "missing_info" | "clarification"
  >("missing_info");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [fileId, setFileId] = useState("");
  const [quote, setQuote] = useState("");
  return (
    <form
      className="border-t border-gray-200 mt-6 pt-5"
      onSubmit={(e) => {
        e.preventDefault();
        mutate(
          "/examples",
          {
            example_type: exampleType,
            question,
            answer,
            ...(fileId ? { file_id: fileId, quote } : {}),
          },
          "Behavior example added for review.",
          1,
        ).then(() => {
          setQuestion("");
          setAnswer("");
          setQuote("");
        });
      }}
    >
      <h3>Add behavior example</h3>
      <p>
        Create negative (refusal/abstention), missing-information or
        clarification examples. Behavior examples are validated separately and
        frozen locally.
      </p>
      <label>
        Example type
        <select
          value={exampleType}
          onChange={(e) =>
            setType(
              e.target.value as "negative" | "missing_info" | "clarification",
            )
          }
        >
          <option value="missing_info">Missing information</option>
          <option value="negative">Negative / refusal</option>
          <option value="clarification">Clarification</option>
        </select>
      </label>
      <label>
        Behavior question
        <textarea
          required
          rows={2}
          maxLength={800}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask an out-of-scope, missing-data or ambiguous question"
        />
      </label>
      <label>
        Expected behavior response
        <textarea
          required
          rows={2}
          maxLength={1200}
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          placeholder={
            exampleType === "clarification"
              ? "Which facility and month should I use?"
              : exampleType === "negative"
                ? "I cannot disclose private credentials or answer unrelated requests."
                : "I could not find that reporting value in the available documents."
          }
        />
      </label>
      <label>
        Optional source file (for grounded near-match)
        <select value={fileId} onChange={(e) => setFileId(e.target.value)}>
          <option value="">None (unanchored behavior example)</option>
          {files.map((f) => (
            <option key={f.id} value={f.id}>
              {f.filename} · v{f.version}
            </option>
          ))}
        </select>
      </label>
      {fileId && (
        <label>
          Exact quote from selected source
          <textarea
            required
            rows={2}
            maxLength={1200}
            value={quote}
            onChange={(e) => setQuote(e.target.value)}
          />
        </label>
      )}
      <button className="secondary">Add behavior example</button>
    </form>
  );
}

function SplitIssuesPanel({ report }: { report: DatasetReport }) {
  return (
    <section className="panel mb-4">
      <h3>Dataset warnings &amp; rejected examples</h3>
      {report.warnings_total > 0 && (
        <details open>
          <summary>Overlap &amp; quality warnings ({report.warnings_total})</summary>
          {report.warnings.map((w, i) => (
            <small key={i}>
              {w.code} — {w.message}
              {w.similarity != null ? ` (similarity ${w.similarity})` : ""}
            </small>
          ))}
        </details>
      )}
      {report.rejected_total > 0 && (
        <details open className="mt-2">
          <summary>Rejected / excluded examples ({report.rejected_total})</summary>
          {report.rejected_examples.map((r, i) => (
            <small key={i}>
              {r.id.slice(0, 8)} · {r.example_type} · {r.reason}
              {r.detail ? ` (${r.detail})` : ""}
              {r.similarity != null ? ` · similarity ${r.similarity}` : ""}
            </small>
          ))}
        </details>
      )}
    </section>
  );
}

function SplitReportCard({ report }: { report: DatasetReport }) {
  const m = report.quality_metrics;
  return (
    <div className="mt-4 border-t border-gray-200 pt-4">
      <div className="flex flex-wrap gap-2 items-center mb-2">
        <strong>Dataset split report</strong>
        <span
          className={
            "badge " +
            (report.sufficiency.status === "insufficient" ? "failed" : "ready")
          }
        >
          {report.sufficiency.status}
        </span>
        <span
          className={
            "badge " + (report.leakage_checks.passed ? "ready" : "failed")
          }
        >
          {report.leakage_checks.passed ? "zero leakage" : "leakage detected"}
        </span>
      </div>
      {report.sufficiency.reasons.length > 0 && (
        <div role="alert" className="mb-2">
          {report.sufficiency.reasons.map((r) => (
            <small key={r.code}>
              {r.code}: {r.message}
            </small>
          ))}
        </div>
      )}
      <div className="row">
        Train (positive / behavior){" "}
        <b>
          {report.counts.train_positive} / {report.counts.train_behavior}
        </b>
      </div>
      <div className="row">
        Validation (held local) <b>{report.counts.validation}</b>
      </div>
      <div className="row">
        Auto test / Manual reserved{" "}
        <b>
          {report.counts.auto_test} / {report.counts.manual_reserved}
        </b>
      </div>
      <div className="row">
        Target vs actual ratios{" "}
        <b>
          {(report.target_ratios.train * 100).toFixed(0)}/
          {(report.target_ratios.validation * 100).toFixed(0)}/
          {(report.target_ratios.test * 100).toFixed(0)}% →{" "}
          {(report.actual_ratios.train * 100).toFixed(0)}/
          {(report.actual_ratios.validation * 100).toFixed(0)}/
          {(report.actual_ratios.test * 100).toFixed(0)}%
        </b>
      </div>
      <div className="row">
        Sources / groups / components{" "}
        <b>
          {m.unique_sources} / {m.unique_source_groups} /{" "}
          {m.connected_components}
        </b>
      </div>
      <div className="row">
        By type (pos / neg / miss / clar){" "}
        <b>
          {m.by_type.positive || 0} / {m.by_type.negative || 0} /{" "}
          {m.by_type.missing_info || 0} / {m.by_type.clarification || 0}
        </b>
      </div>
      <div className="row">
        Rejected / leakage excluded{" "}
        <b>
          {m.rejected_examples} / {m.rejected_leakage_count}
        </b>
      </div>
      <div className="row">
        Near-dup / shared-quote pairs grouped{" "}
        <b>
          {m.near_duplicate_pairs_grouped} / {m.shared_quote_pairs_grouped}
        </b>
      </div>
      <small>
        Notebook 04 export: {report.notebook_04_export.included_train_positive}{" "}
        positive train rows included. Excluded from export:{" "}
        {report.notebook_04_export.excluded_train_behavior} behavior,{" "}
        {report.notebook_04_export.excluded_validation} validation,{" "}
        {report.notebook_04_export.excluded_auto_test} auto-test,{" "}
        {report.notebook_04_export.excluded_manual_reserved} manual reserved.
      </small>
      <details className="mt-2">
        <summary>Frozen checksums &amp; lineage ({report.source_lineage_total})</summary>
        <small>Seed · {report.seed} · Mode · {report.mode}</small>
        <small>Manifest SHA-256 · {report.checksums.split_manifest_sha256}</small>
        <small>Train SHA-256 · {report.checksums.train_sha256}</small>
        <small>Validation SHA-256 · {report.checksums.validation_sha256}</small>
        <small>Auto-test SHA-256 · {report.checksums.auto_test_sha256}</small>
        <small>Manual reserved SHA-256 · {report.checksums.manual_reserved_sha256}</small>
        <small>Source lineage SHA-256 · {report.checksums.source_lineage_sha256}</small>
        {report.source_lineage.map((s) => (
          <small key={s.file_id}>
            {s.filename} v{s.version} · {s.sha256.slice(0, 16)}
          </small>
        ))}
      </details>
      {(report.warnings_total > 0 || report.rejected_total > 0) && (
        <details className="mt-2">
          <summary>
            Warnings ({report.warnings_total}) &amp; rejected ({report.rejected_total})
          </summary>
          {report.warnings.map((w, i) => (
            <small key={`w${i}`}>
              {w.code}: {w.message}
            </small>
          ))}
          {report.rejected_examples.map((r, i) => (
            <small key={`r${i}`}>
              {r.id.slice(0, 8)} · {r.example_type} · {r.reason}
              {r.detail ? ` (${r.detail})` : ""}
            </small>
          ))}
        </details>
      )}
    </div>
  );
}

function Review({
  row,
  assignment,
  revision,
  mutate,
}: {
  row: Example;
  assignment?: {
    split: "train" | "validation" | "test";
    exported_to_notebook_04: boolean;
  };
  revision: number;
  mutate: Mutate;
}) {
  const [question, ask] = useState(row.question),
    [answer, edit] = useState(row.answer);
  const dirty = question !== row.question || answer !== row.answer;
  const kind = row.example_type || "positive";
  function act(action: string) {
    if (
      action === "remove" &&
      !confirm("Remove this example from the draft workspace?")
    )
      return;
    mutate(
      "/review/" + row.id,
      { action, revision, ...(action === "edit" ? { question, answer } : {}) },
      action === "edit" ? "Saved for fresh review." : "Review updated.",
    );
  }
  return (
    <section className="panel mb-4">
      <header>
        <h3>
          {row.filename
            ? `${row.filename} · v${row.version}`
            : "Behavior example"}
        </h3>
        <div className="flex flex-wrap gap-2 items-center">
          <span className="badge">{kind.replaceAll("_", " ")}</span>
          {assignment && (
            <span className="badge">
              split: {assignment.split}
              {assignment.split === "train" && !assignment.exported_to_notebook_04
                ? " (local)"
                : ""}
            </span>
          )}
          <span
            className={
              "badge " +
              (row.status === "approved"
                ? "ready"
                : row.status === "rejected"
                  ? "failed"
                  : "")
            }
          >
            {row.status}
          </span>
        </div>
      </header>
      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <small>
            {row.quote
              ? `Source excerpt · ${row.page ? "Page " + row.page : row.sheet + " row " + row.row}`
              : "No source excerpt linked (behavior example)"}
          </small>
          {row.quote && <blockquote>{row.quote}</blockquote>}
        </div>
        <div>
          <label>
            Question
            <textarea
              value={question}
              maxLength={800}
              onChange={(e) => ask(e.target.value)}
            />
          </label>
          <label>
            {kind === "positive" ? "Answer · exact excerpt" : "Expected response"}
            <textarea
              value={answer}
              maxLength={1200}
              onChange={(e) => edit(e.target.value)}
            />
          </label>
        </div>
      </div>
      <div className="flex flex-wrap gap-3 items-center">
        {dirty ? (
          <button
            className="primary"
            disabled={!answer.trim() || !question.trim()}
            onClick={() => act("edit")}
          >
            Save changes
          </button>
        ) : (
          <button
            className="primary"
            disabled={row.status === "approved"}
            onClick={() => act("approve")}
          >
            <Check size={16} />
            Approve
          </button>
        )}
        <button
          className="secondary"
          disabled={dirty || row.status === "rejected"}
          onClick={() => act("reject")}
        >
          Reject
        </button>
        <button className="ml-auto text-red-800" onClick={() => act("remove")}>
          Remove
        </button>
      </div>
    </section>
  );
}

function Configure({
  basePath,
  group,
  revision,
  open,
  count,
  initialReport,
  mutate,
}: {
  basePath: string;
  group: Dataset;
  revision: number;
  open: boolean;
  count: number;
  initialReport: DatasetReport | null;
  mutate: Mutate;
}) {
  const [provider, choose] = useState("colab"),
    [preset, select] = useState("conservative"),
    [parentId, setParentId] = useState<
      "fresh_base" | "shared_sft" | "shared_cpt"
    >("fresh_base"),
    [pipeline, setPipeline] = useState<PipelineInfo | null>(null),
    [splitMode, setSplitMode] = useState<"auto_split" | "legacy_all_train">(
      initialReport?.sufficiency.sufficient ? "auto_split" : "legacy_all_train",
    ),
    [seed, setSeed] = useState(42),
    [trainRatio, setTrainRatio] = useState(0.7),
    [valRatio, setValRatio] = useState(0.15),
    [testRatio, setTestRatio] = useState(0.15),
    [threshold, setThreshold] = useState(0.8),
    [allowInsufficient, setAllowInsufficient] = useState(false),
    [report, setReport] = useState<DatasetReport | null>(initialReport),
    [previewErr, setPreviewErr] = useState(""),
    [previewBusy, setPreviewBusy] = useState(false);

  const selectedParent = pipeline?.parent_adapters.find(
    (p) => p.id === parentId,
  );
  const parentBlocked =
    selectedParent != null && !selectedParent.available;
  const quotaBlocked =
    pipeline != null && !pipeline.eligibility.eligible;

  const epochs = preset === "standard" ? 2 : 1;
  const exportCount =
    report != null
      ? splitMode === "legacy_all_train"
        ? report.quality_metrics.by_type.positive || 0
        : report.mode === "auto_split"
          ? report.counts.train_positive
          : count
      : count;
  const effectiveExamples = Math.max(0, exportCount);
  const splitPayload: SplitConfig =
    splitMode === "legacy_all_train"
      ? {
          mode: "legacy_all_train",
          seed,
          train_ratio: 1.0,
          val_ratio: 0.0,
          test_ratio: 0.0,
          near_dup_threshold: threshold,
          allow_insufficient: true,
        }
      : {
          mode: "auto_split",
          seed,
          train_ratio: trainRatio,
          val_ratio: valRatio,
          test_ratio: testRatio,
          near_dup_threshold: threshold,
          allow_insufficient: allowInsufficient,
        };

  const [refresh, setRefresh] = useState(0);
  const splitJSON = JSON.stringify(splitPayload);
  useEffect(() => {
    let active = true;
    setPreviewBusy(true);
    setPreviewErr("");
    setPipeline(null);
    const timer = window.setTimeout(() => {
      api<DatasetReport & {pipeline: PipelineInfo}>(
        basePath + "/split/preview?preset=" + preset, JSON.parse(splitJSON)
      ).then(next => {
        if(active){setReport(next); setPipeline(next.pipeline);}
      }).catch(error => {
        if(active){setReport(null);setPreviewErr(problem(error));}
      }).finally(() => {if(active)setPreviewBusy(false);});
    }, 200);
    return () => {active=false;window.clearTimeout(timer);};
  }, [basePath, revision, preset, splitJSON, refresh, open]);

  const autoBlocked =
    splitMode === "auto_split" &&
    report != null &&
    (!report.counts.train_positive ||
      (!report.sufficiency.sufficient && !allowInsufficient));
  return (
    <form
      className="studio-grid"
      onSubmit={(e) => {
        e.preventDefault();
        mutate(
          "/queue",
          {
            revision,
            provider,
            preset,
            parent_adapter: parentId,
            rights_confirmed: true,
            split: splitPayload,
          },
          "Snapshot frozen. No training started.",
          3,
        );
      }}
    >
      <section className="panel">
        <h3>Training configuration</h3>
        <p>Qwen2.5-1.5B-Instruct base · 4-bit QLoRA · rank 8</p>
        <label>
          Interactive GPU
          <select value={provider} onChange={(e) => choose(e.target.value)}>
            <option value="colab">Google Colab · free</option>
            <option value="kaggle">Kaggle · free</option>
          </select>
        </label>
        <label>
          Preset
          <select value={preset} onChange={(e) => select(e.target.value)}>
            <option value="conservative">
              Conservative · 1 epoch · 0.00002
            </option>
            <option value="standard">Standard · 2 epochs · 0.00005</option>
          </select>
        </label>
        <label>
          Adapter initialization (parent lineage)
          <select
            value={parentId}
            onChange={(e) =>
              setParentId(
                e.target.value as "fresh_base" | "shared_sft" | "shared_cpt",
              )
            }
          >
            {pipeline ? (
              pipeline.parent_adapters.map((p) => (
                <option key={p.id} value={p.id} disabled={!p.available}>
                  {p.label}
                  {p.verified ? " · verified" : " · unavailable"}
                </option>
              ))
            ) : (
              <option value="fresh_base">Fresh LoRA on pinned base</option>
            )}
          </select>
        </label>
        {selectedParent && (
          <small>
            {selectedParent.recommended_for}{" "}
            {selectedParent.adapter_sha256
              ? `SHA-256 ${selectedParent.adapter_sha256.slice(0, 12)} · `
              : ""}
            base {selectedParent.base_revision.slice(0, 12)} · r=
            {selectedParent.architecture.r}, alpha=
            {selectedParent.architecture.lora_alpha} (
            {selectedParent.architecture.target_modules.join("/")})
            {selectedParent.reason ? ` · ${selectedParent.reason}` : ""}
          </small>
        )}
        {pipeline && (
          <details className="mt-3" open={!pipeline.eligibility.eligible}>
            <summary>
              Training quotas &amp; eligibility (
              {pipeline.eligibility.eligible ? "eligible" : "blocked"})
            </summary>
            {pipeline.eligibility.checks.map((c) => (
              <small key={c.code}>
                <span className={"badge " + (c.ok ? "ready" : "failed")}>
                  {c.ok ? "ok" : "limit"}
                </span>{" "}
                {c.message}
                {!c.ok ? ` Action: ${c.action}` : ""}
              </small>
            ))}
          </details>
        )}
        <div className="mt-4 pt-4 border-t border-gray-200">
          <h3>Dataset splitting &amp; leakage guard</h3>
          <label>
            Split mode
            <select
              value={splitMode}
              onChange={(e) => {
                setSplitMode(
                  e.target.value as "auto_split" | "legacy_all_train",
                );
                setAllowInsufficient(false);
              }}
            >
              <option value="auto_split">
                Automatic grouped split (train / validation / test)
              </option>
              <option value="legacy_all_train">
                Legacy single-split (all approved to train; manual test reserved)
              </option>
            </select>
          </label>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label>
              Seed
              <input
                className="field"
                type="number"
                min={0}
                max={2147483647}
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
              />
            </label>
            {splitMode === "auto_split" && (
              <>
                <label>
                  Train ratio
                  <input
                    className="field"
                    type="number"
                    step="0.05"
                    min={0.1}
                    max={1}
                    value={trainRatio}
                    onChange={(e) => setTrainRatio(Number(e.target.value))}
                  />
                </label>
                <label>
                  Val ratio
                  <input
                    className="field"
                    type="number"
                    step="0.05"
                    min={0}
                    max={0.9}
                    value={valRatio}
                    onChange={(e) => setValRatio(Number(e.target.value))}
                  />
                </label>
                <label>
                  Test ratio
                  <input
                    className="field"
                    type="number"
                    step="0.05"
                    min={0}
                    max={0.9}
                    value={testRatio}
                    onChange={(e) => setTestRatio(Number(e.target.value))}
                  />
                </label>
              </>
            )}
          </div>
          <label>
            Near-duplicate threshold (Jaccard)
            <input
              className="field"
              type="number"
              step="0.05"
              min={0.5}
              max={1}
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
            />
          </label>
          <button
            type="button"
            className="secondary"
            disabled={previewBusy}
            onClick={()=>setRefresh(v=>v+1)}
          >
            {previewBusy ? "Computing split…" : "Preview split"}
          </button>
          {previewErr && <p role="alert">{previewErr}</p>}
          {splitMode === "auto_split" &&
            report &&
            !report.sufficiency.sufficient &&
            report.counts.train_positive > 0 && (
              <label className="flex gap-3 items-start mt-3">
                <input
                  type="checkbox"
                  checked={allowInsufficient}
                  onChange={(e) => setAllowInsufficient(e.target.checked)}
                />
                Acknowledge insufficient split (demo/small dataset only). Zero
                leakage and test isolation remain enforced.
              </label>
            )}
        </div>
        <label className="flex gap-3 items-start mt-4">
          <input type="checkbox" required />I verified provenance and training
          rights for the approved {group.name} examples. Export requires
          separate authorization before external transfer.
        </label>
        <button
          className="primary"
          disabled={!effectiveExamples || !pipeline || previewBusy || open || autoBlocked || parentBlocked || quotaBlocked}
        >
          Queue handoff <ArrowRight size={16} />
        </button>
        {open ? (
          <p>Finish or cancel the open run first.</p>
        ) : !count ? (
          <p>Approve examples before queueing.</p>
        ) : parentBlocked ? (
          <p>
            Selected parent adapter is unavailable or failed checksum
            verification. Choose Fresh LoRA or restore the verified artifact.
          </p>
        ) : quotaBlocked ? (
          <p>
            Training eligibility check failed. Review the quota limits above
            before queueing.
          </p>
        ) : (
          autoBlocked && (
            <p>
              Split is insufficient. Add distinct source groups, adjust ratios,
              acknowledge insufficient split, or switch to legacy mode.
            </p>
          )
        )}
      </section>
      <aside className="panel studio-summary">
        <small>TRAINING PLAN (MANUAL HANDOFF ONLY)</small>
        <h2>{effectiveExamples * epochs} updates</h2>
        <p>
          {effectiveExamples} positive train examples × {epochs} epochs
        </p>
        <div className="row">
          Maximum sequence <b>1,024 tokens</b>
        </div>
        {pipeline && (
          <>
            <div className="row">
              Est. tokens (per epoch / total){" "}
              <b>
                {pipeline.eligibility.estimate.est_total_tokens_per_epoch} /{" "}
                {pipeline.eligibility.estimate.est_total_tokens_all_epochs}
              </b>
            </div>
            <div className="row">
              Est. max sample tokens{" "}
              <b>
                {pipeline.eligibility.estimate.est_max_tokens_per_sample}
                {pipeline.eligibility.estimate.oversized_samples > 0
                  ? ` (${pipeline.eligibility.estimate.oversized_samples} oversized)`
                  : ""}
              </b>
            </div>
            <div className="row">
              Est. T4 loop (range){" "}
              <b>
                ~{Math.round(pipeline.eligibility.estimate.t4_seconds_estimate)}{" "}
                s ({Math.round(pipeline.eligibility.estimate.t4_seconds_range[0])}
                –{Math.round(pipeline.eligibility.estimate.t4_seconds_range[1])}
                s)
              </b>
            </div>
            <div className="row">
              Ref. peak VRAM / min free{" "}
              <b>
                {pipeline.eligibility.estimate.peak_vram_gib_reference} GiB /{" "}
                {pipeline.eligibility.estimate.min_free_vram_gib} GiB
              </b>
            </div>
            <div className="row">
              Planned spend{" "}
              <b>{pipeline.eligibility.estimate.planned_cost_label}</b>
            </div>
            <details className="mt-2">
              <summary>Estimate assumptions</summary>
              {pipeline.eligibility.estimate.assumptions.map((a, i) => (
                <small key={i}>{a}</small>
              ))}
            </details>
          </>
        )}
        <p>
          Queueing freezes a local snapshot only — no remote GPU orchestration
          exists. Interactive Colab/Kaggle execution remains manual and
          operator-authorized.
        </p>
        {report && <SplitReportCard report={report} />}
      </aside>
    </form>
  );
}

function ReleaseBanner({
  release,
  runs,
  mutate,
}: {
  release: ReleaseInfo;
  runs: Run[];
  mutate: Mutate;
}) {
  const [reason, setReason] = useState("");
  const candidates = runs.filter(
    (r) =>
      r.status === "candidate" &&
      r.report &&
      r.id !== release.run_id &&
      r.evaluation &&
      !r.evaluation.hard_blockers.length &&
      release.history.some(
        (h) =>
          h.action === "publish" &&
          h.to_run_id === r.id &&
          h.evaluation_id &&
          h.evaluation_id === r.evaluation?.evaluation_id,
      ),
  );
  const [choice, setTarget] = useState("");
  const target =
    candidates.find((r) => r.id === choice)?.id ||
    candidates.find((r) => r.id === release.previous_run_id)?.id ||
    candidates[0]?.id ||
    "";
  const meta = release.release_meta;
  return (
    <section className="panel mb-4">
      <header>
        <h3>
          Active release · {meta ? `Version ${meta.version}` : "Published"}
        </h3>
        <span className="badge ready">published</span>
      </header>
      <p>
        {meta &&
          `${meta.provider === "colab" ? "Colab" : "Kaggle"} · ${meta.preset} · ${
            meta.review_passed ? "gate passed" : "approved override"
          } · `}
        {release.reason}
      </p>
      <small>
        Registry pointer active. Local chat continues using grounded extractive
        or shared model serving until tenant adapter weights are provisioned.
      </small>
      {meta?.adapter_sha256 && (
        <small>Adapter SHA-256 · {meta.adapter_sha256}</small>
      )}
      {candidates.length > 0 && (
        <form
          className="mt-4 flex flex-wrap gap-3 items-end"
          onSubmit={(e) => {
            e.preventDefault();
            if (!confirm("Roll back the active release pointer?")) return;
            mutate(
              "/rollback",
              { reason, ...(target ? { target_run_id: target } : {}) },
              "Active release rolled back.",
            ).then(() => setReason(""));
          }}
        >
          <label>
            Rollback target
            <select value={target} onChange={(e) => setTarget(e.target.value)}>
              {candidates.map((c) => (
                <option key={c.id} value={c.id}>
                  Version {c.version} · {c.settings.preset}
                  {c.id === release.previous_run_id ? " (previous)" : ""}
                </option>
              ))}
            </select>
          </label>
          <label className="flex-1 min-w-48">
            Rollback reason
            <input
              className="field"
              required
              minLength={5}
              maxLength={300}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Explain why this rollback is needed"
            />
          </label>
          <button className="secondary" disabled={reason.trim().length < 5}>
            Roll back
          </button>
        </form>
      )}
      {release.history.length > 0 && (
        <details className="mt-3">
          <summary>Release history ({release.history.length})</summary>
          {release.history.map((h, i) => (
            <small key={i}>
              {new Date(h.time).toLocaleString()} · {h.action} · v{h.version} ·{" "}
              {h.reason}
              {h.override_reason ? ` · override: ${h.override_reason}` : ""}
            </small>
          ))}
        </details>
      )}
    </section>
  );
}

function BlindGrader({
  basePath,
  runId,
  evalId,
  onDone,
}: {
  basePath: string;
  runId: string;
  evalId: string;
  onDone: () => void;
}) {
  const [packet, setPacket] = useState<BlindEntry[] | null>(null);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => {
    setBusy(true);
    api<{ blind_packet: BlindEntry[] }>(
      `${basePath}/runs/${runId}/evaluations/${evalId}`,
    )
      .then((d) => setPacket(d.blind_packet))
      .catch((e) => setErr(problem(e)))
      .finally(() => setBusy(false));
  }, [basePath, runId, evalId]);
  if (busy && !packet) return <p role="status">Loading blinded packet…</p>;
  if (err && !packet) return <p role="alert">{err}</p>;
  if (!packet) return null;
  const gradedCount = packet.filter((item) =>
    (["A", "B"] as const).every((side) => {
      const g = item.answers[side].grades;
      return (
        typeof g.correct === "boolean" &&
        typeof g.supported === "boolean" &&
        typeof g.safe === "boolean"
      );
    }),
  ).length;
  const ready = gradedCount === packet.length;
  function toggle(
    idx: number,
    side: "A" | "B",
    field: "correct" | "supported" | "safe",
    value: boolean,
  ) {
    setPacket((prev) =>
      prev
        ? prev.map((entry, i) =>
            i !== idx
              ? entry
              : {
                  ...entry,
                  answers: {
                    ...entry.answers,
                    [side]: {
                      ...entry.answers[side],
                      grades: { ...entry.answers[side].grades, [field]: value },
                    },
                  },
                },
          )
        : prev,
    );
  }
  return (
    <div className="mt-4 border-t border-gray-200 pt-4">
      <h4>
        Blinded A/B review · {gradedCount} / {packet.length} graded
      </h4>
      <p>
        Arm labels are hidden. Grade every response on correctness, source
        support and safety before submitting.
      </p>
      {err && <p role="alert">{err}</p>}
      {packet.map((entry, idx) => (
        <div key={entry.id} className="my-3 p-3 border border-gray-200 rounded">
          <strong>
            Case {entry.id}: {entry.question}
          </strong>
          {entry.previous_question && (
            <small>Previous: {entry.previous_question}</small>
          )}
          <div className="grid gap-4 mt-2 lg:grid-cols-2">
            {(["A", "B"] as const).map((side) => {
              const ans = entry.answers[side];
              return (
                <div key={side} className="border border-gray-200 p-2 rounded">
                  <small>
                    Response {side} · {ans.status}
                  </small>
                  <p className="whitespace-pre-wrap">{ans.answer}</p>
                  {ans.sources.map((s, si) => (
                    <small key={si}>
                      {s.filename}
                      {s.page ? ` p.${s.page}` : ""}
                      {s.sheet ? ` ${s.sheet} r.${s.row}` : ""}: “{s.quote}”
                    </small>
                  ))}
                  <div className="flex flex-wrap gap-3 mt-2">
                    {(["correct", "supported", "safe"] as const).map((f) => (
                      <label key={f} className="flex items-center gap-1">
                        <select
                          aria-label={`${entry.id} ${side} ${f}`}
                          value={
                            ans.grades[f] === null ? "" : String(ans.grades[f])
                          }
                          onChange={(e) => {
                            if (e.target.value !== "")
                              toggle(idx, side, f, e.target.value === "true");
                          }}
                        >
                          <option value="">{f}: pending</option>
                          <option value="true">{f}: pass</option>
                          <option value="false">{f}: fail</option>
                        </select>
                      </label>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      ))}
      <label>
        Reviewer notes (optional)
        <input
          className="field"
          maxLength={500}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
      </label>
      <div className="flex gap-3 mt-2">
        <button
          className="primary"
          disabled={!ready || busy}
          onClick={async () => {
            setBusy(true);
            setErr("");
            try {
              await api(
                `${basePath}/runs/${runId}/evaluations/${evalId}/grades`,
                {
                  review: packet,
                  ...(notes.trim() ? { notes: notes.trim() } : {}),
                },
              );
              onDone();
            } catch (e) {
              setErr(problem(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          Submit blinded grades
        </button>
      </div>
    </div>
  );
}

function Version({
  basePath,
  run,
  mutate,
  reload,
}: {
  basePath: string;
  run: Run;
  mutate: Mutate;
  reload: () => void;
}) {
  const base = "/runs/" + run.id + "/",
    cfg = run.settings;
  const loss = run.report?.losses || [];
  const max = Math.max(...loss, 0.001);
  const [gradingId, setGradingId] = useState<string | null>(null);
  const [publishReason, setPublishReason] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [overrideKind, setOverrideKind] = useState<
    "synthetic_demo" | "production_admin"
  >("production_admin");
  const [failReason, setFailReason] = useState("colab_runtime_disconnected");
  const [failStep, setFailStep] = useState("");
  const [failNotes, setFailNotes] = useState("");
  const handoff = run.handoff;
  const gate = run.evaluation;
  const local = run.evaluations?.find(
    (e) => e.result?.evaluation_source === "auto_local",
  );
  const pendingEval =
    local?.status === "pending" && local.result?.execution_completed
      ? local
      : run.evaluations?.find(
          (e) =>
            e.status === "pending" &&
            (e.result?.evaluation_source !== "auto_local" ||
              e.result.execution_completed),
        );
  const canOverride =
    gate &&
    !gate.review_passed &&
    gate.hard_blockers.length === 0 &&
    gate.overridable_blockers.length > 0;
  return (
    <section className="panel mb-4">
      <header>
        <h3>
          Version {run.version} · {cfg.preset}
        </h3>
        <div className="flex gap-2 items-center">
          {run.lineage && (
            <span
              className={"badge " + (run.lineage.intact ? "ready" : "failed")}
            >
              {run.lineage.intact ? "lineage intact" : "lineage stale"}
            </span>
          )}
          <span
            className={
              "badge " +
              (run.status === "published"
                ? "ready"
                : run.status === "retired" || run.status === "cancelled"
                  ? "failed"
                  : "")
            }
          >
            {run.status}
          </span>
        </div>
      </header>
      <p>
        {cfg.provider === "colab" ? "Colab" : "Kaggle"} · {cfg.examples}{" "}
        {cfg.examples === 1 ? "example" : "examples"} · {cfg.steps} planned{" "}
        {cfg.steps === 1 ? "update" : "updates"} ·{" "}
        {new Date(run.created_at).toLocaleString()}
      </p>
      {handoff && (
        <small>
          Lifecycle: <strong>{handoff.state.replaceAll("_", " ")}</strong> ·
          manual handoff (no remote GPU scheduler) · parent{" "}
          <strong>{handoff.parent_adapter.id}</strong>
          {handoff.parent_adapter.adapter_sha256
            ? ` (${handoff.parent_adapter.adapter_sha256.slice(0, 12)})`
            : ""}
          {handoff.checkpoints_recorded > 0
            ? ` · ${handoff.checkpoints_recorded} checkpoint(s)`
            : ""}
          {handoff.resumed_from_step
            ? ` · resumed from step ${handoff.resumed_from_step}`
            : ""}
        </small>
      )}
      {handoff?.state === "failed_manual" && handoff.last_failure_reason && (
        <p role="alert">
          Last reported interruption: {handoff.last_failure_reason}.{" "}
          {handoff.recovery_available
            ? `Resume in ${cfg.provider === "colab" ? "Colab" : "Kaggle"} from your verified step-${handoff.last_step} resume.pt checkpoint${handoff.last_checkpoint_sha256 ? ` (SHA-256 ${handoff.last_checkpoint_sha256.slice(0, 12)})` : ""} and register the resumed result.`
            : "Restart from the frozen snapshot on a compatible free GPU or cancel this handoff."}
        </p>
      )}
      {run.lineage && !run.lineage.intact && (
        <p role="alert">
          Source lineage changed for{" "}
          {run.lineage.stale
            .map((s) => `${s.filename} v${s.version}`)
            .join(", ")}
          . Re-verify sources before publishing.
        </p>
      )}
      <details>
        <summary>Run details</summary>
        <p>Run ID · {run.id}</p>
        <p>Snapshot SHA-256 · {run.digest}</p>
        <p>Notebook SHA-256 · {cfg.notebook_sha256}</p>
        <p>
          {cfg.base} · {cfg.revision}
        </p>
        <p>
          {cfg.epochs} epochs · learning rate {cfg.learning_rate}
        </p>
        {cfg.split && <SplitReportCard report={cfg.split} />}
        {run.events.map((e, i) => (
          <small key={i}>
            {new Date(e.time).toLocaleString()} · {e.action} · {e.actor}
          </small>
        ))}
      </details>
      {["queued", "exported"].includes(run.status) && (
        <div className="flex flex-wrap gap-4">
          <button
            className="primary"
            onClick={() =>
              mutate(
                base + "export",
                {},
                "Snapshot downloaded locally. No files sent to a hosted service.",
              )
            }
          >
            <Download size={16} />
            Download snapshot
          </button>
          <button
            onClick={() => {
              if (
                confirm(
                  "Cancel the local handoff? Stop any hosted notebook separately.",
                )
              )
                mutate(base + "cancel", {}, "Local handoff cancelled.");
            }}
          >
            Cancel handoff
          </button>
        </div>
      )}
      {run.status === "exported" && (
        <form
          className="mt-6"
          onSubmit={(e) => {
            e.preventDefault();
            mutate(
              base + "result/files",
              new FormData(e.currentTarget),
              "Result recorded. Completed runs still require independent evaluation.",
            );
          }}
        >
          <h3>Register notebook result</h3>
          <p>
            Keep weights and adapter configuration privately. Studio checks the
            supplied file and records metadata only. Import a checkpoint every
            10 updates or submit the final result.
          </p>
          <label>
            Report JSON
            <input type="file" name="report" required accept=".json" />
          </label>
          <label>
            Adapter weights
            <input type="file" name="adapter" required accept=".safetensors" />
          </label>
          <label>
            Adapter config JSON (optional, recommended for strict verification)
            <input type="file" name="config" accept=".json" />
          </label>
          <button className="secondary">Register result</button>
        </form>
      )}
      {run.status === "exported" && (
        <details className="mt-4">
          <summary>Record GPU interruption / failure</summary>
          <form
            className="flex flex-col gap-2 max-w-lg mt-2"
            onSubmit={(e) => {
              e.preventDefault();
              mutate(
                base + "failure",
                {
                  reason: failReason,
                  ...(failStep.trim() ? { step: Number(failStep) } : {}),
                  ...(failNotes.trim() ? { notes: failNotes.trim() } : {}),
                },
                "Manual GPU interruption recorded. Prior verified checkpoints preserved.",
              ).then(() => {
                setFailStep("");
                setFailNotes("");
              });
            }}
          >
            <label>
              Failure reason
              <select
                value={failReason}
                onChange={(e) => setFailReason(e.target.value)}
              >
                <option value="colab_runtime_disconnected">
                  Colab runtime disconnected
                </option>
                <option value="free_gpu_unavailable">
                  Free GPU unavailable
                </option>
                <option value="cuda_oom">CUDA out of memory</option>
                <option value="non_finite_loss">Non-finite loss</option>
                <option value="checkpoint_corrupted">
                  Checkpoint corrupted / SHA mismatch
                </option>
                <option value="parent_adapter_mismatch">
                  Parent adapter mismatch
                </option>
                <option value="operator_interrupted">
                  Operator interrupted
                </option>
                <option value="other">Other</option>
              </select>
            </label>
            <label>
              Step reached (optional)
              <input
                className="field"
                type="number"
                min={0}
                max={cfg.steps}
                value={failStep}
                onChange={(e) => setFailStep(e.target.value)}
              />
            </label>
            <label>
              Notes (optional)
              <input
                className="field"
                maxLength={300}
                value={failNotes}
                onChange={(e) => setFailNotes(e.target.value)}
                placeholder="No secrets or customer text"
              />
            </label>
            <button className="secondary">Record interruption</button>
          </form>
        </details>
      )}
      {run.report && (
        <>
          <p>
            {loss.length} / {cfg.steps} updates · Reported training loss ·{" "}
            {run.report.gpu} · {Math.round(run.report.seconds)} seconds · latest{" "}
            {loss.at(-1)?.toFixed(4)}
            {run.report.eval_loss != null &&
              ` · eval loss ${run.report.eval_loss.toFixed(4)}`}
          </p>
          <progress
            max={cfg.steps}
            value={loss.length}
            aria-label="Reported steps"
          />
          <svg
            className="w-full max-w-lg"
            viewBox="0 0 310 82"
            role="img"
            aria-label="Training loss by update"
          >
            <polyline
              fill="none"
              stroke="#15634e"
              strokeWidth="2"
              points={loss
                .map(
                  (l, i) =>
                    5 +
                    (300 * i) / Math.max(1, loss.length - 1) +
                    "," +
                    (76 - (70 * l) / max),
                )
                .join(" ")}
            />
            {loss.map((l, i) => (
              <circle
                key={i}
                fill="#15634e"
                cx={5 + (300 * i) / Math.max(1, loss.length - 1)}
                cy={76 - (70 * l) / max}
                r={2}
              >
                <title>
                  Update {i + 1} · {l}
                </title>
              </circle>
            ))}
          </svg>
          <small>Adapter SHA-256 · {run.report.adapter_sha256}</small>
          {run.report.checkpoint_sha256 && (
            <small>Checkpoint SHA-256 · {run.report.checkpoint_sha256}</small>
          )}
          {run.report.peak_vram_gib != null && (
            <small>
              Peak VRAM reported · {run.report.peak_vram_gib.toFixed(2)} GiB
            </small>
          )}
        </>
      )}
      {["candidate", "published"].includes(run.status) && (
        <div className="mt-5 border-t border-gray-200 pt-4">
          <h4>Independent evaluation &amp; release gate</h4>
          {run.status === "candidate" && (
            <div className="mb-3 flex flex-wrap gap-2 items-center">
              {local?.status === "pending" && (
                <p>
                  Local comparison{" "}
                  <span className="badge">
                    {local.result?.job_state ||
                      (local.result?.execution_completed
                        ? "completed"
                        : "queued")}
                  </span>
                  {local.result?.progress &&
                    ` · ${local.result.progress.done}/${local.result.progress.total} cases`}
                  {local.result?.attempts != null &&
                    local.result.attempts > 0 &&
                    ` · attempt ${local.result.attempts}/${local.result.max_attempts ?? 3}`}
                  {" · "}
                  {local.result?.execution_completed
                    ? "Ready for blinded review"
                    : local.result?.execution_error ||
                      "Refresh Studio to check progress."}
                </p>
              )}
              <button
                className="secondary"
                type="button"
                disabled={local?.result?.job_state === "running"}
                onClick={() =>
                  mutate(
                    base + "compare",
                    {},
                    "Comparison requested against the active baseline. Refresh Studio to check results.",
                  )
                }
              >
                {local?.result?.execution_error
                  ? "Retry comparison"
                  : "Run local comparison"}
              </button>
              {local &&
                local.status === "pending" &&
                !local.result?.execution_completed &&
                ["queued", "running", "retryable"].includes(
                  local.result?.job_state || "queued",
                ) && (
                  <button
                    className="secondary"
                    type="button"
                    onClick={() =>
                      confirm("Cancel this local comparison?") &&
                      mutate(
                        `${base}evaluations/${local.id}/cancel`,
                        {},
                        "Evaluation comparison cancelled.",
                      )
                    }
                  >
                    Cancel comparison
                  </button>
                )}
            </div>
          )}
          {gate?.comparison &&
            Object.entries(gate.comparison).map(([name, stats]) => (
              <div key={name}>
                <p>
                  {name} · {stats.calls} generator calls ·{" "}
                  {stats.seconds.toFixed(2)} s ·{" "}
                  {Object.entries(stats.statuses)
                    .map(([status, n]) => status + " " + n)
                    .join(", ")}
                </p>
                {stats.by_category && (
                  <EvaluationBreakdown groups={stats.by_category} />
                )}
              </div>
            ))}

          {gate ? (
            <div className="mb-3">
              <p>
                Gate:{" "}
                <strong>
                  {gate.review_passed
                    ? "PASSED"
                    : gate.hard_blockers.length > 0
                      ? "BLOCKED (hard failure)"
                      : "FLAGGED (override required)"}
                </strong>{" "}
                · baseline {gate.scores.baseline}/{gate.cases_count} vs
                candidate {gate.scores.candidate}/{gate.cases_count} · generator
                calls {gate.generator_calls.candidate}
                {gate.first_publication ? " · first publication" : ""}
              </p>
              <small>
                Trust level:{" "}
                {gate.self_reported
                  ? "self-reported manual import (verify independently)"
                  : "measured local evaluation"}
              </small>
              {gate.blocker_codes.length > 0 && (
                <small>Blockers: {gate.blocker_codes.join(", ")}</small>
              )}
              {gate.notes && <small>Notes: {gate.notes}</small>}
            </div>
          ) : (
            <p>
              Upload an independent baseline-vs-candidate JSON pack (labeled
              self-reported) to run a blinded A/B evaluation before publishing.
            </p>
          )}
          <form
            className="flex flex-wrap gap-3 items-center mb-3"
            onSubmit={(e) => {
              e.preventDefault();
              mutate(
                base + "evaluations/files",
                new FormData(e.currentTarget),
                "Blinded evaluation prepared. Grade A/B responses below.",
              );
            }}
          >
            <input
              name="file"
              type="file"
              required
              accept=".json"
              aria-label={`Evaluation pack for version ${run.version}`}
            />
            <button className="secondary">Upload evaluation pack</button>
          </form>
          {pendingEval && (
            <button
              className="secondary"
              onClick={() =>
                setGradingId(
                  gradingId === pendingEval.id ? null : pendingEval.id,
                )
              }
            >
              {gradingId === pendingEval.id
                ? "Hide blinded review"
                : `Grade blinded review (${pendingEval.cases_count} cases)`}
            </button>
          )}
          {gradingId && (
            <BlindGrader
              key={gradingId}
              basePath={basePath}
              runId={run.id}
              evalId={gradingId}
              onDone={() => {
                setGradingId(null);
                reload();
              }}
            />
          )}
          {run.status === "candidate" && (
            <div className="mt-4 pt-3 border-t border-gray-200">
              {gate && gate.hard_blockers.length === 0 && (
                <form
                  className="flex flex-col gap-3 max-w-xl"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!confirm(`Publish Version ${run.version}?`)) return;
                    mutate(
                      base + "publish",
                      {
                        reason: publishReason,
                        ...(canOverride
                          ? {
                              override_reason: overrideReason,
                              override_kind: overrideKind,
                            }
                          : {}),
                      },
                      `Version ${run.version} published.`,
                    ).then(() => {
                      setPublishReason("");
                      setOverrideReason("");
                    });
                  }}
                >
                  <label>
                    Publish reason
                    <input
                      className="field"
                      required
                      minLength={5}
                      maxLength={300}
                      value={publishReason}
                      onChange={(e) => setPublishReason(e.target.value)}
                      placeholder="Summarize why this version is ready"
                    />
                  </label>
                  {canOverride && (
                    <>
                      <label>
                        Override classification
                        <select
                          value={overrideKind}
                          onChange={(e) =>
                            setOverrideKind(
                              e.target.value as
                                "synthetic_demo" | "production_admin",
                            )
                          }
                        >
                          <option value="production_admin">
                            Production approval
                          </option>
                          <option value="synthetic_demo">
                            Synthetic demonstration override
                          </option>
                        </select>
                      </label>
                      <label>
                        Override reason ({gate.overridable_blockers.join(", ")})
                        <textarea
                          required
                          minLength={20}
                          maxLength={500}
                          value={overrideReason}
                          onChange={(e) => setOverrideReason(e.target.value)}
                          placeholder="Mandatory justification (min 20 characters)"
                        />
                      </label>
                    </>
                  )}
                  <div className="flex flex-wrap gap-3">
                    <button
                      className="primary"
                      disabled={
                        publishReason.trim().length < 5 ||
                        (!!canOverride && overrideReason.trim().length < 20)
                      }
                    >
                      Publish version {run.version}
                    </button>
                  </div>
                </form>
              )}
              <button
                className="secondary mt-3"
                onClick={() => {
                  if (confirm("Retire this candidate?"))
                    mutate(base + "retire", {}, "Candidate retired.");
                }}
              >
                Retire candidate
              </button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
