import { NextResponse } from "next/server";

const API = process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function handler(req: Request, { params }: { params: { path: string[] } }) {
  const path = params.path.map(encodeURIComponent).join("/");
  const search = new URL(req.url).search;
  const body = req.method === "GET" || req.method === "HEAD" ? undefined : await req.text();

  let upstream: Response;
  try {
    upstream = await fetch(`${API}/api/v1/${path}${search}`, {
      method: req.method,
      headers: { "Content-Type": "application/json", Accept: req.headers.get("accept") || "*/*" },
      body,
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ error: "API unavailable", detail: `Could not reach ${API}` }, { status: 502 });
  }

  const contentType = upstream.headers.get("content-type") || "application/json";

  // Server-sent events must stream through untouched (no buffering, no re-encoding).
  if (contentType.includes("text/event-stream") && upstream.body) {
    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
        "X-Accel-Buffering": "no",
      },
    });
  }

  const text = await upstream.text();
  // Forward the headers the browser actually needs to react: throttling hints,
  // request ids and CORS visibility for the fetch layer.
  const forwarded: Record<string, string> = { "Content-Type": contentType };
  for (const name of ["retry-after", "x-ratelimit-limit", "x-ratelimit-remaining",
                      "x-ratelimit-reset", "x-ratelimit-rule", "x-vault",
                      "x-stream-limit", "www-authenticate"]) {
    const value = upstream.headers.get(name);
    if (value) forwarded[name] = value;
  }
  return new NextResponse(text, { status: upstream.status, headers: forwarded });
}

export const dynamic = "force-dynamic";
export const runtime = "nodejs";
export { handler as GET, handler as POST, handler as PUT, handler as PATCH, handler as DELETE };
