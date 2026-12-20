"use client";
import { useEffect, useRef, useState } from "react";
import { api, Project, StreamEvent, streamEvents } from "../../lib/api";

export default function Build() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [pid, setPid] = useState("");
  const [objective, setObjective] = useState("");
  const [workflowId, setWorkflowId] = useState<string | null>(null);
  const [result, setResult] = useState<any>(null);
  const [live, setLive] = useState<StreamEvent[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const poll = useRef<ReturnType<typeof setInterval> | null>(null);
  const unsubscribe = useRef<(() => void) | null>(null);

  useEffect(() => {
    api.projects().then((p) => { setProjects(p); if (p[0]) setPid(p[0].id); }).catch(() => {});
    return () => {
      if (poll.current) clearInterval(poll.current);
      if (unsubscribe.current) unsubscribe.current();
    };
  }, []);

  const run = async () => {
    setBusy(true); setError(""); setResult(null); setLive([]);
    try {
      const created = await api.runWorkflow(pid, objective, "build");
      const wid = created.workflow_id;
      setWorkflowId(wid);
      if (unsubscribe.current) unsubscribe.current();
      unsubscribe.current = streamEvents(wid, (e) => setLive((prev) => [...prev.slice(-200), e]), "workflow");
      if (poll.current) clearInterval(poll.current);
      poll.current = setInterval(async () => {
        try {
          const wf = await api.workflow(wid);
          if (!["QUEUED", "RUNNING", "CREATED"].includes(wf.status)) {
            setResult(wf.state);
            if (poll.current) clearInterval(poll.current);
            setBusy(false);
          }
        } catch { /* keep polling */ }
      }, 1500);
    } catch (e: any) {
      setError(e?.message?.slice(0, 300) || "Failed to start workflow");
      setBusy(false);
    }
  };

  return (
    <div>
      <h1>Build Studio — Mode A</h1>
      <p className="muted">Create new software from requirements. The orchestrator analyses → architects → implements → verifies, streaming agent activity live.</p>
      <div className="card">
        <label>Project</label>
        <select value={pid} onChange={(e) => setPid(e.target.value)}>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <label>What should be built?</label>
        <textarea rows={4} value={objective} onChange={(e) => setObjective(e.target.value)}
          placeholder="A multi-tenant invoicing app with Stripe billing and role-based access…" />
        <button onClick={run} disabled={busy || !pid || objective.trim().length < 8}>
          {busy ? "Running…" : "Run autonomous build"}
        </button>
        {error && <p style={{ color: "#dc2626" }}>{error}</p>}
      </div>

      {live.length > 0 && (
        <div className="card">
          <h2>Live agent activity <span className="muted">({workflowId})</span></h2>
          <ol className="steps">
            {live.filter((e) => e.type !== "heartbeat").map((e, i) => (
              <li key={i}><code>{e.type}</code> {e.agent || e.name || ""} {e.summary || e.detail || ""}</li>
            ))}
          </ol>
        </div>
      )}

      {result && (
        <div className="card">
          <h2>{result.status} — {result.report}</h2>
          <p className="muted">Cost ${result.cost_usd} · repairs {result.repair_attempts}</p>
          <pre>{JSON.stringify(result.results, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
