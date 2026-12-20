"use client";
import { useEffect, useState } from "react";
export default function Projects(){
  const [projects,setProjects]=useState<any[]>([]); const [name,setName]=useState("");
  const load=()=>fetch("/api/projects").then(r=>r.json()).then(setProjects).catch(()=>{});
  useEffect(()=>{load()},[]);
  const create=async()=>{ await fetch("/api/projects",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name})}); load(); };
  return (<div><h1>Projects</h1><div className="card"><input placeholder="Project name" value={name} onChange={e=>setName(e.target.value)} /><button onClick={create} style={{marginTop:8}}>Create Project</button></div>{projects.map(p=>(<div key={p.id} className="card"><b>{p.name}</b> <span className="badge">{p.status}</span></div>))}</div>);
}
