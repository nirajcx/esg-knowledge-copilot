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
  };
};
type State = {
  revision: number;
  reserved: number;
  examples: Example[];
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
                      const questions = String(
                        new FormData(e.currentTarget).get("questions"),
                      )
                        .split("\n")
                        .map((q) => q.trim())
                        .filter(Boolean);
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
                      Reserve 1–20 private test questions before creating
                      examples. Use one question per line. The original
                      benchmark is excluded separately.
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
              {!state.runs.length && (
                <p className="panel">
                  No runs yet. Configure a run after approving examples.
                </p>
              )}
              {state.runs.map((run) => (
                <Version key={run.id} run={run} mutate={mutate} />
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
        <small>TRAINING PLAN</small>
        <h2>{count * epochs} updates</h2>
        <p>
          {count} approved examples × {epochs} epochs
        </p>
        <div className="row">
          Maximum sequence <b>1,024 tokens</b>
        </div>
        <div className="row">
          Planned spend <b>Free tier only</b>
        </div>
        <p>
          Duration depends on the assigned GPU and sequence lengths. Stop if a
          free GPU is unavailable.
        </p>
      </aside>
    </form>
  );
}

function Version({ run, mutate }: { run: Run; mutate: Mutate }) {
  const base = "/runs/" + run.id + "/",
    cfg = run.settings;
  const loss = run.report?.losses || [];
  const max = Math.max(...loss, 0.001);
  return (
    <section className="panel mb-4">
      <header>
        <h3>
          Version {run.version} · {cfg.preset}
        </h3>
        <span className="badge">{run.status}</span>
      </header>
      <p>
        {cfg.provider === "colab" ? "Colab" : "Kaggle"} · {cfg.examples}{" "}
        {cfg.examples === 1 ? "example" : "examples"} · {cfg.steps} planned{" "}
        {cfg.steps === 1 ? "update" : "updates"} ·{" "}
        {new Date(run.created_at).toLocaleString()}
      </p>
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
          {run.status === "candidate" && (
            <button
              className="secondary mt-4"
              onClick={() => {
                if (confirm("Retire this candidate?"))
                  mutate(base + "retire", {}, "Candidate retired.");
              }}
            >
              Retire candidate
            </button>
          )}
        </>
      )}
    </section>
  );
}
