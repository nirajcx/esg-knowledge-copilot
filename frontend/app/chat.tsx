import { useEffect, useState, useRef } from "react";
import {
  Plus,
  ArrowUp,
  ThumbsUp,
  ThumbsDown,
  Trash2,
  Sparkles,
  MessageSquareText,
} from "lucide-react";
import {
  api,
  problem,
  type Thread,
  type Turn,
  type Answer,
  type ModelOption,
} from "./client";
import { Sources } from "./documents";

const path = "/api/conversations";
const FEEDBACK_CATEGORIES = [
  ["inaccurate_answer", "Inaccurate answer"],
  ["missing_information", "Missing information"],
  ["incorrect_citation", "Incorrect citation"],
  ["incomplete_answer", "Incomplete answer"],
  ["unsafe_response", "Unsafe response"],
] as const;

function FeedbackControl({
  turn,
  onSaved,
  onError,
}: {
  turn: Turn;
  onSaved: (fb: NonNullable<Turn["feedback"]>) => void;
  onError: (msg: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState(
    turn.feedback?.category || "inaccurate_answer",
  );
  const [reason, setReason] = useState(turn.feedback?.reason || "");
  const [correction, setCorrection] = useState(turn.feedback?.correction || "");
  const [busy, setBusy] = useState(false);
  const [savedNote, setSavedNote] = useState("");

  async function submit(payload: {
    rating: "up" | "down";
    category?: string;
    reason?: string;
    correction?: string;
  }) {
    setBusy(true);
    setSavedNote("");
    onError("");
    try {
      const res = await api<NonNullable<Turn["feedback"]>>(
        "/api/messages/" + turn.message_id + "/feedback",
        payload,
      );
      onSaved(res);
      if (payload.rating === "down") {
        setOpen(false);
        setSavedNote("Feedback recorded for administrator review.");
      }
    } catch (err) {
      onError(problem(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="my-3">
      <div className="flex flex-wrap gap-3 items-center">
        <button
          aria-label="Helpful"
          aria-pressed={turn.feedback?.rating === "up"}
          disabled={busy}
          onClick={() => {
            setOpen(false);
            submit({ rating: "up" });
          }}
        >
          <ThumbsUp size={16} />
        </button>
        <button
          aria-label="Not helpful"
          aria-pressed={turn.feedback?.rating === "down"}
          disabled={busy}
          onClick={() => setOpen((v) => !v)}
        >
          <ThumbsDown size={16} />
        </button>
        {turn.feedback?.rating === "down" && turn.feedback.category && (
          <small>
            Flagged: {turn.feedback.category.replaceAll("_", " ")}
          </small>
        )}
        {savedNote && <small role="status">{savedNote}</small>}
      </div>
      {open && (
        <form
          className="mt-2 p-3 border border-gray-200 rounded flex flex-col gap-2 max-w-lg"
          onSubmit={(e) => {
            e.preventDefault();
            submit({
              rating: "down",
              category,
              ...(reason.trim() ? { reason: reason.trim() } : {}),
              ...(correction.trim() ? { correction: correction.trim() } : {}),
            });
          }}
        >
          <small>
            Feedback is reviewed by an administrator before any training use. Do
            not include personal data or secrets.
          </small>
          <label>
            Issue category
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              {FEEDBACK_CATEGORIES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Reason (optional)
            <input
              className="field"
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Explain briefly what went wrong"
            />
          </label>
          <label>
            Suggested correction (optional)
            <textarea
              rows={2}
              maxLength={1200}
              value={correction}
              onChange={(e) => setCorrection(e.target.value)}
              placeholder="Provide the corrected wording or missing fact"
            />
          </label>
          <div className="flex gap-2">
            <button className="primary" disabled={busy}>
              Submit feedback
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => setOpen(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

export function Chat({ shared, id }: { shared: boolean; id?: string }) {
  const [list, set] = useState<Thread[]>([]),
    [error, warn] = useState(""),
    [more, next] = useState(false);
  async function load(offset = 0) {
    const rows = await api<Thread[]>(path + "?offset=" + offset);
    set((prev) => (offset ? [...prev, ...rows] : rows));
    next(rows.length === 25);
  }
  const refresh = () => load().catch((e) => warn(problem(e)));
  useEffect(() => {
    refresh();
  }, [id]);
  return (
    <>
      <header>
        <h1>Copilot</h1>
        <a className="primary" href="#chat">
          <Plus size={17} />
          New chat
        </a>
      </header>
      {error && <p role="alert">{error}</p>}
      <div className="chatbox panel">
        <aside>
          <h3>History</h3>
          {!list.length && <p>No saved chats yet.</p>}
          {list.map((t) => (
            <div className="flex items-center gap-2" key={t.id}>
              <a
                className="truncate flex-1"
                aria-current={t.id === id ? "page" : undefined}
                href={"#chat/" + t.id}
              >
                {t.title}
              </a>
              <button
                aria-label={"Delete " + t.title}
                onClick={async () => {
                  if (!confirm("Delete this conversation and its feedback?"))
                    return;
                  try {
                    await api(path + "/" + t.id, undefined, "DELETE");
                    if (id === t.id) location.hash = "chat";
                    refresh();
                  } catch (err) {
                    warn(problem(err));
                  }
                }}
              >
                <Trash2 size={15} />
              </button>
            </div>
          ))}
          {more && (
            <button
              onClick={() => load(list.length).catch((e) => warn(problem(e)))}
            >
              More conversations
            </button>
          )}
        </aside>
        <Conversation
          key={id || "new"}
          shared={shared}
          id={id}
          refresh={refresh}
        />
      </div>
    </>
  );
}

function Conversation({
  id,
  shared,
  refresh,
}: {
  id?: string;
  shared: boolean;
  refresh: () => void;
}) {
  const [turns, set] = useState<Turn[]>([]),
    [busy, wait] = useState(!!id),
    [error, warn] = useState(""),
    [draft, edit] = useState(""),
    [scope, choose] = useState("tenant"),
    [model, chooseModel] = useState("auto"),
    [models, setModels] = useState<ModelOption[]>([]),
    [more, next] = useState(false);
  const [name, rename] = useState("");
  const bottom = useRef<HTMLDivElement>(null),
    current = useRef(id);
  const live = useRef(true);
  async function history(before?: number) {
    const rows = await api<Turn[]>(
      path +
        "/" +
        current.current +
        "/messages" +
        (before ? "?before=" + before : ""),
    );
    set((old) => (before ? [...rows, ...old] : rows));
    if (!before && rows.length) choose(rows.at(-1)!.scope);
    next(!!rows.length && rows[0].position > 1);
  }
  useEffect(() => {
    live.current = true;
    api<ModelOption[]>("/api/models")
      .then((rows) => {
        if (live.current) setModels(rows);
      })
      .catch(() => {
        if (live.current) setModels([]);
      });
    if (id)
      history()
        .catch((e) => warn(problem(e)))
        .finally(() => wait(false));
    return () => {
      live.current = false;
    };
  }, []);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" });
  }, [turns.at(-1)?.message_id, busy]);
  async function send() {
    const question = draft.trim();
    if (!question || busy) return;
    wait(true);
    warn("");
    try {
      if (!current.current) {
        // Do not persist the raw question as a title before the API has checked it.
        const title =
          name.trim() ||
          "Chat · " +
            new Date().toLocaleString("en-GB", {
              day: "numeric",
              month: "short",
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            });
        const thread = await api<Thread>(path, { title });
        current.current = thread.id;
      }
      const reply = await api<
        Answer & { message_id: string; position: number; latency_ms?: number }
      >(path + "/" + current.current + "/messages", { question, scope, model });
      if (!live.current) return;
      set((prev) => [
        ...prev,
        {
          question: reply.status === "refused" ? "[Withheld]" : question,
          response: reply,
          message_id: reply.message_id,
          position: reply.position,
          latency_ms: reply.latency_ms,
          scope,
          feedback: null,
        },
      ]);
      edit("");
      if (!id) location.hash = "chat/" + current.current;
      else refresh();
    } catch (err) {
      warn(problem(err));
    } finally {
      wait(false);
    }
  }
  return (
    <section className="thread">
      <div className="log">
        {more && (
          <button
            className="secondary"
            onClick={() =>
              history(turns[0].position).catch((e) => warn(problem(e)))
            }
          >
            Earlier messages
          </button>
        )}
        {!turns.length && !busy && (
          <div className="empty">
            <Sparkles size={34} />
            <h2>What would you like to know?</h2>
            <p>
              Ask about a policy, a reported figure or an emissions calculation.
            </p>
            {!id && (
              <input
                className="field"
                value={name}
                maxLength={100}
                onChange={(e) => rename(e.target.value)}
                placeholder="Conversation title (optional)"
                aria-label="Conversation title"
              />
            )}
            {[
              "What evidence is required for electricity use?",
              "What does our waste policy cover?",
            ].map((q) => (
              <button key={q} className="secondary" onClick={() => edit(q)}>
                <MessageSquareText size={16} />
                {q}
              </button>
            ))}
          </div>
        )}
        {turns.map((t) => (
          <article key={t.message_id}>
            <div className="bubble">{t.question}</div>
            <small className="capitalize mb-2">
              {t.response.status.replaceAll("_", " ")} · {t.response.mode}
              {t.response.serving_mode &&
                ` · ${t.response.serving_mode.replaceAll("_", " ")}`}
              {t.response.citation_repaired && " · Exact citations restored"}
              {t.response.model_version && ` · ${t.response.model_version}`}
              {t.response.fallback_reason &&
                ` · fallback: ${t.response.fallback_reason.replaceAll("_", " ")}`}
              {t.response.active_adapter &&
                ` · registry ${t.response.active_adapter}`}
            </small>
            <div className="whitespace-pre-wrap">{t.response.answer}</div>
            {t.response.helper_calls.map((helper, i) => (
              <details key={i}>
                <summary>Calculation details</summary>
                <p>{helper.formula}</p>
                {helper.steps.map((step, j) => (
                  <p key={j}>
                    {[
                      step.month,
                      step.normalized_activity,
                      step.input_unit,
                      step.factor,
                      step.factor_unit,
                      step.tonnes_co2e && step.tonnes_co2e + " tCO₂e",
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                ))}
                {helper.value} {helper.unit}
              </details>
            ))}
            <Sources items={t.response.sources} />
            <details className="mt-2">
              <summary className="text-sm text-gray-600 cursor-pointer">
                Answer trace
              </summary>
              <small className="block mt-1 break-all">
                Model: {t.response.model_version || "None (extractive/helper)"} ·
                Serving: {t.response.serving_mode || t.response.mode}
                {t.response.fallback_reason
                  ? ` · Fallback: ${t.response.fallback_reason}`
                  : ""}
                {t.response.request_id
                  ? ` · Request ID: ${t.response.request_id}`
                  : ""}
                {t.latency_ms != null ? ` · Time: ${t.latency_ms} ms` : ""} ·
                Sources: {t.response.sources.length} · Helper calls:{" "}
                {t.response.helper_calls.length}
              </small>
            </details>
            <FeedbackControl
              turn={t}
              onSaved={(fb) =>
                set((old) =>
                  old.map((row) =>
                    row.message_id === t.message_id
                      ? { ...row, feedback: fb }
                      : row,
                  ),
                )
              }
              onError={(msg) => warn(msg)}
            />
          </article>
        ))}
        {busy && (
          <p role="status">
            {draft ? "Checking sources…" : "Loading messages…"}
          </p>
        )}
        <div ref={bottom} />
      </div>
      {error && <p role="alert">{error}</p>}
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <textarea
          aria-label="Ask Copilot"
          placeholder="Ask a question…"
          rows={2}
          value={draft}
          maxLength={800}
          disabled={busy}
          onChange={(e) => edit(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              send();
            }
          }}
        />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <select
              disabled={busy}
              aria-label="Source scope"
              value={scope}
              onChange={(e) => choose(e.target.value)}
            >
              <option value="tenant">Sources: My organization</option>
              {shared && (
                <>
                  <option value="shared">Sources: Shared library</option>
                  <option value="both">Sources: Both libraries</option>
                </>
              )}
            </select>
            <select
              disabled={busy}
              aria-label="Model version"
              value={model}
              onChange={(e) => chooseModel(e.target.value)}
            >
              {!models.length ? (
                <>
                  <option value="auto">Model: Auto</option>
                  <option value="retrieval_only">Model: Retrieval only</option>
                </>
              ) : (
                models.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                    {opt.kind === "tenant_adapter" && !opt.artifact_available
                      ? " (artifact missing)"
                      : opt.kind !== "retrieval_only" &&
                          opt.kind !== "auto" &&
                          !opt.available
                        ? " (offline)"
                        : ""}
                  </option>
                ))
              )}
            </select>
          </div>
          <button
            className="primary"
            aria-label="Send question"
            disabled={busy || !draft.trim()}
          >
            <ArrowUp size={18} />
          </button>
        </div>
      </form>
    </section>
  );
}
