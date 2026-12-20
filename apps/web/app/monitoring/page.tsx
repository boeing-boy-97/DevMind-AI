"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";

type Bucket = { calls: number; tokens: number; cost_usd: number; avg_latency_ms: number };

export default function Monitoring() {
  const [summary, setSummary] = useState<any>(null);
  const [calls, setCalls] = useState<any[]>([]);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const [s, c] = await Promise.all([api.usageSummary(), api.usageCalls(30)]);
      setSummary(s); setCalls(c);
    } catch (e: any) { setError(e?.message?.slice(0, 200) || "Unable to load telemetry"); }
  };

  useEffect(() => {
    void load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, []);

  const bucketTable = (title: string, data: Record<string, Bucket> = {}) => (
    <div className="card">
      <h2>{title}</h2>
      {Object.keys(data).length === 0 && <p className="muted">No calls recorded yet.</p>}
      {Object.keys(data).length > 0 && (
        <table>
          <thead><tr><th>Key</th><th>Calls</th><th>Tokens</th><th>Cost</th><th>Avg latency</th></tr></thead>
          <tbody>
            {Object.entries(data).map(([key, v]) => (
              <tr key={key}>
                <td><code>{key}</code></td>
                <td>{v.calls}</td>
                <td>{v.tokens.toLocaleString()}</td>
                <td>${v.cost_usd.toFixed(6)}</td>
                <td>{v.avg_latency_ms} ms</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );

  return (
    <div>
      <h1>Monitoring Center</h1>
      <p className="muted">
        Every model call is persisted with provider, tokens, cost, latency and fallback status.
        Dev-mode stub calls are billed at $0.00 — the numbers are real, not decorative.
      </p>
      {error && <p style={{ color: "#dc2626" }}>{error}</p>}

      <div className="card">
        <h2>Totals</h2>
        <div className="stats">
          <div><strong>{summary?.calls ?? 0}</strong><span>LLM calls</span></div>
          <div><strong>{(summary?.tokens ?? 0).toLocaleString()}</strong><span>tokens</span></div>
          <div><strong>${(summary?.cost_usd ?? 0).toFixed(6)}</strong><span>cost</span></div>
          <div><strong>{summary?.avg_latency_ms ?? 0} ms</strong><span>avg latency</span></div>
          <div><strong>{summary?.fallbacks ?? 0}</strong><span>fallbacks</span></div>
          <div><strong>{summary?.free_calls ?? 0}</strong><span>free (stub) calls</span></div>
        </div>
        <p className="muted">Budget ceiling per task: ${summary?.budget_usd ?? "—"}</p>
      </div>

      {bucketTable("By provider", summary?.by_provider)}
      {bucketTable("By model", summary?.by_model)}
      {bucketTable("By task type", summary?.by_task)}

      <div className="card">
        <h2>Recent calls</h2>
        {calls.length === 0 && <p className="muted">Run a build or workflow to populate telemetry.</p>}
        {calls.length > 0 && (
          <table>
            <thead><tr><th>When</th><th>Agent</th><th>Task</th><th>Model</th><th>Tokens</th><th>Cost</th><th>Latency</th><th>Status</th></tr></thead>
            <tbody>
              {calls.map((c) => (
                <tr key={c.id}>
                  <td><small>{c.at ? new Date(c.at).toLocaleTimeString() : "—"}</small></td>
                  <td>{c.agent || "—"}</td>
                  <td><small>{c.task}</small></td>
                  <td><code>{c.model}</code></td>
                  <td>{c.tokens}</td>
                  <td>${Number(c.cost_usd).toFixed(6)}</td>
                  <td>{c.latency_ms} ms</td>
                  <td>{c.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
