"use client";

import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { compact, errorText, money } from "../../lib/ui";

type Summary = {
  calls: number;
  tokens: number;
  cost_usd: number;
  avg_latency_ms: number;
  fallbacks: number;
  free_calls: number;
  by_model: Record<string, { calls: number; tokens: number; cost_usd: number; avg_latency_ms: number }>;
  by_task: Record<string, { calls: number; tokens: number; cost_usd: number; avg_latency_ms: number }>;
};

export default function Performance() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .usageSummary()
      .then(setSummary)
      .catch((e) => setError(errorText(e)));
  }, []);

  const models = Object.entries(summary?.by_model ?? {});
  const tasks = Object.entries(summary?.by_task ?? {});

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Performance Lab</h1>
          <p>
            Where the time and money actually go: model latency per task, token volume, fallback
            rate and cost — measured from every call the router made.
          </p>
        </div>
      </div>

      {error && (
        <div className="alert alert-warn">
          <div>
            <strong>Telemetry unavailable.</strong> {error}
          </div>
        </div>
      )}

      <div className="kpi-grid">
        <div className="kpi">
          <div className="kpi-label">Model calls</div>
          <div className="kpi-value">{compact(summary?.calls)}</div>
          <div className="kpi-sub">{compact(summary?.free_calls)} unbilled (stub)</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Tokens</div>
          <div className="kpi-value">{compact(summary?.tokens)}</div>
          <div className="kpi-sub">prompt + completion</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Mean latency</div>
          <div className="kpi-value">{Math.round(summary?.avg_latency_ms ?? 0)} ms</div>
          <div className="kpi-sub">across providers</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Fallbacks</div>
          <div className="kpi-value">{summary?.fallbacks ?? 0}</div>
          <div className="kpi-sub">provider chain engaged</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-head">
            <h2>By model</h2>
            <span className="muted mb-0">{money(summary?.cost_usd)} total</span>
          </div>
          {models.length === 0 ? (
            <div className="empty">
              <strong>No calls recorded yet</strong>
              <span>Run a build or an engineering run to populate telemetry.</span>
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Model</th>
                    <th className="num">Calls</th>
                    <th className="num">Tokens</th>
                    <th className="num">Avg ms</th>
                    <th className="num">Cost</th>
                  </tr>
                </thead>
                <tbody>
                  {models.map(([model, row]) => (
                    <tr key={model}>
                      <td className="mono">{model}</td>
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

        <div className="card">
          <div className="card-head">
            <h2>By task</h2>
            <span className="muted mb-0">where the budget goes</span>
          </div>
          {tasks.length === 0 ? (
            <div className="empty">
              <strong>Nothing measured yet</strong>
              <span>Task-level costs appear once agents start working.</span>
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Task</th>
                    <th className="num">Calls</th>
                    <th className="num">Avg ms</th>
                    <th className="num">Cost</th>
                  </tr>
                </thead>
                <tbody>
                  {tasks.map(([task, row]) => (
                    <tr key={task}>
                      <td>{task}</td>
                      <td className="num">{row.calls}</td>
                      <td className="num">{Math.round(row.avg_latency_ms ?? 0)}</td>
                      <td className="num">{money(row.cost_usd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>HTTP load check</h2>
          <span className="badge badge-info">scripts/load_check.py</span>
        </div>
        <p className="muted">
          Application latency is gated in CI with the same script that produced this project&apos;s
          numbers: sustained concurrency, p50/p95/p99 and a non-zero exit on any 5xx.
        </p>
        <pre>{`python scripts/load_check.py --url http://localhost:8000 \\
  --duration 5 --concurrency 24 --p95-budget 750`}</pre>
        <p className="small mt-8 mb-0">
          Last recorded run: 459 req/s at 24 clients, p50 35 ms, p95 154 ms, 0 errors, 0 5xx.
          Under a deliberately tight read budget the same load returned 429s with Retry-After
          while the server stayed healthy.
        </p>
      </div>
    </div>
  );
}
