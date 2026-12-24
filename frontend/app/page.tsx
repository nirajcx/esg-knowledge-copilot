"use client";
import { useState, useEffect, useRef } from "react";
import {
  ArrowRight,
  BookOpen,
  Eye,
  EyeOff,
  Files,
  LayoutDashboard,
  LockKeyhole,
  LogOut,
  MessageSquareText,
  ShieldCheck,
  UserRound,
  Plus,
  ArrowUpRight,
  RefreshCw,
  Leaf,
  FlaskConical,
} from "lucide-react";
import {
  api,
  problem,
  type Profile,
  type Overview,
  type Dataset,
  type Job,
  type Thread,
} from "./client";
import { Landscape } from "./landscape";
import { Documents } from "./documents";
import { TrainingStudio } from "./studio";
import { Chat } from "./chat";
import { AdminAnalytics } from "./analytics";

function Brand() {
  return (
    <div className="brand">
      <span>
        <Leaf size={23} />
      </span>
      ESG Copilot
    </div>
  );
}
function Login({
  enter,
  initial,
}: {
  enter: () => Promise<void>;
  initial: string;
}) {
  const [show, toggle] = useState(false),
    [error, setError] = useState(initial),
    [pending, set] = useState(false);
  return (
    <main className="login">
      <section className="welcome">
        <Brand />
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            set(true);
            setError("");
            const form = new FormData(e.currentTarget);
            try {
              await api("/api/auth/login", Object.fromEntries(form));
              await enter();
            } catch (err) {
              setError(problem(err));
            } finally {
              set(false);
            }
          }}
        >
          <h1>Welcome back</h1>
          <p>Sign in to your ESG knowledge workspace.</p>
          <label htmlFor="username">Username</label>
          <div className="field">
            <UserRound />
            <input
              id="username"
              autoComplete="username"
              name="username"
              required
              maxLength={80}
              placeholder="Enter your username"
            />
          </div>
          <label htmlFor="password">Password</label>
          <div className="field">
            <LockKeyhole />
            <input
              id="password"
              autoComplete="current-password"
              name="password"
              required
              maxLength={256}
              type={show ? "text" : "password"}
              placeholder="Enter your password"
            />
            <button
              type="button"
              aria-label={show ? "Hide password" : "Show password"}
              onClick={() => toggle(!show)}
            >
              {show ? <EyeOff /> : <Eye />}
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <button className="primary w-full mt-7" disabled={pending}>
            {pending ? "Signing in…" : "Sign in"}
            <ArrowRight size={19} />
          </button>
        </form>
        <small>
          <ShieldCheck size={16} /> Secure access for authorized users
        </small>
      </section>
      <aside>
        <Landscape />
        <div>
          <span className="eyebrow">ESG KNOWLEDGE COPILOT</span>
          <h2>
            Your ESG knowledge,
            <br />
            <i>in one place.</i>
          </h2>
        </div>
      </aside>
    </main>
  );
}

export default function Home() {
  const [user, set] = useState<Profile | null>(),
    [notice, tell] = useState("");
  const events = useRef<BroadcastChannel | null>(null);
  async function enter() {
    set(await api<Profile>("/api/auth/me"));
    tell("");
  }
  useEffect(() => {
    function expire() {
      tell("Session expired. Sign in again.");
      set(null);
    }
    const channel = new BroadcastChannel("esg");
    events.current = channel;
    channel.onmessage = () => window.location.reload();
    window.addEventListener("expired", expire);
    enter().catch((e) => {
      set(null);
      tell(problem(e) === "Please sign in." ? "" : problem(e));
    });
    return () => {
      window.removeEventListener("expired", expire);
      channel.close();
    };
  }, []);
  if (user === undefined)
    return (
      <main className="m-auto p-10">
        <Brand />
      </main>
    );
  return user ? (
    <Workspace
      user={user}
      logout={async () => {
        await api("/api/auth/logout", {});
        set(null);
        tell("");
        location.hash = "";
        events.current?.postMessage("change");
      }}
    />
  ) : (
    <Login
      enter={async () => {
        await enter();
        events.current?.postMessage("change");
      }}
      initial={notice}
    />
  );
}

