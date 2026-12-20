"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { badgeClass, compact, errorText, money } from "../../lib/ui";

type Bucket = { calls: number; tokens: number; cost_usd: number; avg_latency_ms: number };

export default function Monitoring() {
  const [summary, setSummary] = useState<any>(null);
  const [calls, setCalls] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [live, setLive] = useState(true);

  const load = useCallback(async () => {
    try {
      const [s, c] = await Promise.all([api.usageSummary(), api.usageCalls(30)]);
      setSummary(s);
      setCalls(c);
      setError("");
    } catch (e) {
      setError(errorText(e));
    }
  }, []);

  useEffect(() => {
    void load();
    if (!live) return;
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [load, live]);

  const bucketTable = (title: string, keyLabel: string, data: Record<string, Bucket> = {}) => (
    <div className="card">
      <div className="card-head">
        <h2>{title}</h2>
        <span className="badge">{Object.keys(data).length}</span>
      </div>
      {Object.keys(data).length === 0 ? (
        <p className="muted mb-0">Nothing recorded yet.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{keyLabel}</th>
                <th className="num">Calls</th>
                <th className="num">Tokens</th>
                <th className="num">Avg ms</th>
                <th className="num">Cost</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(data).map(([key, row]) => (
                <tr key={key}>
                  <td>
                    <span className="mono">{key}</span>
                  </td>
                  <td className="num">{row.calls}</td>
                  <td className="num">{compact(row.tokens)}</td>
                  <td className="num">{Math.round(row.avg_latency_ms ?? 0)}</td>
                  <td className="num">{money(row.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Monitoring Center</h1>
          <p>
            Every model call is persisted with its provider, token count, cost, latency and
            fallback chain. Stub calls are billed at $0.00 — the numbers are real, not decorative.
          </p>
        </div>
        <div className="page-actions">
          <button className="btn-secondary btn-sm" onClick={() => setLive((v) => !v)}>
            {live ? "Pause live" : "Resume live"}
          </button>
          <button className="btn-ghost btn-sm" onClick={load}>
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-danger">
          <div>
            <strong>Telemetry request failed.</strong> {error}
          </div>
        </div>
      )}

      <div className="kpi-grid">
        <div className="kpi">
          <div className="kpi-label">LLM calls</div>
          <div className="kpi-value">{summary?.calls ?? 0}</div>
          <div className="kpi-sub">{summary?.free_calls ?? 0} unbilled (stub)</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Tokens</div>
          <div className="kpi-value">{compact(summary?.tokens)}</div>
          <div className="kpi-sub">prompt + completion</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Cost</div>
          <div className="kpi-value">{money(summary?.cost_usd, 2)}</div>
          <div className="kpi-sub">budget ${summary?.budget_usd ?? "—"}</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Mean latency</div>
          <div className="kpi-value">{Math.round(summary?.avg_latency_ms ?? 0)} ms</div>
          <div className="kpi-sub">{summary?.fallbacks ?? 0} fallbacks</div>
        </div>
      </div>

      <div className="grid-2">
        {bucketTable("By provider", "Provider", summary?.by_provider)}
        {bucketTable("By model", "Model", summary?.by_model)}
      </div>

      {bucketTable("By task type", "Task", summary?.by_task)}

      <div className="card">
        <div className="card-head">
          <h2>Recent calls</h2>
          <span className="muted mb-0">{live ? "refreshing every 5s" : "paused"}</span>
        </div>
        {calls.length === 0 ? (
          <div className="empty">
            <strong>No calls recorded yet</strong>
            <span>Run a build or a workflow to populate telemetry.</span>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Agent</th>
                  <th>Task</th>
                  <th>Model</th>
                  <th className="num">Tokens</th>
                  <th className="num">Cost</th>
                  <th className="num">Latency</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {calls.map((call) => (
                  <tr key={call.id}>
                    <td className="small num">
                      {call.at ? new Date(call.at).toLocaleTimeString() : "—"}
                    </td>
                    <td>{call.agent || "—"}</td>
                    <td className="small">{call.task}</td>
                    <td>
                      <span className="mono">{call.model}</span>
                    </td>
                    <td className="num">{call.tokens}</td>
                    <td className="num">{money(call.cost_usd)}</td>
                    <td className="num">{call.latency_ms} ms</td>
                    <td>
                      <span className={badgeClass(call.status)}>{call.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
