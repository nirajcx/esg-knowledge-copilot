import { useState, useEffect, useRef } from "react";
import {
  Upload,
  FileText,
  Search,
  Trash2,
  X,
  RefreshCw,
  ChevronRight,
} from "lucide-react";
import { api, problem, type Job, type Dataset, type Source } from "./client";

export function Sources({ items }: { items: Source[] }) {
  const [view, set] = useState<{ title: string; text: string }>();
  const modal = useRef<HTMLDialogElement>(null);
  async function open(s: Source) {
    set({ title: s.filename, text: "Opening source…" });
    modal.current?.showModal();
    try {
      const data = await api<{ text: string }[] | Source>(s.open_url);
      set({
        title: s.filename,
        text: Array.isArray(data)
          ? data.map((p) => p.text).join("\n\n")
          : data.quote,
      });
    } catch (e) {
      set({ title: s.filename, text: problem(e) });
    }
  }
  return (
    <>
      {items.map((s, i) => (
        <button key={i} className="source" onClick={() => open(s)}>
          <span className="font-semibold">
            [S{i + 1}] {s.filename}
          </span>{" "}
          · {s.page ? "Page " + s.page : s.sheet + " · Row " + s.row}
          <span className="line-clamp-2">{s.quote}</span>
        </button>
      ))}
      <dialog ref={modal}>
        <header>
          <h3>{view?.title}</h3>
          <button
            aria-label="Close source"
            onClick={() => modal.current?.close()}
          >
            <X />
          </button>
        </header>
        <div className="whitespace-pre-wrap">{view?.text}</div>
      </dialog>
    </>
  );
}

export function Documents({
  groups,
  admin,
  initial,
}: {
  groups: Dataset[];
  admin: boolean;
  initial?: string;
}) {
  const [chosen, choose] = useState(initial),
    [matches, found] = useState<Source[]>(),
    [error, warn] = useState("");
  const group = groups.find((g) => g.id === chosen) ?? groups[0];
  if (!group) return <p>No accessible datasets.</p>;
  return (
    <>
      <header>
        <h1>Documents</h1>
      </header>
      <form
        className="field mb-5"
        onSubmit={async (e) => {
          e.preventDefault();
          warn("");
          found(undefined);
          const question = new FormData(e.currentTarget).get("query");
          try {
            found(await api<Source[]>("/api/search", { question }));
          } catch (err) {
            warn(problem(err));
          }
        }}
      >
        <Search />
        <input
          name="query"
          type="search"
          required
          maxLength={800}
          placeholder="Search across accessible documents"
          aria-label="Search documents"
          onChange={() => found(undefined)}
        />
        <button>Search</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {matches && (
        <section className="panel mb-5">
          <header>
            <h3>{matches.length} search results</h3>
            <button aria-label="Clear results" onClick={() => found(undefined)}>
              <X />
            </button>
          </header>
          <Sources items={matches} />
        </section>
      )}
      <div className="tabs">
        {groups.map((g) => (
          <button
            key={g.id}
            aria-pressed={group === g}
            onClick={() => choose(g.id)}
          >
            {g.name}
          </button>
        ))}
      </div>
      <Library key={group.id} group={group} admin={admin} />
    </>
  );
}

