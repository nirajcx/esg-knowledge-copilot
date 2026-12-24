"use client";
import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api, problem } from "./client";

type DailyPoint = {
  date: string;
  questions: number;
  active_users: number;
  answered: number;
  partial: number;
  needs_clarification: number;
  refused: number;
  not_found: number;
  generator_calls: number;
  deterministic_calls: number;
};

type AdminAnalyticsData = {
  range: { start_date: string; end_date: string };
  scope: {
    tenant_id: string;
    accessible_datasets: number;
    raw_chat_text_exposed: boolean;
  };
  summary: {
    total_questions: number;
    active_users: number;
    generator_calls: number;
    deterministic_calls: number;
    generator_share_pct: number;
    median_latency_ms: number | null;
    p95_latency_ms: number | null;
    unresolved_feedback: number;
    ingestion_failures: number;
    training_runs: number;
  };
  status_distribution: Record<string, number>;
  serving_mode_distribution: Record<string, number>;
  daily_trends: DailyPoint[];
  feedback: {
    by_rating: Record<string, number>;
    by_category: Record<string, number>;
    by_status: Record<string, number>;
    unresolved_total: number;
  };
  ingestion: {
    counts: Record<string, number>;
    failures_total: number;
    failures_limit: number;
    failures_offset: number;
    failures: {
      id: string;
      dataset_name: string | null;
      filename: string;
      version: number;
      attempts: number;
      error: string | null;
      created_at: string | null;
    }[];
  };
  training: {
    counts: Record<string, number>;
    total: number;
    total_reported_seconds: number;
    total_checkpoints: number;
    total_failures: number;
    recovered_runs: number;
    limit: number;
    offset: number;
    items: {
      id: string;
      dataset_name: string | null;
      version: number;
      status: string;
      provider: string | null;
      preset: string | null;
      parent_adapter_id: string;
      handoff_state: string;
      last_step: number;
      planned_steps: number;
      progress_pct: number;
      checkpoints_recorded: number;
      resumed_from_step: number | null;
      last_failure_reason: string | null;
      reported_seconds: number | null;
      created_at: string | null;
    }[];
  };
  resources: {
    estimated_serving_cost_usd: number;
    cost_per_1k_requests_midpoint_usd: number;
    training_gpu_seconds_reported: number;
    training_cost_label: string;
    assumptions: string[];
  };
};

function isoDateDaysAgo(daysAgo: number): string {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() - daysAgo);
  return d.toISOString().slice(0, 10);
}

const STATUS_LABELS: [string, string][] = [
  ["answered", "Answered"],
  ["partial", "Partial"],
  ["needs_clarification", "Clarification"],
  ["refused", "Refused"],
  ["not_found", "Not found"],
];

