"use client";
import { useEffect, useState } from "react";
import { api, ScanReport } from "../../lib/api";

const severityColor: Record<string, string> = {
  critical: "#7f1d1d", high: "var(--red)", medium: "var(--amber)", low: "#0284c7", info: "#64748b",
};

export default function Security() {
  const [path, setPath] = useState(".");
  const [report, setReport] = useState<ScanReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [posture, setPosture] = useState<Awaited<ReturnType<typeof api.systemStatus>> | null>(null);

  useEffect(() => {
    api.systemStatus().then(setPosture).catch(() => setPosture(null));
  }, []);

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
      {posture && (
        <div className="card">
          <h2>Deployment posture</h2>
          <p className="muted">
            What this deployment actually enforces right now — the settings below are read
            from the running process, not from configuration files.
          </p>
          <div className="stats">
            <div><strong>{posture.auth.mode}</strong><span>auth mode</span></div>
            <div><strong>{posture.auth.strict_isolation ? "strict" : "dev"}</strong><span>tenant isolation</span></div>
            <div><strong>{posture.vault.configured ? posture.vault.active_key : "off"}</strong><span>secret key</span></div>
            <div><strong>{posture.limits.blocked}</strong><span>throttled</span></div>
            <div><strong>{posture.streams.active}/{posture.streams.max_per_identity}</strong><span>live streams</span></div>
          </div>
          {posture.vault.rotation_pending && (
            <p style={{ color: "var(--amber)" }}>
              A previous secret key is still configured — run{" "}
              <code>POST /api/v1/secrets/rotate</code> before retiring it.
            </p>
          )}
          {posture.auth.mode !== "enforced" && (
            <p style={{ color: "var(--amber)" }}>
              Authentication is not enforced on this instance: every caller is treated as the
              local owner. Set <code>SUPABASE_JWT_SECRET</code> (or <code>SUPABASE_URL</code>)
              before exposing the API.
            </p>
          )}
          <table>
            <thead><tr><th>Rate rule</th><th>Requests / minute</th></tr></thead>
            <tbody>
              {Object.entries(posture.limits.rules).map(([rule, limit]) => (
                <tr key={rule}><td>{rule}</td><td>{limit}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="card">
        <label>Path to scan (inside the API host)</label>
        <input value={path} onChange={(e) => setPath(e.target.value)} />
        <button onClick={scan} disabled={busy}>{busy ? "Scanning…" : "Run security scan"}</button>
        {error && <p style={{ color: "var(--red)" }}>{error}</p>}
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
