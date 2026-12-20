"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
export default function Agents(){
  const [agents,setAgents]=useState<any[]>([]);
  useEffect(()=>{ api.agents().then(setAgents).catch(()=>{}); },[]);
  return (<div><h1>Agent Command Center</h1><div className="grid">{agents.map(a=>(<div key={a.id} className="card"><b>{a.name}</b><div><span className="badge">{a.role}</span></div></div>))}</div></div>);
}