export function AdminAnalytics({ refreshKey }: { refreshKey: number }) {
  const [startDate, setStartDate] = useState(() => isoDateDaysAgo(29));
  const [endDate, setEndDate] = useState(() => isoDateDaysAgo(0));
  const [applied, setApplied] = useState(() => ({
    start: isoDateDaysAgo(29),
    end: isoDateDaysAgo(0),
  }));
  const [trainOffset, setTrainOffset] = useState(0);
  const [failOffset, setFailOffset] = useState(0);
  const [data, setData] = useState<AdminAnalyticsData | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const pageSize = 5;

  async function load() {
    setBusy(true);
    setErr("");
    try {
      const qs = new URLSearchParams({
        start_date: applied.start,
        end_date: applied.end,
        training_limit: String(pageSize),
        training_offset: String(trainOffset),
        failures_limit: String(pageSize),
        failures_offset: String(failOffset),
      });
      setData(await api<AdminAnalyticsData>(`/api/analytics/admin?${qs.toString()}`));
    } catch (e) {
      setErr(problem(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    load();
  }, [applied.start, applied.end, trainOffset, failOffset, refreshKey]);

  function presetDays(days: number) {
    const start = isoDateDaysAgo(days - 1);
    const end = isoDateDaysAgo(0);
    setStartDate(start);
    setEndDate(end);
    setTrainOffset(0);
    setFailOffset(0);
    setApplied({ start, end });
  }

  const maxDaily = Math.max(
    ...(data?.daily_trends.map((d) => d.questions) || [0]),
    1,
  );
  const totalQ = data?.summary.total_questions || 0;
  const statusTotal = Math.max(totalQ, 1);

  return (
    <section className="panel mb-5" aria-label="Organization analytics">
      <header className="flex-wrap gap-3">
        <div>
          <h3>Organization analytics</h3>
          <p className="text-sm">
            Tenant-wide aggregate metrics · no raw chat text exposed
          </p>
        </div>
        <div className="flex flex-wrap gap-2 items-center">
          {[7, 30, 90].map((days) => (
            <button
              key={days}
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() => presetDays(days)}
            >
              {days}d
            </button>
          ))}
          <button
            type="button"
            className="secondary"
            disabled={busy}
            onClick={load}
            aria-label="Refresh organization analytics"
          >
            <RefreshCw size={15} />
          </button>
        </div>
      </header>
      <form
        className="flex flex-wrap gap-3 items-end mt-3 mb-4"
        onSubmit={(e) => {
          e.preventDefault();
          setTrainOffset(0);
          setFailOffset(0);
          setApplied({ start: startDate, end: endDate });
        }}
      >
        <label>
          Start date
          <input
            className="field"
            type="date"
            required
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
        </label>
        <label>
          End date
          <input
            className="field"
            type="date"
            required
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
          />
        </label>
        <button className="secondary" disabled={busy}>
          Apply range
        </button>
      </form>
      {err && <p role="alert">{err}</p>}
      {busy && !data && <p role="status">Loading analytics…</p>}
      {data && (
        <>
          <dl className="grid gap-4 grid-cols-2 md:grid-cols-4 mt-2">
            <div>
              <dt className="text-sm text-gray-600">Questions</dt>
              <dd className="font-semibold text-lg">
                {data.summary.total_questions}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-gray-600">Active users</dt>
              <dd className="font-semibold text-lg">
                {data.summary.active_users}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-gray-600">
                Generator vs deterministic
              </dt>
              <dd className="font-semibold text-lg">
                {data.summary.generator_calls} /{" "}
                {data.summary.deterministic_calls}
              </dd>
              <small>{data.summary.generator_share_pct}% generator</small>
            </div>
            <div>
              <dt className="text-sm text-gray-600">Latency (median / p95)</dt>
              <dd className="font-semibold text-lg">
                {data.summary.median_latency_ms != null
                  ? `${data.summary.median_latency_ms} / ${data.summary.p95_latency_ms} ms`
                  : "No data"}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-gray-600">Unresolved feedback</dt>
              <dd className="font-semibold text-lg">
                {data.summary.unresolved_feedback}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-gray-600">Ingestion failures</dt>
              <dd className="font-semibold text-lg">
                {data.summary.ingestion_failures}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-gray-600">Training runs</dt>
              <dd className="font-semibold text-lg">
                {data.summary.training_runs}
              </dd>
              <small>
                {data.training.recovered_runs} recovered ·{" "}
                {data.training.total_failures} interruptions
              </small>
            </div>
            <div>
              <dt className="text-sm text-gray-600">Est. serving cost</dt>
              <dd className="font-semibold text-lg">
                ${data.resources.estimated_serving_cost_usd.toFixed(4)}
              </dd>
              <small>Illustrative (unbilled)</small>
            </div>
          </dl>

          <div className="grid gap-5 lg:grid-cols-2 mt-6">
            <div>
              <h4 className="mb-2">Daily usage trend</h4>
              {data.daily_trends.length === 0 ? (
                <p className="text-sm text-gray-600">
                  No chat activity recorded in {data.range.start_date} to{" "}
                  {data.range.end_date}.
                </p>
              ) : (
                <>
                  <svg
                    className="w-full max-w-lg"
                    viewBox={`0 0 ${Math.max(data.daily_trends.length * 28, 180)} 100`}
                    role="img"
                    aria-label="Daily question volume trend"
                  >
                    {data.daily_trends.map((point, idx) => {
                      const barH = Math.max(
                        4,
                        Math.round((point.questions / maxDaily) * 72),
                      );
                      const x = idx * 28 + 6;
                      return (
                        <g key={point.date}>
                          <rect
                            x={x}
                            y={82 - barH}
                            width={18}
                            height={barH}
                            rx={3}
                            fill="#15634e"
                          >
                            <title>
                              {point.date}: {point.questions} questions,{" "}
                              {point.active_users} users
                            </title>
                          </rect>
                        </g>
                      );
                    })}
                    <line
                      x1="0"
                      y1="84"
                      x2={Math.max(data.daily_trends.length * 28, 180)}
                      y2="84"
                      stroke="#d1d5db"
                    />
                  </svg>
                  <details className="mt-1">
                    <summary>Daily table ({data.daily_trends.length})</summary>
                    {data.daily_trends.map((d) => (
                      <small key={d.date} className="block">
                        {d.date} · {d.questions} questions · {d.active_users}{" "}
                        users · gen {d.generator_calls} / det{" "}
                        {d.deterministic_calls}
                      </small>
                    ))}
                  </details>
                </>
              )}
            </div>

            <div>
              <h4 className="mb-2">Answer outcome distribution</h4>
              {totalQ === 0 ? (
                <p className="text-sm text-gray-600">
                  No replies yet in this date range.
                </p>
              ) : (
                <div className="flex flex-col gap-2">
                  {STATUS_LABELS.map(([key, label]) => {
                    const count = data.status_distribution[key] || 0;
                    const pct = Math.round((100 * count) / statusTotal);
                    return (
                      <div key={key}>
                        <div className="flex justify-between text-sm">
                          <span>{label}</span>
                          <b>
                            {count} ({pct}%)
                          </b>
                        </div>
                        <progress max={statusTotal} value={count} />
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-2 mt-6">
            <div>
              <h4 className="mb-2">Feedback distribution</h4>
              {data.feedback.by_rating.up + data.feedback.by_rating.down ===
              0 ? (
                <p className="text-sm text-gray-600">
                  No feedback submitted in this date range.
                </p>
              ) : (
                <>
                  <small className="block mb-2">
                    Up: {data.feedback.by_rating.up} · Down:{" "}
                    {data.feedback.by_rating.down} · Pending:{" "}
                    {data.feedback.by_status.pending} · Converted:{" "}
                    {data.feedback.by_status.converted} · Dismissed:{" "}
                    {data.feedback.by_status.dismissed} · Rejected unsafe:{" "}
                    {data.feedback.by_status.rejected_unsafe}
                  </small>
                  {Object.entries(data.feedback.by_category).map(
                    ([cat, count]) => (
                      <div className="row" key={cat}>
                        <span>{cat.replaceAll("_", " ")}</span>
                        <b>{count}</b>
                      </div>
                    ),
                  )}
                </>
              )}
            </div>

            <div>
              <h4 className="mb-2">Document ingestion failures</h4>
              <small className="block mb-2">
                Ready: {data.ingestion.counts.ready || 0} · Queued/processing:{" "}
                {(data.ingestion.counts.queued || 0) +
                  (data.ingestion.counts.processing || 0)}{" "}
                · Failed: {data.ingestion.counts.failed || 0} · Deleted:{" "}
                {data.ingestion.counts.deleted || 0}
              </small>
              {data.ingestion.failures.length === 0 ? (
                <p className="text-sm text-gray-600">
                  No ingestion failures in this date range.
                </p>
              ) : (
                <>
                  {data.ingestion.failures.map((f) => (
                    <div className="row" key={f.id}>
                      <span className="truncate flex-1">
                        {f.filename} (v{f.version})
                        <small>
                          {f.dataset_name} · attempts {f.attempts}
                          {f.error ? ` · ${f.error}` : ""}
                        </small>
                      </span>
                      <span className="badge failed">failed</span>
                    </div>
                  ))}
                  <div className="flex gap-2 mt-2">
                    <button
                      type="button"
                      className="secondary"
                      disabled={failOffset === 0 || busy}
                      onClick={() =>
                        setFailOffset(Math.max(0, failOffset - pageSize))
                      }
                    >
                      Prev
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      disabled={
                        failOffset + pageSize >= data.ingestion.failures_total ||
                        busy
                      }
                      onClick={() => setFailOffset(failOffset + pageSize)}
                    >
                      Next
                    </button>
                  </div>
                </>
              )}
            </div>
          </div>

          <div className="mt-6">
            <h4 className="mb-2">
              Training jobs, failures &amp; recovery history
            </h4>
            <small className="block mb-2">
              Total reported GPU time:{" "}
              {data.training.total_reported_seconds.toFixed(1)} s · Checkpoints:{" "}
              {data.training.total_checkpoints} · Interruptions:{" "}
              {data.training.total_failures} · Recovered runs:{" "}
              {data.training.recovered_runs}
            </small>
            {data.training.items.length === 0 ? (
              <p className="text-sm text-gray-600">
                No training runs created in this date range.
              </p>
            ) : (
              <>
                {data.training.items.map((r) => (
                  <div className="row" key={r.id}>
                    <span className="truncate flex-1">
                      {r.dataset_name} · v{r.version} ({r.preset || "manual"}) ·
                      parent {r.parent_adapter_id}
                      <small>
                        {r.last_step}/{r.planned_steps} updates ({r.progress_pct}
                        %) · checkpoints {r.checkpoints_recorded}
                        {r.resumed_from_step
                          ? ` · resumed step ${r.resumed_from_step}`
                          : ""}
                        {r.last_failure_reason
                          ? ` · ${r.last_failure_reason}`
                          : ""}
                      </small>
                    </span>
                    <span
                      className={
                        "badge " +
                        (r.status === "published"
                          ? "ready"
                          : r.handoff_state === "failed_manual" ||
                              r.status === "cancelled" ||
                              r.status === "retired"
                            ? "failed"
                            : "")
                      }
                    >
                      {r.handoff_state.replaceAll("_", " ")}
                    </span>
                  </div>
                ))}
                <div className="flex gap-2 mt-2">
                  <button
                    type="button"
                    className="secondary"
                    disabled={trainOffset === 0 || busy}
                    onClick={() =>
                      setTrainOffset(Math.max(0, trainOffset - pageSize))
                    }
                  >
                    Prev
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    disabled={
                      trainOffset + pageSize >= data.training.total || busy
                    }
                    onClick={() => setTrainOffset(trainOffset + pageSize)}
                  >
                    Next
                  </button>
                </div>
              </>
            )}
          </div>

          <details className="mt-5">
            <summary>Resource &amp; cost estimate assumptions</summary>
            <small className="block">
              Training tier: {data.resources.training_cost_label}
            </small>
            {data.resources.assumptions.map((line, i) => (
              <small key={i} className="block">
                {line}
              </small>
            ))}
          </details>
        </>
      )}
    </section>
  );
}
