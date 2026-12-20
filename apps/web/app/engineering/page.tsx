"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
export default function Engineering(){
  const [projects,setProjects]=useState<any[]>([]); const [pid,setPid]=useState(""); const [url,setUrl]=useState(""); const [objective,setObjective]=useState(""); const [msg,setMsg]=useState("");
  useEffect(()=>{ api.projects().then(p=>{setProjects(p); if(p[0]) setPid(p[0].id);}).catch(()=>{}); },[]);
  const connect=async()=>{ const r=await api.connectRepo(pid,url); setMsg(`Connected: ${r.repo_url}`); };
  const run=async()=>{ const r=await api.runWorkflow(pid,objective,"engineer"); setMsg(`Workflow ${r.workflow_id}: ${r.status}`); };
  return (<div><h1>Engineering Studio — Mode B</h1><div className="card"><p>Connect an existing GitHub repo, then assign an engineering objective.</p>
  <select value={pid} onChange={e=>setPid(e.target.value)}>{projects.map(p=>(<option key={p.id} value={p.id}>{p.name}</option>))}</select>
  <input placeholder="https://github.com/owner/repo" value={url} onChange={e=>setUrl(e.target.value)} style={{marginTop:8}} />
  <button onClick={connect} style={{marginTop:8}}>Connect Repository</button>
  <textarea placeholder="e.g. Add role-based auth without breaking login…" value={objective} onChange={e=>setObjective(e.target.value)} style={{marginTop:8}} />
  <button onClick={run} style={{marginTop:8}}>Run Engineering Task</button>
  {msg && <p>{msg}</p>}</div></div>);
}
