"use client";
import { useEffect, useRef, useState } from "react";
import { api, Analysis, EngineeringRun, Project, StreamEvent, streamEvents } from "../../lib/api";

const statusColor: Record<string, string> = {
  ok: "var(--green)", completed: "var(--green)", RUNNING: "#2563eb", QUEUED: "#64748b",
  failed: "var(--red)", FAILED: "var(--red)", BLOCKED: "var(--amber)", skipped: "#94a3b8",
};

export default function Engineering() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [pid, setPid] = useState("");
  const [repoUrl, setRepoUrl] = useState("https://github.com/pallets/itsdangerous");
  const [objective, setObjective] = useState("Audit the codebase, run the test suite and open a verified pull request.");
  const [runId, setRunId] = useState<string | null>(null);
  const [run, setRun] = useState<EngineeringRun | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [repoMeta, setRepoMeta] = useState<any>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const poll = useRef<ReturnType<typeof setInterval> | null>(null);
  const unsubscribe = useRef<(() => void) | null>(null);
  const [live, setLive] = useState<StreamEvent[]>([]);

  useEffect(() => {
    api.projects().then((p) => { setProjects(p); if (p[0]) setPid(p[0].id); }).catch(() => {});
    return () => {
      if (poll.current) clearInterval(poll.current);
      if (unsubscribe.current) unsubscribe.current();
    };
  }, []);

  const runAction = async (label: string, fn: () => Promise<void>) => {
    setBusy(label); setError("");
    try { await fn(); } catch (e: any) { setError(e?.message?.slice(0, 400) || "Request failed"); }
    finally { setBusy(""); }
  };

  const analyse = () => runAction("analyse", async () => {
    setAnalysis(await api.analyseRepo(repoUrl, pid || undefined));
    setRepoMeta(await (await fetch(`/api/v1/github/repository?repo_url=${encodeURIComponent(repoUrl)}`)).json());
  });

  const start = () => runAction("start", async () => {
    const { id } = await api.startEngineeringRun(repoUrl, objective, { project_id: pid || undefined, open_pr: true });
    setRunId(id); setRun(null); setLive([]);
    if (unsubscribe.current) unsubscribe.current();
    unsubscribe.current = streamEvents(id, (e) => {
      setLive((prev) => [...prev.slice(-200), e]);
    });
    if (poll.current) clearInterval(poll.current);
    poll.current = setInterval(async () => {
      try {
        const r = await api.engineeringRun(id);
        setRun(r);
        if (!["QUEUED", "RUNNING"].includes(r.status)) {
          if (poll.current) clearInterval(poll.current);
        }
      } catch { /* keep polling until the server answers */ }
    }, 2000);
  });

  const report = run?.report;
  const tests = report?.verification?.tests;
  const security = report?.verification?.security;

  return (
    <div>
      <h1>Engineering Studio — Mode B</h1>
      <p className="muted">Point DevMind at an existing repository. It analyses the code, runs the real test suite in a sandbox, scans for vulnerabilities, proposes fixes, verifies them and opens a pull request.</p>

      <div className="card">
        <label>Project (optional)</label>
        <select value={pid} onChange={(e) => setPid(e.target.value)}>
          <option value="">— none —</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <label>Repository URL</label>
        <input value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)} placeholder="https://github.com/owner/repo" />
        <label>Engineering objective</label>
        <textarea value={objective} onChange={(e) => setObjective(e.target.value)} rows={3} />
        <div className="row">
          <button onClick={analyse} disabled={!!busy}>{busy === "analyse" ? "Analysing…" : "Analyse repository"}</button>
          <button onClick={start} disabled={!!busy}>{busy === "start" ? "Starting…" : "Run engineering task"}</button>
        </div>
        {error && <p style={{ color: "var(--red)" }}>{error}</p>}
      </div>

      {repoMeta && (
        <div className="card">
          <h2>GitHub</h2>
          <p>{repoMeta.full_name} · default branch <code>{repoMeta.default_branch}</code> · ★ {repoMeta.stars ?? 0} · {repoMeta.private ? "private" : "public"}</p>
          <p className="muted">{repoMeta.live ? "Live GitHub API" : "Simulation mode — set GITHUB_TOKEN for live PRs"}</p>
        </div>
      )}

      {analysis && (
        <div className="card">
          <h2>Repository analysis</h2>
          <p>{analysis.summary}</p>
          <div className="stats">
            <div><strong>{analysis.file_count}</strong><span>files</span></div>
            <div><strong>{analysis.loc.toLocaleString()}</strong><span>LOC</span></div>
            <div><strong>{analysis.primary_language}</strong><span>primary</span></div>
            <div><strong>{analysis.routes.length}</strong><span>routes</span></div>
          </div>
          <p><strong>Frameworks:</strong> {analysis.frameworks.join(", ") || "none detected"}</p>
          <p><strong>Tests:</strong> {analysis.tests.frameworks.join(", ") || "none"}</p>
          {analysis.risk_signals.length > 0 && (
            <ul>{analysis.risk_signals.slice(0, 6).map((r, i) => (
              <li key={i}><code>{r.severity}</code> {r.message} — {r.file} ×{r.hits}</li>))}
            </ul>
          )}
        </div>
      )}

      {live.length > 0 && (
        <div className="card">
          <h2>Live agent activity</h2>
          <p className="muted">Streamed over SSE · {live.length} events</p>
          <ol className="steps">
            {live.filter((e) => e.type !== "heartbeat").map((e, i) => (
              <li key={i}>
                <code>{e.type}</code>{" "}
                {e.name && <strong>{e.name}</strong>}{" "}
                {e.agent && <strong>{e.agent}</strong>}{" "}
                {e.detail || e.summary || e.report || ""}
                {typeof e.passed === "number" && ` ${e.passed} passed / ${e.failed} failed`}
                {e.url && <> — <a href={e.url} target="_blank" rel="noreferrer">pull request</a></>}
              </li>
            ))}
          </ol>
        </div>
      )}

      {run && (
        <div className="card">
          <h2>Engineering run <code>{run.id.slice(0, 8)}</code> — <span style={{ color: statusColor[run.status] || "var(--text-2)" }}>{run.status}</span></h2>
          {report?.report && <p>{report.report}</p>}
          <div className="stats">
            <div><strong>{tests?.passed ?? 0}</strong><span>tests passed</span></div>
            <div><strong>{tests?.failed ?? 0}</strong><span>failed</span></div>
            <div><strong>{security?.score ?? "—"}</strong><span>security score</span></div>
            <div><strong>{report?.repair_attempts ?? 0}</strong><span>repairs</span></div>
          </div>
          {report?.steps && (
            <ol className="steps">{report.steps.map((s, i) => (
              <li key={i}><span style={{ color: statusColor[s.status] || "var(--text-2)" }}>{s.status}</span> <strong>{s.step}</strong> — {s.detail}</li>))}
            </ol>
          )}
          {tests?.bootstrap && <p className="muted">Dependencies installed ({tests.bootstrap.ecosystem}) before testing.</p>}
          {report?.pull_request && (
            <p><a href={report.pull_request.url} target="_blank" rel="noreferrer">
              {report.pull_request.simulated ? "Preview compare view (simulation)" : `Pull request #${report.pull_request.number}`}
            </a></p>
          )}
          {report?.changed_files && report.changed_files.length > 0 && (
            <p className="muted">Changed: {report.changed_files.slice(0, 10).join(", ")}</p>
          )}
          {security && security.findings.length > 0 && (
            <details><summary>{security.findings.length} security findings</summary>
              <ul>{security.findings.slice(0, 12).map((f, i) => (
                <li key={i}><code>{f.severity}</code> {f.title} — {f.file}:{f.line}</li>))}
              </ul>
            </details>
          )}
        </div>
      )}
    </div>
  );
}
