"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import { errorText } from "../../lib/ui";

type Agent = { id: string; name: string; role: string };

const roleCopy: Record<string, string> = {
  coordination: "Owns the plan, sequences agents and decides when work is done.",
  planning: "Turns an objective into concrete, checkable tasks.",
  development: "Writes and edits code inside an isolated worktree.",
  quality: "Runs tests, triages failures, scans for risk.",
  operations: "Publishes, deploys and observes running systems.",
  knowledge: "Captures decisions and reports for later retrieval.",
};

export default function Agents() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .agents()
      .then(setAgents)
      .catch((e) => setError(errorText(e)));
  }, []);

  const grouped = useMemo(() => {
    const map = new Map<string, Agent[]>();
    for (const agent of agents) {
      const list = map.get(agent.role) ?? [];
      list.push(agent);
      map.set(agent.role, list);
    }
    return [...map.entries()];
  }, [agents]);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Agent Command Center</h1>
          <p>
            Nineteen specialists plus a master orchestrator. Each agent is judged on evidence —
            a passing suite, a real fix, a verified pull request — never on how much code it wrote.
          </p>
        </div>
        <div className="page-actions">
          <span className="badge badge-info">{agents.length} registered</span>
        </div>
      </div>

      {error && (
        <div className="alert alert-warn">
          <div>
            <strong>Could not load the roster.</strong> {error}
          </div>
        </div>
      )}

      {grouped.map(([role, list]) => (
        <div className="card" key={role}>
          <div className="card-head">
            <h2 style={{ textTransform: "capitalize" }}>{role}</h2>
            <span className="badge">{list.length}</span>
          </div>
          <p className="muted">{roleCopy[role] ?? "Specialist agent."}</p>
          <div className="grid" style={{ marginBottom: 0 }}>
            {list.map((agent) => (
              <div key={agent.id} className="card tight" style={{ marginBottom: 0 }}>
                <div className="split">
                  <h3 className="mb-0">{agent.name}</h3>
                  <span className="badge badge-info">{agent.role}</span>
                </div>
                <div className="small mt-8 mono">{agent.id}</div>
              </div>
            ))}
          </div>
        </div>
      ))}

      {!error && agents.length === 0 && <p className="muted">Loading roster…</p>}
    </div>
  );
}
