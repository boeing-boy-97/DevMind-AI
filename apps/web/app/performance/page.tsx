"use client";
import { useState } from "react";
import { api } from "../../lib/api";
export default function Page(){
  const [out,setOut]=useState<any>(null);
  return (<div><h1>performance</h1><div className="card"><p>Module wired to API. Use the action below to exercise the backend.</p>
  <button onClick={async()=>setOut(await api.usage())}>Check Usage</button>
  {out && <pre>{JSON.stringify(out,null,2)}</pre>}</div></div>);
}
