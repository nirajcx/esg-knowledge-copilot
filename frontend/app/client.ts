export type Profile = {
  username: string;
  role: string;
  groups: string[];
  id: string;
};
export type Overview = {
  documents: number;
  ready: number;
  failed: number;
  conversations: number;
  replies: number;
  cited: number;
  not_found: number;
  answered?: number;
  partial?: number;
  refused?: number;
  needs_clarification?: number;
  generator_calls?: number;
  questions_today?: number;
  helpful: number;
  feedback_down?: number;
  rated: number;
  average_ms: number | null;
  p95_ms?: number | null;
  published_models?: number;
  estimated_cost_usd?: number;
  shared: boolean;
};
export type Dataset = { id: string; name: string; access_group: string };
export type Job = {
  id: string;
  dataset_id: string;
  filename: string;
  version: number;
  status: string;
  pages: number;
  passage_count: number;
  warnings: string[];
  error: string | null;
  sha256: string;
};
export type Thread = {
  id: string;
  title: string;
  turn_count: number;
  updated_at: string;
};
export type Source = {
  filename: string;
  page: number | null;
  sheet: string | null;
  row: number | null;
  quote: string;
  open_url: string;
};
export type ModelOption = {
  id: string;
  kind: string;
  label: string;
  available: boolean;
  serving_mode: string;
  model_version?: string;
  artifact_available?: boolean;
  run_id?: string;
  dataset_id?: string;
  dataset_name?: string;
  access_group?: string;
  version?: number;
};
export type Answer = {
  answer: string;
  status: string;
  request_id?: string;
  sources: Source[];
  mode: string;
  serving_mode?: string;
  selected_model?: string | null;
  fallback_reason?: string | null;
  citation_repaired?: boolean;
  model_version?: string | null;
  active_adapter?: string | null;
  helper_calls: {
    formula: string;
    value: string;
    unit: string;
    steps: Record<string, string>[];
  }[];
};
export type Turn = {
  message_id: string;
  question: string;
  response: Answer;
  position: number;
  scope: string;
  latency_ms?: number;
  feedback: {
    rating: string;
    category?: string | null;
    reason?: string | null;
    correction?: string | null;
  } | null;
};
export async function apiResponse(
  path: string,
  data?: unknown,
  method = data ? "POST" : "GET",
): Promise<Response> {
  if (!path.startsWith("/api/")) throw Error("Invalid source path");
  const file = data instanceof FormData;
  const res = await fetch(path, {
    method,
    cache: "no-store",
    headers: {
      "X-ESG-Client": "web",
      ...(!file && data ? { "Content-Type": "application/json" } : {}),
    },
    body: file ? data : data ? JSON.stringify(data) : undefined,
  });
  if (
    res.status === 401 &&
    path !== "/api/auth/login" &&
    path !== "/api/auth/me"
  )
    window.dispatchEvent(new Event("expired"));
  if (res.ok) return res;
  const payload = await res.json().catch(() => null);
  throw Error(
    res.status === 401
      ? path === "/api/auth/login"
        ? "Check your username and password."
        : "Please sign in."
      : payload?.detail || "Request failed. Try again.",
  );
}

export async function api<T>(
  path: string,
  data?: unknown,
  method?: string,
): Promise<T> {
  const res = await apiResponse(path, data, method);
  if (res.status === 204) return undefined as T;
  return res.json();
}
export const problem = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong.";
