"use client";
import { useEffect, useRef, useState } from "react";
import CodeViewer from "../../components/CodeViewer";
import { api, Project, StreamEvent, streamEvents } from "../../lib/api";

const FEATURES: { id: string; label: string }[] = [
  { id: "auth", label: "Auth (JWT)" },
  { id: "crud", label: "CRUD API" },
  { id: "sqlite", label: "SQLite persistence" },
  { id: "tests", label: "Tests" },
  { id: "docker", label: "Docker" },
  { id: "ci", label: "CI" },
  { id: "billing", label: "Billing" },
];

type ProjectFile = { path: string; content: string; language: string; size: number };

export default function Build() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [pid, setPid] = useState("");
  const [name, setName] = useState("Invoice App");
  const [description, setDescription] = useState(
    "Track invoices for small teams, with login, billing and a clean REST API.");
  const [features, setFeatures] = useState<string[]>(["crud", "tests", "sqlite", "auth"]);
  const [publish, setPublish] = useState(false);

  const [buildId, setBuildId] = useState<string | null>(null);
  const [build, setBuild] = useState<any>(null);
  const [live, setLive] = useState<StreamEvent[]>([]);
  const [files, setFiles] = useState<ProjectFile[]>([]);
  const [active, setActive] = useState<string | null>(null);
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

  const toggle = (id: string) =>
    setFeatures((prev) => (prev.includes(id) ? prev.filter((f) => f !== id) : [...prev, id]));

  const start = async () => {
    setBusy(true); setError(""); setBuild(null); setLive([]); setFiles([]); setActive(null);
    try {
      const created = await api.startBuild({ name, description, features, publish, project_id: pid || undefined });
      setBuildId(created.id);
      if (unsubscribe.current) unsubscribe.current();
      unsubscribe.current = streamEvents(created.id, (e) => setLive((prev) => [...prev.slice(-200), e]), "build");
      if (poll.current) clearInterval(poll.current);
      poll.current = setInterval(async () => {
        try {
          const b = await api.build(created.id);
          setBuild(b);
          if (!["QUEUED", "RUNNING"].includes(b.status)) {
            if (poll.current) clearInterval(poll.current);
            setBusy(false);
            const f = await api.buildFiles(created.id);
            setFiles(f.files || []);
            if (f.files?.length) setActive(pickDefault(f.files));
          }
        } catch { /* keep polling */ }
      }, 1500);
    } catch (e: any) {
      setError(e?.message?.slice(0, 300) || "Failed to start build");
      setBusy(false);
    }
  };

  const report = build?.report || {};
  const tests = report.verification?.tests;
  const security = report.verification?.security;
  const current = files.find((f) => f.path === active);

  return (
    <div>
      <h1>Build Studio — Mode A</h1>
      <p className="muted">
        Describe software. DevMind generates a complete FastAPI + Next.js project, writes it,
        compiles it, runs its own test suite in a sandbox, scans it, then hands you the files.
      </p>

      <div className="card">
        <label>Project</label>
        <select value={pid} onChange={(e) => setPid(e.target.value)}>
          <option value="">— none —</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>

        <label>App name</label>
        <input value={name} onChange={(e) => setName(e.target.value)} />

        <label>What should it do?</label>
        <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />

        <label>Capabilities</label>
        <div className="chips">
          {FEATURES.map((f) => (
            <button key={f.id} type="button" className={features.includes(f.id) ? "chip on" : "chip"}
              onClick={() => toggle(f.id)}>{f.label}</button>
          ))}
        </div>

        <label style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 12 }}>
          <input type="checkbox" checked={publish} onChange={(e) => setPublish(e.target.checked)}
            style={{ width: "auto" }} />
          Create a private GitHub repository and push
        </label>

        <button onClick={start} disabled={busy || name.trim().length < 2}>
          {busy ? "Building…" : "Generate application"}
        </button>
        {error && <p style={{ color: "var(--red)" }}>{error}</p>}
      </div>

      {live.length > 0 && (
        <div className="card">
          <h2>Build activity <span className="muted">({buildId})</span></h2>
          <ol className="steps">
            {live.filter((e) => e.type !== "heartbeat").map((e, i) => (
              <li key={i}>
                <code>{e.type}</code> {e.name && <strong>{e.name}</strong>} {e.detail || e.report || ""}
              </li>
            ))}
          </ol>
        </div>
      )}

      {build && (
        <div className="card">
          <h2>
            {build.name} — <span style={{ color: build.status === "COMPLETED" ? "var(--green)" : "var(--amber)" }}>
              {build.status}
            </span>
          </h2>
          <p>{report.report}</p>
          <div className="stats">
            <div><strong>{report.files?.length ?? 0}</strong><span>files</span></div>
            <div><strong>{tests?.passed ?? 0}</strong><span>tests passed</span></div>
            <div><strong>{security?.score ?? "—"}</strong><span>security</span></div>
            <div><strong>{report.spec?.features?.length ?? 0}</strong><span>features</span></div>
          </div>
          {build.repo_url && (
            <p><a href={build.repo_url} target="_blank" rel="noreferrer">Open generated repository</a></p>
          )}
          <details>
            <summary>Engineering steps ({report.steps?.length ?? 0})</summary>
            <ol className="steps">
              {report.steps?.map((s: any, i: number) => (
                <li key={i}><code>{s.status}</code> <strong>{s.step}</strong> — {s.detail}</li>
              ))}
            </ol>
          </details>
        </div>
      )}

      {files.length > 0 && (
        <div className="card">
          <h2>Generated code</h2>
          <div className="explorer">
            <ul className="filetree">
              {files.map((f) => (
                <li key={f.path}>
                  <button className={f.path === active ? "file on" : "file"}
                    onClick={() => setActive(f.path)}>
                    {f.path}
                  </button>
                </li>
              ))}
            </ul>
            <div className="editor">
              {current ? (
                <>
                  <div className="muted" style={{ marginBottom: 6 }}>
                    {current.path} · {current.language} · {current.size} bytes
                  </div>
                  <CodeViewer value={current.content} language={current.language} />
                </>
              ) : (
                <p className="muted">Select a file to view it.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function pickDefault(files: ProjectFile[]): string {
  const preferred = ["backend/app/main.py", "frontend/app/page.tsx", "README.md"];
  for (const p of preferred) if (files.some((f) => f.path === p)) return p;
  return files[0].path;
}
