import { NextResponse } from "next/server";
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export async function GET(){ try{ const r = await fetch(`${API}/api/v1/projects`); return NextResponse.json(await r.json()); }catch{ return NextResponse.json([]); } }
export async function POST(req: Request){ const b = await req.json(); try{ const r = await fetch(`${API}/api/v1/projects`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}); return NextResponse.json(await r.json()); }catch{ return NextResponse.json({name:b.name,status:"created (offline)"}); } }