function Library({ group, admin }: { group: Dataset; admin: boolean }) {
  const [files, set] = useState<Job[]>([]),
    [busy, wait] = useState(false),
    [error, warn] = useState(""),
    [notice, tell] = useState(""),
    [more, next] = useState(false),
    [rev, reload] = useState(0);
  const [preview, show] = useState<{ version: number; text: string }[]>([]),
    [selected, select] = useState<Job>();
  const dialog = useRef<HTMLDialogElement>(null);
  const generation = useRef(0);
  const alternatives = files.filter(
    (f) =>
      f.status === "ready" &&
      f.filename === selected?.filename &&
      f.id !== selected?.id,
  );
  function resetPreview() {
    generation.current++;
    show([]);
  }
  const base = "/api/datasets/" + group.id;
  async function load(before?: number) {
    const list = await api<Job[]>(
      base + "/versions" + (before ? "?before=" + before : ""),
    );
    set((old) => (before ? [...old, ...list] : list));
    next(list.length === 25);
  }
  useEffect(() => {
    load().catch((e) => warn(problem(e)));
  }, [rev]);
  useEffect(() => {
    const pending = files.filter((f) =>
      ["queued", "processing"].includes(f.status),
    );
    if (!pending.length) return;
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const fresh = await Promise.all(
          pending.map((f) => api<Job>("/api/jobs/" + f.id)),
        );
        if (active)
          set((prev) => prev.map((f) => fresh.find((j) => j.id === f.id) ?? f));
      } catch (err) {
        if (active) warn(problem(err));
      }
    }, 2500);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [files]);
  async function upload(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      data = new FormData(form);
    warn("");
    tell("");
    if ((data.get("file") as File).size > 12 * 1024 * 1024) {
      warn("Select a file up to 12 MiB.");
      return;
    }
    wait(true);
    try {
      const job = await api<Job>(base + "/files", data);
      tell(
        job.status === "deleted"
          ? "Identical bytes belong to a deleted version. The source remains deleted."
          : "Saved as " +
              job.filename +
              " · version " +
              job.version +
              ". Identical files reuse the existing version.",
      );
      form.reset();
      reload((n) => n + 1);
    } catch (err) {
      warn(problem(err));
    } finally {
      wait(false);
    }
  }
  return (
    <>
      {admin ? (
        <form className="upload panel" onSubmit={upload}>
          <div>
            <h3>Upload to {group.name}</h3>
            <p>
              Visible to the {group.access_group} group · PDF, DOCX, XLSX, CSV,
              TXT or MD · 12 MiB max
            </p>
          </div>
          <input
            type="file"
            name="file"
            aria-label="Choose file"
            required
            accept=".pdf,.docx,.xlsx,.csv,.txt,.md"
          />
          <button disabled={busy} className="primary">
            <Upload size={17} />
            {busy ? "Uploading…" : "Upload"}
          </button>
        </form>
      ) : (
        <p className="mb-4">
          Read-only access · Contact an administrator to add documents.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      <section className="panel">
        <header>
          <h3>Version history</h3>
          <button
            title="Refresh versions"
            onClick={() => {
              warn("");
              reload(rev + 1);
            }}
          >
            <RefreshCw size={17} />
          </button>
        </header>
        {!files.length && <p>No versions to display.</p>}
        {files.map((f) => (
          <button
            key={f.id}
            className="row text-left w-full"
            onClick={() => {
              select(f);
              resetPreview();
              dialog.current?.showModal();
            }}
          >
            <FileText />
            <span className="flex-1 truncate">
              {f.filename}
              <small>
                v{f.version} · {f.passage_count}{" "}
                {f.passage_count === 1 ? "passage" : "passages"}
              </small>
            </span>
            <span className={"badge " + f.status}>{f.status}</span>
            <ChevronRight />
          </button>
        ))}
        {more && (
          <button
            className="secondary"
            onClick={() =>
              load(files.at(-1)?.version).catch((e) => warn(problem(e)))
            }
          >
            Older versions
          </button>
        )}
      </section>
      <dialog ref={dialog}>
        <header>
          <h3>{selected?.filename}</h3>
          <button
            aria-label="Close details"
            onClick={() => dialog.current?.close()}
          >
            <X />
          </button>
        </header>
        {selected && (
          <>
            <p>
              Version {selected.version} · {selected.status} ·{" "}
              {selected.passage_count}{" "}
              {selected.passage_count === 1 ? "passage" : "passages"}
            </p>
            <small>SHA-256 {selected.sha256}</small>
            {selected.error && <p role="alert">{selected.error}</p>}
            {selected.warnings.map((w, i) => (
              <p key={i}>{w}</p>
            ))}
            {admin && selected.status !== "deleted" && (
              <div className="my-3">
                <button
                  className="secondary text-red-800"
                  onClick={async () => {
                    if (
                      !confirm(
                        `Delete ${selected.filename} v${selected.version}? Passages will disappear from search/chat and dependent model versions will be auto-retired or cancelled.`,
                      )
                    )
                      return;
                    try {
                      const res = await api<{
                        retired_runs: string[];
                        cancelled_runs: string[];
                        unlinked_release: boolean;
                      }>(
                        "/api/files/" +
                          selected.id +
                          "?reason=Removed%20by%20administrator",
                        undefined,
                        "DELETE",
                      );
                      dialog.current?.close();
                      tell(
                        `Deleted v${selected.version}. Retired ${res.retired_runs.length} run(s), cancelled ${res.cancelled_runs.length} run(s)` +
                          (res.unlinked_release
                            ? ", and cleared the active release."
                            : "."),
                      );
                      reload((n) => n + 1);
                    } catch (err) {
                      warn(problem(err));
                    }
                  }}
                >
                  <Trash2 size={15} />
                  Delete version
                </button>
              </div>
            )}
            {selected.status === "ready" && (
              <form
                key={selected.id}
                onChange={resetPreview}
                className="flex flex-wrap items-center gap-2 my-5"
                onSubmit={async (e) => {
                  e.preventDefault();
                  const data = new FormData(e.currentTarget),
                    q = new URLSearchParams();
                  const sheet = String(data.get("sheet") || "");
                  if (sheet) q.set("sheet", sheet);
                  q.set(sheet ? "row" : "page", String(data.get("location")));
                  const other = alternatives.find(
                    (f) => f.id === data.get("compare"),
                  );
                  const request = ++generation.current;
                  const results = await Promise.all(
                    (other ? [selected, other] : [selected]).map(async (f) => {
                      try {
                        const passages = await api<{ text: string }[]>(
                          "/api/files/" + f.id + "/view?" + q,
                        );
                        return {
                          version: f.version,
                          text: passages.map((p) => p.text).join("\n\n"),
                        };
                      } catch (err) {
                        return { version: f.version, text: problem(err) };
                      }
                    }),
                  );
                  if (request === generation.current) show(results);
                }}
              >
                {/\.(csv|xlsx)$/i.test(selected.filename) && (
                  <input
                    className="field"
                    name="sheet"
                    defaultValue={
                      /\.csv$/i.test(selected.filename) ? "CSV" : ""
                    }
                    required
                    placeholder="Sheet name"
                    aria-label="Sheet name"
                  />
                )}
                <label>
                  {/\.(csv|xlsx)$/i.test(selected.filename) ? "Row" : "Page"}{" "}
                  <input
                    className="field max-w-24"
                    name="location"
                    type="number"
                    required
                    min="1"
                    defaultValue={
                      /\.(csv|xlsx)$/i.test(selected.filename) ? 2 : 1
                    }
                  />
                </label>
                {alternatives.length > 0 && (
                  <label>
                    Compare with
                    <select className="field" name="compare">
                      <option value="">No comparison</option>
                      {alternatives.map((f) => (
                        <option key={f.id} value={f.id}>
                          Version {f.version}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <button className="secondary">View text</button>
              </form>
            )}
            <div
              className={
                "grid gap-4 " + (preview.length === 2 ? "sm:grid-cols-2" : "")
              }
            >
              {preview.map((p) => (
                <section key={p.version} className="min-w-0">
                  <b>Version {p.version}</b>
                  <div className="whitespace-pre-wrap">{p.text}</div>
                </section>
              ))}
            </div>
          </>
        )}
      </dialog>
    </>
  );
}
