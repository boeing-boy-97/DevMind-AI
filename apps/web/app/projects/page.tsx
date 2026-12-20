"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, type Project } from "../../lib/api";
import { badgeClass, errorText } from "../../lib/ui";

export default function Projects() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [name, setName] = useState("");
  const [mode, setMode] = useState("build");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setProjects(await api.projects());
      setError("");
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const create = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api.createProject(name.trim(), mode);
      setName("");
      await load();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Projects</h1>
          <p>
            A project is the container for a repository, its runs and the knowledge they produce.
            Choose Mode A to generate something new, Mode B to work on an existing codebase.
          </p>
        </div>
      </div>

      <div className="card">
        <h2>New project</h2>
        <form onSubmit={create}>
          <div className="field-row">
            <div>
              <label htmlFor="project-name">Name</label>
              <input
                id="project-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Billing service"
                autoComplete="off"
              />
            </div>
            <div>
              <label htmlFor="project-mode">Mode</label>
              <select id="project-mode" value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="build">Mode A — build new</option>
                <option value="engineer">Mode B — engineer existing</option>
              </select>
            </div>
            <div>
              <button type="submit" disabled={busy || !name.trim()}>
                {busy ? <span className="spinner" /> : null}
                Create project
              </button>
            </div>
          </div>
        </form>
        {error && (
          <div className="alert alert-danger mt-16">
            <div>
              <strong>Request failed.</strong> {error}
            </div>
          </div>
        )}
      </div>

      <div className="card">
        <div className="card-head">
          <h2>All projects</h2>
          <span className="badge">{projects.length}</span>
        </div>
        {loading ? (
          <p className="muted">Loading…</p>
        ) : projects.length === 0 ? (
          <div className="empty">
            <strong>No projects yet</strong>
            <span>Create one above, or start directly from Build Studio.</span>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Mode</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {projects.map((project) => (
                  <tr key={project.id}>
                    <td>
                      <strong>{project.name}</strong>
                      {project.description && <div className="small">{project.description}</div>}
                    </td>
                    <td>
                      <span className="badge">
                        {project.mode === "engineer" ? "Mode B" : "Mode A"}
                      </span>
                    </td>
                    <td>
                      <span className={badgeClass(project.status)}>{project.status}</span>
                    </td>
                    <td className="num">
                      <Link
                        className="btn btn-ghost btn-sm"
                        href={project.mode === "engineer" ? "/engineering" : "/build"}
                      >
                        Open
                      </Link>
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
