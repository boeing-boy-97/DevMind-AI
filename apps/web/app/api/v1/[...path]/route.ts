import { NextResponse } from "next/server";
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
async function handler(req: Request, { params }: { params: { path: string[] } }) {
  const path = params.path.join("/");
  const body = req.method !== "GET" ? await req.text() : undefined;
  try {
    const r = await fetch(`${API}/api/v1/${path}`, { method: req.method, headers: { "Content-Type": "application/json" }, body });
    return new NextResponse(await r.text(), { status: r.status, headers: { "Content-Type": "application/json" } });
  } catch { return NextResponse.json({ error: "API unavailable" }, { status: 502 }); }
}
export { handler as GET, handler as POST, handler as PUT, handler as DELETE };
