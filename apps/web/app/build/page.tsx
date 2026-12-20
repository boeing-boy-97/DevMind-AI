"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
export default function Build(){
  const [projects,setProjects]=useState<any[]>([]); const [pid,setPid]=useState(""); const [objective,setObjective]=useState(""); const [result,setResult]=useState<any>(null);
  useEffect(()=>{ api.projects().then(p=>{setProjects(p); if(p[0]) setPid(p[0].id);}).catch(()=>{}); },[]);
  const run=async()=>{ setResult(await api.runWorkflow(pid, objective, "build")); };
  return (<div><h1>Build Studio — Mode A</h1><div className="card"><p>Create new software from requirements. The orchestrator analyses → architects → implements → verifies.</p>
  <select value={pid} onChange={e=>setPid(e.target.value)}>{projects.map(p=>(<option key={p.id} value={p.id}>{p.name}</option>))}</select>
  <textarea placeholder="Describe the application to build…" value={objective} onChange={e=>setObjective(e.target.value)} style={{marginTop:8}} />
  <button onClick={run} style={{marginTop:8}}>Run Autonomous Build</button></div>
  {result && <div className="card"><h3>Workflow {result.workflow_id} — {result.status}</h3><p>{result.report}</p><p>Cost: ${result.cost_usd} · Repairs: {result.repair_attempts}</p><pre style={{whiteSpace:"pre-wrap"}}>{JSON.stringify(result.results,null,2)}</pre></div>}</div>);
}
