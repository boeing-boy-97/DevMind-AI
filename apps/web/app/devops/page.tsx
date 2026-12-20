"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";

type Build = { id: string; name: string; status: string; repo_url: string };
type Providers = Record<string, { available: boolean; label: string; detail: string }>;
type Deployment = {
  id: string; environment: string; provider: string; status: string; url: string;
  detail?: string; approval_required?: boolean; logs: string[]; duration_ms?: number;
};

const statusColor: Record<string, string> = {
  deployed: "var(--green)", blocked: "var(--amber)", failed: "var(--red)", dry_run: "#0284c7",
};

export default function DevOps() {
  const [builds, setBuilds] = useState<Build[]>([]);
  const [providers, setProviders] = useState<Providers>({});
  const [history, setHistory] = useState<any[]>([]);
  const [buildId, setBuildId] = useState("");
  const [environment, setEnvironment] = useState("preview");
  const [provider, setProvider] = useState("local");
  const [approve, setApprove] = useState(false);
  const [result, setResult] = useState<Deployment | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const [b, p, h] = await Promise.all([api.builds(), api.deployProviders(), api.deployments()]);
      setBuilds(b);
      setProviders(p);
      setHistory(h);
      if (!buildId && b.length) setBuildId(b[0].id);
    } catch { /* API may be starting */ }
  };

  useEffect(() => { void load(); }, []);

  const deploy = async () => {
    setBusy(true); setError(""); setResult(null);
    try {
      const r = await api.deploy({ build_id: buildId, environment, provider, approve });
      setResult(r);
      await load();
    } catch (e: any) {
      setError(e?.message?.slice(0, 300) || "Deployment failed");
    } finally {
      setBusy(false);
    }
  };

  const completed = builds.filter((b) => b.status === "COMPLETED");

  return (
    <div>
      <h1>DevOps Center</h1>
      <p className="muted">
        Deploy a completed build. The local provider boots the generated API, health-checks it and
        streams the logs back — proof the app actually runs. External providers stay dry-run until
        credentials are configured.
      </p>

      <div className="card">
        <label>Build</label>
        <select value={buildId} onChange={(e) => setBuildId(e.target.value)}>
          {completed.length === 0 && <option value="">No completed builds yet — generate one in Build Studio</option>}
          {completed.map((b) => <option key={b.id} value={b.id}>{b.name} · {b.id.slice(0, 8)}</option>)}
        </select>

        <label>Environment</label>
        <select value={environment} onChange={(e) => setEnvironment(e.target.value)}>
          <option value="preview">preview</option>
          <option value="staging">staging</option>
          <option value="production">production (requires approval)</option>
        </select>

        <label>Provider</label>
        <select value={provider} onChange={(e) => setProvider(e.target.value)}>
          {Object.entries(providers).map(([id, p]) => (
            <option key={id} value={id}>{p.label}{p.available ? "" : " — dry run"}</option>
          ))}
        </select>

        {environment === "production" && (
          <label style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 10 }}>
            <input type="checkbox" checked={approve} onChange={(e) => setApprove(e.target.checked)}
              style={{ width: "auto" }} />
            I approve this production deployment
          </label>
        )}

        <button onClick={deploy} disabled={busy || !buildId}>
          {busy ? "Deploying…" : "Deploy"}
        </button>
        {error && <p style={{ color: "var(--red)" }}>{error}</p>}
      </div>

      {result && (
        <div className="card">
          <h2>
            {result.status.replace("_", " ")}{" "}
            <span style={{ color: statusColor[result.status] || "var(--text-2)" }}>·</span>{" "}
            {result.environment} / {result.provider}
          </h2>
          {result.detail && <p>{result.detail}</p>}
          {result.url && (
            <p><a href={result.url} target="_blank" rel="noreferrer">{result.url}</a></p>
          )}
          {result.approval_required && (
            <p style={{ color: "var(--amber)" }}>Approval is required for production deployments.</p>
          )}
          {result.logs?.length > 0 && (
            <details open><summary>Deployment logs</summary><pre>{result.logs.join("\n")}</pre></details>
          )}
        </div>
      )}

      {history.length > 0 && (
        <div className="card">
          <h2>Recent deployments</h2>
          <table>
            <thead><tr><th>When</th><th>Build</th><th>Environment</th><th>Provider</th><th>Status</th><th>URL</th></tr></thead>
            <tbody>
              {history.map((d) => (
                <tr key={d.id}>
                  <td><small>{new Date(d.created_at).toLocaleTimeString()}</small></td>
                  <td><small>{d.build_id?.slice(0, 8)}</small></td>
                  <td>{d.environment}</td>
                  <td>{d.provider}</td>
                  <td><span style={{ color: statusColor[d.status] || "var(--text-2)" }}>{d.status}</span></td>
                  <td>{d.url ? <a href={d.url} target="_blank" rel="noreferrer">open</a> : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
