"use client";
import { useState } from "react";
import { api, ScanReport } from "../../lib/api";

const severityColor: Record<string, string> = {
  critical: "#7f1d1d", high: "#dc2626", medium: "#d97706", low: "#0284c7", info: "#64748b",
};

export default function Security() {
  const [path, setPath] = useState(".");
  const [report, setReport] = useState<ScanReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const scan = async () => {
    setBusy(true); setError("");
    try { setReport(await api.securityScan({ path })); }
    catch (e: any) { setError(e?.message?.slice(0, 300) || "Scan failed"); }
    finally { setBusy(false); }
  };

  return (
    <div>
      <h1>Security Center</h1>
      <p className="muted">Deterministic static analysis: committed secrets, injection risks, insecure defaults. Findings are fact-based; the Security Agent adds a remediation plan.</p>
      <div className="card">
        <label>Path to scan (inside the API host)</label>
        <input value={path} onChange={(e) => setPath(e.target.value)} />
        <button onClick={scan} disabled={busy}>{busy ? "Scanning…" : "Run security scan"}</button>
        {error && <p style={{ color: "#dc2626" }}>{error}</p>}
      </div>

      {report && (
        <div className="card">
          <h2>Score {report.score}/100 — grade {report.grade}</h2>
          <p>{report.summary} · {report.files_scanned} files scanned</p>
          <div className="stats">
            {["critical", "high", "medium", "low"].map((s) => (
              <div key={s}><strong>{report.counts[s] ?? 0}</strong><span>{s}</span></div>
            ))}
          </div>
          {report.findings.length === 0 && <p>No findings. 🎉</p>}
          <table>
            <thead><tr><th>Severity</th><th>Rule</th><th>Issue</th><th>Location</th><th>Remediation</th></tr></thead>
            <tbody>
              {report.findings.map((f, i) => (
                <tr key={i}>
                  <td><span style={{ color: severityColor[f.severity] }}>{f.severity}</span></td>
                  <td><code>{f.rule}</code></td>
                  <td>{f.title}<br /><small className="muted">{f.evidence}</small></td>
                  <td><code>{f.file}:{f.line}</code></td>
                  <td><small>{f.remediation}</small></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
