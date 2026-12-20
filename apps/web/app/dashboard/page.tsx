"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, type Project } from "../../lib/api";
import { badgeClass, compact, errorText, money, when } from "../../lib/ui";

type Build = { id: string; name: string; status: string; repo_url: string; created_at?: string };

export default function Dashboard() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [builds, setBuilds] = useState<Build[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [usage, setUsage] = useState<any>({});
  const [knowledge, setKnowledge] = useState<{ total: number; by_kind: Record<string, number> } | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const [p, b, r, u, k] = await Promise.allSettled([
      api.projects(), api.builds(), api.engineeringRuns(), api.usageSummary(), api.knowledgeStats(),
    ]);
    if (p.status === "fulfilled") setProjects(p.value);
    if (b.status === "fulfilled") setBuilds(b.value);
    if (r.status === "fulfilled") setRuns(r.value);
    if (u.status === "fulfilled") setUsage(u.value);
    if (k.status === "fulfilled") setKnowledge(k.value);
    const failure = [p, b, r, u, k].find((x) => x.status === "rejected") as PromiseRejectedResult | undefined;
    setError(failure ? errorText(failure.reason) : "");
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const activeBuilds = builds.filter((b) => b.status === "QUEUED" || b.status === "RUNNING").length;

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Overview</h1>
          <p>
            The current state of this workspace: projects, runs in flight, model spend and the
            knowledge captured from finished work.
          </p>
        </div>
        <div className="page-actions">
          <button className="btn-secondary btn-sm" onClick={load} disabled={loading}>
            {loading ? <span className="spinner" /> : null}
            Refresh
          </button>
          <Link className="btn btn-sm" href="/build">
            New build
          </Link>
        </div>
      </div>

      {error && (
        <div className="alert alert-warn">
          <div>
            <strong>Some panels could not load.</strong> {error}
          </div>
        </div>
      )}

      <div className="kpi-grid">
        <div className="kpi">
          <div className="kpi-label">Projects</div>
          <div className="kpi-value">{projects.length}</div>
          <div className="kpi-sub">{projects.length ? "workspace scope" : "none created yet"}</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Builds</div>
          <div className="kpi-value">{builds.length}</div>
          <div className="kpi-sub">{activeBuilds ? `${activeBuilds} in flight` : "idle"}</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Engineering runs</div>
          <div className="kpi-value">{runs.length}</div>
          <div className="kpi-sub">Mode B · existing repositories</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Model spend</div>
          <div className="kpi-value">{money(usage.cost_usd, 2)}</div>
          <div className="kpi-sub">
            {compact(usage.calls)} calls · {compact(usage.free_calls)} unbilled
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-head">
            <h2>Recent builds</h2>
            <Link className="small" href="/build">
              Open studio
            </Link>
          </div>
          {builds.length === 0 ? (
            <div className="empty">
              <strong>No builds yet</strong>
              <span>Describe an app in Build Studio and the pipeline will generate and verify it.</span>
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Build</th>
                    <th>Status</th>
                    <th className="num">Created</th>
                  </tr>
                </thead>
                <tbody>
                  {builds.slice(0, 6).map((build) => (
                    <tr key={build.id}>
                      <td>
                        <strong>{build.name}</strong>
                        {build.repo_url && (
                          <>
                            {" "}
                            <a className="small" href={build.repo_url} target="_blank" rel="noreferrer">
                              repo
                            </a>
                          </>
                        )}
                      </td>
                      <td>
                        <span className={badgeClass(build.status)}>{build.status}</span>
                      </td>
                      <td className="num small">{when(build.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-head">
            <h2>Knowledge captured</h2>
            <Link className="small" href="/knowledge">
              Browse
            </Link>
          </div>
          <div className="stats" style={{ marginTop: 0 }}>
            <div>
              <strong>{knowledge?.total ?? 0}</strong>
              <span>entries</span>
            </div>
            {Object.entries(knowledge?.by_kind ?? {}).map(([kind, count]) => (
              <div key={kind}>
                <strong>{count}</strong>
                <span>{kind}</span>
              </div>
            ))}
          </div>
          <p className="muted mb-0">
            Every finished build, engineering run and workflow writes a searchable record: what
            changed, what was verified, what failed.
          </p>
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Quick actions</h2>
          <span className="muted mb-0">Where people usually start</span>
        </div>
        <div className="row mt-0">
          <Link className="btn btn-secondary btn-sm" href="/projects">
            Create a project
          </Link>
          <Link className="btn btn-secondary btn-sm" href="/engineering">
            Connect a repository
          </Link>
          <Link className="btn btn-secondary btn-sm" href="/testing">
            Run a test suite
          </Link>
          <Link className="btn btn-secondary btn-sm" href="/security">
            Scan for issues
          </Link>
          <Link className="btn btn-secondary btn-sm" href="/devops">
            Deploy a build
          </Link>
        </div>
      </div>
    </div>
  );
}
