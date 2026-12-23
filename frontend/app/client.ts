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
  helpful: number;
  rated: number;
  average_ms: number | null;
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
export type Answer = {
  answer: string;
  status: string;
  sources: Source[];
  mode: string;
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
  feedback: { rating: string } | null;
};
export async function api<T>(
  path: string,
  data?: unknown,
  method = data ? "POST" : "GET",
): Promise<T> {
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
  if (res.status === 204) return undefined as T;
  const payload = await res.json().catch(() => null);
  if (!res.ok)
    throw Error(
      res.status === 401
        ? path === "/api/auth/login"
          ? "Check your username and password."
          : "Please sign in."
        : payload?.detail || "Request failed. Try again.",
    );
  return payload;
}
export const problem = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong.";
