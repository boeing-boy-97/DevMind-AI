"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
export default function Dashboard(){
  const [projects,setProjects]=useState<any[]>([]); const [agents,setAgents]=useState<any[]>([]); const [usage,setUsage]=useState<any>({});
  useEffect(()=>{ api.projects().then(setProjects).catch(()=>{}); api.agents().then(setAgents).catch(()=>{}); api.usage().then(setUsage).catch(()=>{}); },[]);
  return (<div><h1>Overview</h1><div className="grid">
    <div className="card"><h3>Projects</h3><p style={{fontSize:28}}>{projects.length}</p></div>
    <div className="card"><h3>Agents</h3><p style={{fontSize:28}}>{agents.length}</p></div>
    <div className="card"><h3>Model Cost</h3><p style={{fontSize:28}}>${usage.cost_usd ?? 0}</p><p>{usage.calls ?? 0} calls</p></div>
    <div className="card"><h3>Plan</h3><p>{usage.plan ?? "free"}</p></div>
  </div><div className="card"><h3>Recent Projects</h3>{projects.slice(0,5).map(p=>(<div key={p.id}>{p.name} <span className="badge">{p.mode}</span></div>)) || "None yet."}</div></div>);
}
