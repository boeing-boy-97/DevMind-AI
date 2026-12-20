"use client";
import { useState } from "react";
import { api } from "../../lib/api";
export default function Debugging(){
  const [err,setErr]=useState(""); const [out,setOut]=useState<any>(null);
  return (<div><h1>Debug Center</h1><div className="card"><textarea placeholder="Paste error / stack trace…" value={err} onChange={e=>setErr(e.target.value)} /><button onClick={async()=>setOut(await api.debug(err))} style={{marginTop:8}}>Analyse &amp; Reproduce</button>{out && <pre>{JSON.stringify(out,null,2)}</pre>}</div></div>);
}
