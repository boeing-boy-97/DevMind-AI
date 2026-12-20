"use client";
import { useState } from "react";
import { api, TestReport } from "../../lib/api";

export default function Testing() {
  const [repoUrl, setRepoUrl] = useState("");
  const [report, setReport] = useState<TestReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async () => {
    setBusy(true); setError("");
    try { setReport(await api.runTests(repoUrl ? { repo_url: repoUrl } : {})); }
    catch (e: any) { setError(e?.message?.slice(0, 300) || "Test run failed"); }
    finally { setBusy(false); }
  };

  return (
    <div>
      <h1>Testing Lab</h1>
      <p className="muted">Runs the repository&apos;s real test suite inside an isolated sandbox. Dependencies are installed into a throwaway virtualenv when the suite needs them.</p>
      <div className="card">
        <label>Repository URL (blank = the API host&apos;s working directory)</label>
        <input value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)} placeholder="https://github.com/owner/repo" />
        <button onClick={run} disabled={busy}>{busy ? "Running tests…" : "Run test suite"}</button>
        {error && <p style={{ color: "var(--red)" }}>{error}</p>}
      </div>
      {report && (
        <div className="card">
          <h2>{report.ok ? "✅ Suite passing" : report.ran ? "❌ Suite failing" : "⚠️ Suite not runnable"}</h2>
          <div className="stats">
            <div><strong>{report.passed}</strong><span>passed</span></div>
            <div><strong>{report.failed}</strong><span>failed</span></div>
            <div><strong>{report.errors}</strong><span>errors</span></div>
            <div><strong>{report.framework || "—"}</strong><span>framework</span></div>
          </div>
          <p className="muted">{report.command || "no command"} {report.bootstrap ? `· deps installed (${report.bootstrap.ecosystem})` : ""}</p>
          {report.failures.length > 0 && (
            <table><thead><tr><th>Test</th><th>Message</th><th>Location</th></tr></thead>
              <tbody>{report.failures.map((f, i) => (
                <tr key={i}><td><code>{f.test}</code></td><td>{f.message || "—"}</td><td><code>{f.location || "—"}</code></td></tr>))}</tbody>
            </table>
          )}
          {report.output_tail && <details><summary>Raw output</summary><pre>{report.output_tail}</pre></details>}
        </div>
      )}
    </div>
  );
}
