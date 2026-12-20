"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
export default function Testing(){
  const [projects,setProjects]=useState<any[]>([]); const [pid,setPid]=useState(""); const [out,setOut]=useState<any>(null);
  useEffect(()=>{ api.projects().then(p=>{setProjects(p); if(p[0]) setPid(p[0].id);}).catch(()=>{}); },[]);
  return (<div><h1>Testing Lab</h1><div className="card"><select value={pid} onChange={e=>setPid(e.target.value)}>{projects.map(p=>(<option key={p.id} value={p.id}>{p.name}</option>))}</select><button onClick={async()=>setOut(await api.runTests(pid))} style={{marginTop:8}}>Run Test Suite</button>{out && <pre>{JSON.stringify(out,null,2)}</pre>}</div></div>);
}
