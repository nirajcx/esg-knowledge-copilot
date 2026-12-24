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
  filename: string;
  version: number;
  page: number | null;
  sheet: string | null;
  row: number | null;
  question: string;
  answer: string;
  quote: string;
  status: string;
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
  };
  events: { action: string; time: string; actor: string }[];
  report: null | {
    adapter_sha256: string;
    losses: number[];
    gpu: string;
    seconds: number;
    eval_loss?: number | null;
    peak_vram_gib?: number | null;
    resumed_from_step?: number | null;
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
  examples: Example[];
  release?: ReleaseInfo | null;
  runs: Run[];
};
const steps = [
  ["Prepare", Database],
  ["Review", FileCheck2],
  ["Configure", SlidersHorizontal],
  ["Runs & versions", History],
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
      const result = await api<unknown>(base + suffix, data);
      if (suffix.endsWith("/export"))
        save(
          "snapshot.json",
          new Blob([JSON.stringify(result)], { type: "application/json" }),
        );
      await load();
      if (target !== undefined) go(target);
      tell(message);
    });
  const source = files.find((f) => f.id === file) || files[0];
  const approved = state?.examples.filter((r) => r.status === "approved") || [];
  const open = state?.runs.some((r) =>
    ["queued", "exported"].includes(r.status),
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
                              The answer must occur in the exact quote.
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
                  revision={state.revision}
                  mutate={mutate}
                />
              ))}
            </>
          )}
          {step === 2 && (
            <Configure
              group={group}
              revision={state.revision}
              open={!!open}
              count={approved.length}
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
        </fieldset>
      )}
    </>
  );
}

function Review({
  row,
  revision,
  mutate,
}: {
  row: Example;
  revision: number;
  mutate: Mutate;
}) {
  const [question, ask] = useState(row.question),
    [answer, edit] = useState(row.answer);
  const dirty = question !== row.question || answer !== row.answer;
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
          {row.filename} · v{row.version}
        </h3>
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
      </header>
      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <small>
            Source excerpt ·{" "}
            {row.page ? "Page " + row.page : row.sheet + " row " + row.row}
          </small>
          <blockquote>{row.quote}</blockquote>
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
            Answer · exact excerpt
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
  group,
  revision,
  open,
  count,
  mutate,
}: {
  group: Dataset;
  revision: number;
  open: boolean;
  count: number;
  mutate: Mutate;
}) {
  const [provider, choose] = useState("colab"),
    [preset, select] = useState("conservative");
  const epochs = preset === "standard" ? 2 : 1;
  return (
    <form
      className="studio-grid"
      onSubmit={(e) => {
        e.preventDefault();
        mutate(
          "/queue",
          { revision, provider, preset, rights_confirmed: true },
          "Snapshot frozen. No training started.",
          3,
        );
      }}
    >
      <section className="panel">
        <h3>Training configuration</h3>
        <p>Fresh Qwen2.5-1.5B-Instruct base · 4-bit QLoRA · rank 8</p>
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
        <label className="flex gap-3 items-start">
          <input type="checkbox" required />I verified provenance and training
          rights for the approved {group.name} examples. Export requires
          separate authorization before external transfer.
        </label>
        <button className="primary" disabled={!count || open}>
          Queue handoff <ArrowRight size={16} />
        </button>
        {open ? (
          <p>Finish or cancel the open run first.</p>
        ) : (
          !count && <p>Approve examples before queueing.</p>
        )}
      </section>
      <aside className="panel studio-summary">
        <small>TRAINING PLAN (LOCAL HANDOFF ONLY)</small>
        <h2>{count * epochs} updates</h2>
        <p>
          {count} approved examples × {epochs} epochs
        </p>
        <div className="row">
          Maximum sequence <b>1,024 tokens</b>
        </div>
        <div className="row">
          Est. Colab T4 loop{" "}
          <b>~{Math.max(1, Math.round(count * epochs * 2.5))} s</b>
        </div>
        <div className="row">
          Planned spend <b>Free tier (unmeasured)</b>
        </div>
        <p>
          Queueing freezes a local snapshot only — no GPU starts automatically.
          Duration estimate assumes ~2.5 s/update measured on our synthetic T4
          trial. Stop if no free GPU is available.
        </p>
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
          <button className="secondary">Register result</button>
        </form>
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
