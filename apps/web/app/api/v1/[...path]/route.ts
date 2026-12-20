import { NextResponse } from "next/server";

const API = process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function handler(req: Request, { params }: { params: { path: string[] } }) {
  const path = params.path.map(encodeURIComponent).join("/");
  const search = new URL(req.url).search;           // forward query strings verbatim
  const body = req.method === "GET" || req.method === "HEAD" ? undefined : await req.text();
  try {
    const upstream = await fetch(`${API}/api/v1/${path}${search}`, {
      method: req.method,
      headers: { "Content-Type": "application/json" },
      body,
      cache: "no-store",
    });
    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: { "Content-Type": upstream.headers.get("content-type") || "application/json" },
    });
  } catch {
    return NextResponse.json({ error: "API unavailable", detail: `Could not reach ${API}` }, { status: 502 });
  }
}

export const dynamic = "force-dynamic";
export { handler as GET, handler as POST, handler as PUT, handler as PATCH, handler as DELETE };
