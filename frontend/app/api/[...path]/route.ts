import { NextRequest, NextResponse } from "next/server";

const cookie = "esg_session";
const allowed = {
  GET: /^(studio\/[\w-]+(\/notebook|\/pipeline|\/runs\/[\w-]+\/evaluations\/[\w-]+)?|feedback|analytics\/admin|releases|models|auth\/me|overview|datasets|datasets\/[\w-]+\/versions|jobs\/[\w-]+|shared\/[\w-]+|files\/[\w-]+\/view|conversations(\/[\w-]+\/messages)?)$/,
  POST: /^(studio\/[\w-]+\/(reserve|queue|rollback|examples|split\/preview|generate\/[\w-]+|review\/[\w-]+|pairs\/[\w-]+\/files|runs\/[\w-]+\/(export|cancel|retire|compare|publish|failure|evaluations\/files|evaluations\/[\w-]+\/(grades|cancel)|result\/files))|feedback\/[\w-]+\/(convert|dismiss|reject)|auth\/(login|logout)|datasets\/[\w-]+\/files|conversations(\/[\w-]+\/messages)?|messages\/[\w-]+\/feedback|search)$/,
  DELETE: /^(conversations|files)\/[\w-]+$/,
};
const headers = { "Cache-Control": "private, no-store" };
function fail(status: number, detail: string) {
  return NextResponse.json({ detail }, { status, headers });
}

async function forward(req: NextRequest) {
  const path = req.nextUrl.pathname.slice(5);
  const method = req.method as keyof typeof allowed;
  if (!allowed[method]?.test(path)) return fail(404, "Unknown endpoint");
  if (
    method !== "GET" &&
    (req.headers.get("x-esg-client") !== "web" ||
      req.headers.get("origin") !== "http://" + req.headers.get("host"))
  )
    return fail(403, "Invalid request origin");
  if (path === "auth/logout") {
    const response = new NextResponse(null, { status: 204, headers });
    response.cookies.delete(cookie);
    return response;
  }
  const login = path === "auth/login";
  const token = req.cookies.get(cookie)?.value;
  if (!login && !token) return fail(401, "Please sign in");
  const upstream = new Headers();
  if (!login) upstream.set("Authorization", "Bearer " + token);
  let body;
  if (method === "POST") {
    const size = Number(req.headers.get("content-length"));
    if (
      !size ||
      size >
        (path.endsWith("/grades")
          ? 128 * 1024
          : path.endsWith("/evaluations/files")
            ? 256 * 1024 + 16384
            : path.endsWith("/files")
              ? 12 * 1024 * 1024 + 16384
              : 8192)
    )
      return fail(413, "Check the request size");
    upstream.set(
      "Content-Type",
      req.headers.get("content-type") || "application/json",
    );
    body = await req.arrayBuffer();
  }
  try {
    const result = await fetch(
      "http://127.0.0.1:8000/api/" + path + req.nextUrl.search,
      { method, headers: upstream, body, cache: "no-store", redirect: "error" },
    );
    if (login && result.ok) {
      const data = await result.json();
      const response = NextResponse.json({ ok: true }, { headers });
      response.cookies.set(cookie, data.access_token, {
        httpOnly: true,
        sameSite: "strict",
        path: "/",
        maxAge: data.expires_in,
      });
      return response;
    }
    return new NextResponse(result.body, {
      status: result.status,
      headers: { ...headers, "Content-Type": "application/json" },
    });
  } catch {
    return fail(502, "Backend unavailable. Start the local API and try again.");
  }
}
export { forward as GET, forward as POST, forward as DELETE };