const nav = [
  ["Dashboard", LayoutDashboard, "dashboard"],
  ["Documents", Files, "documents"],
  ["Copilot", MessageSquareText, "chat"],
  ["Training Studio", FlaskConical, "studio"],
] as const;
function Workspace({
  user,
  logout,
}: {
  user: Profile;
  logout: () => Promise<void>;
}) {
  const [route, go] = useState("dashboard"),
    [info, setInfo] = useState<Overview>(),
    [groups, setGroups] = useState<Dataset[]>([]),
    [recent, threads] = useState<Thread[]>([]),
    [files, jobs] = useState<Job[]>([]),
    [error, warn] = useState(""),
    [revision, refresh] = useState(0);
  const [page, key] = route.split("/");
  useEffect(() => {
    function change() {
      go(location.hash.slice(1) || "dashboard");
      warn("");
    }
    change();
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    let active = true;
    async function load() {
      const [stats, sets] = await Promise.all([
        api<Overview>("/api/overview"),
        api<Dataset[]>("/api/datasets"),
      ]);
      if (!active) return;
      setInfo(stats);
      setGroups(
        sets.sort(
          (a, b) =>
            Number(b.access_group === "staff") -
            Number(a.access_group === "staff"),
        ),
      );
      if (page === "dashboard") {
        const [items, docs] = await Promise.all([
          api<Thread[]>("/api/conversations?limit=5"),
          Promise.all(
            sets.map((d) =>
              api<Job[]>("/api/datasets/" + d.id + "/versions?limit=4"),
            ),
          ),
        ]);
        if (active) {
          threads(items);
          jobs(docs.flat());
        }
      }
    }
    load().catch((e) => {
      if (active) warn(problem(e));
    });
    return () => {
      active = false;
    };
  }, [page, revision]);
  return (
    <div className="shell">
      <aside className="rail">
        <Brand />
        <nav>
          {nav
            .filter(([, , id]) => id !== "studio" || user.role === "admin")
            .map(([label, Icon, id]) => (
              <a
                key={id}
                href={"#" + id}
                aria-current={page === id ? "page" : undefined}
              >
                <Icon size={19} />
                {label}
              </a>
            ))}
        </nav>
        <div className="account">
          <span className="avatar">{user.username[0].toUpperCase()}</span>
          <div className="truncate">
            {user.username}
            <p className="capitalize">{user.role}</p>
          </div>
          <button
            title="Sign out"
            aria-label="Sign out"
            onClick={() => logout().catch((e) => warn(problem(e)))}
          >
            <LogOut size={18} />
          </button>
        </div>
      </aside>
      <main className="work">
        {error && (
          <p role="alert">
            {error}{" "}
            <button
              onClick={() => {
                warn("");
                refresh(revision + 1);
              }}
            >
              Retry
            </button>
          </p>
        )}
        {!info ? (
          !error && "Loading workspace…"
        ) : page === "studio" ? (
          user.role === "admin" ? (
            <TrainingStudio groups={groups} />
          ) : (
            <p>Administrator access required.</p>
          )
        ) : page === "documents" ? (
          <Documents
            groups={groups}
            admin={user.role === "admin"}
            initial={key}
          />
        ) : page === "chat" ? (
          <Chat shared={info.shared} id={key} />
        ) : (
          <>
            <header>
              <h1>Dashboard</h1>
              <button
                className="secondary"
                title="Refresh dashboard"
                onClick={() => refresh(revision + 1)}
              >
                <RefreshCw size={16} />
                Refresh
              </button>
            </header>
            <div className="hero">
              <Landscape />
              <div>
                <h2>Ask your ESG Copilot</h2>
                <p>
                  Explore your documents and check the sources behind each
                  answer.
                </p>
                <a className="primary" href="#chat">
                  <Plus size={18} />
                  New conversation
                </a>
              </div>
            </div>
            <div className="stats">
              {(
                [
                  [Files, "Documents", info.documents, "documents"],
                  [BookOpen, "Ready for chat", info.ready, "documents"],
                  [
                    MessageSquareText,
                    "Conversations",
                    info.conversations,
                    "chat",
                  ],
                ] as const
              ).map(([Icon, name, count, path]) => (
                <a className="panel" href={"#" + path} key={name}>
                  <Icon />
                  <div>
                    <p>{name}</p>
                    <strong>{count}</strong>
                  </div>
                </a>
              ))}
            </div>
            <section className="panel mb-5">
              <h3>Your chat activity</h3>
              <p className="text-sm">
                Saved replies using My organization · personal scope only
              </p>
              {info.replies ? (
                <dl className="grid gap-4 grid-cols-2 lg:grid-cols-5 mt-4">
                  {[
                    ["Replies", info.replies],
                    ["Today", info.questions_today ?? 0],
                    ["Answered", info.answered ?? 0],
                    ["Partial", info.partial ?? 0],
                    ["Not found", info.not_found],
                    ["Refused", info.refused ?? 0],
                    [
                      "With sources",
                      `${info.cited} / ${info.replies}`,
                    ],
                    ["Generator calls", info.generator_calls ?? 0],
                    [
                      "Rated helpful",
                      info.rated
                        ? `${info.helpful} / ${info.rated}`
                        : "No ratings",
                    ],
                    [
                      "Latency (avg / p95)",
                      `${info.average_ms ?? 0} / ${info.p95_ms ?? 0} ms`,
                    ],
                    ["Published models", info.published_models ?? 0],
                    [
                      "Est. cost (unbilled)",
                      `$${(info.estimated_cost_usd ?? 0).toFixed(4)}`,
                    ],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt className="text-sm text-gray-600">{label}</dt>
                      <dd className="font-semibold text-lg">{value}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <a className="inline-block mt-3 font-medium" href="#chat">
                  Ask your first question →
                </a>
              )}
              <small className="block mt-3 text-gray-600">
                Cost is an illustrative planning estimate ($0.41 / 1,000
                requests midpoint from SCALING.md), not billed usage.
              </small>
            </section>
            {user.role === "admin" && (
              <AdminAnalytics refreshKey={revision} />
            )}
            {(info.failed > 0 || info.ready < info.documents) && (
              <a className="block mb-5" href="#documents">
                {info.failed} failed ·{" "}
                {info.documents - info.failed - info.ready} queued or processing
                →
              </a>
            )}
            <div className="grid gap-5 xl:grid-cols-2">
              <section className="panel">
                <header>
                  <h3>Latest versions</h3>
                  <a href="#documents">View all</a>
                </header>
                {files.map((f) => (
                  <a
                    key={f.id}
                    className="row"
                    href={"#documents/" + f.dataset_id}
                  >
                    <Files />
                    <span className="truncate flex-1">
                      {f.filename}
                      <small>
                        {groups.find((g) => g.id === f.dataset_id)?.name} · v
                        {f.version}
                      </small>
                    </span>
                    <small className={"badge " + f.status}>{f.status}</small>
                  </a>
                ))}
                {!files.length && (
                  <p>
                    No documents yet.{" "}
                    {user.role === "admin" && (
                      <a href="#documents">Upload a file</a>
                    )}
                  </p>
                )}
              </section>
              <section className="panel">
                <header>
                  <h3>Recent conversations</h3>
                  <a href="#chat">View all</a>
                </header>
                {recent.map((t) => (
                  <a className="row" key={t.id} href={"#chat/" + t.id}>
                    <MessageSquareText />
                    <span className="truncate flex-1">
                      {t.title}
                      <small>
                        {t.turn_count} {t.turn_count === 1 ? "turn" : "turns"}
                      </small>
                    </span>
                    <ArrowUpRight />
                  </a>
                ))}
                {!recent.length && <p>Start a conversation to see it here.</p>}
              </section>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
