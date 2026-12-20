"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type KnowledgeEntry } from "../../lib/api";
import { badgeClass, errorText, when } from "../../lib/ui";

const KINDS = ["", "report", "decision", "note", "incident"];

export default function KnowledgeCenter() {
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("");
  const [entries, setEntries] = useState<KnowledgeEntry[]>([]);
  const [stats, setStats] = useState<{ total: number; by_kind: Record<string, number> } | null>(null);
  const [selected, setSelected] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState({ title: "", summary: "", body: "" });

  const load = useCallback(
    async (q = "", k = "") => {
      setBusy(true);
      setError("");
      try {
        const [result, s] = await Promise.all([api.knowledge(q, k), api.knowledgeStats()]);
        setEntries(result.entries);
        setStats(s);
      } catch (e) {
        setError(errorText(e));
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const open = async (id: string) => {
    try {
      setSelected(await api.knowledgeEntry(id));
    } catch (e) {
      setError(errorText(e));
    }
  };

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (draft.title.trim().length < 3) return;
    try {
      await api.addKnowledge({ ...draft, kind: "note", tags: ["manual"] });
      setDraft({ title: "", summary: "", body: "" });
      await load(query, kind);
    } catch (e) {
      setError(errorText(e));
    }
  };

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Knowledge Center</h1>
          <p>
            Build and engineering reports are captured automatically and become searchable memory:
            what was attempted, what broke, and what fixed it.
          </p>
        </div>
        <div className="page-actions">
          {stats && <span className="badge badge-info">{stats.total} entries</span>}
        </div>
      </div>

      <div className="card">
        <form
          className="field-row"
          onSubmit={(e) => {
            e.preventDefault();
            void load(query, kind);
          }}
        >
          <div style={{ gridColumn: "span 2" }}>
            <label htmlFor="knowledge-query">Search</label>
            <input
              id="knowledge-query"
              placeholder="reports, decisions, incidents, file names…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="knowledge-kind">Kind</label>
            <select
              id="knowledge-kind"
              value={kind}
              onChange={(e) => {
                setKind(e.target.value);
                void load(query, e.target.value);
              }}
            >
              {KINDS.map((k) => (
                <option key={k || "all"} value={k}>
                  {k || "all kinds"}
                </option>
              ))}
            </select>
          </div>
          <div>
            <button type="submit" disabled={busy}>
              {busy ? <span className="spinner" /> : null}
              Search
            </button>
          </div>
        </form>
        {stats && (
          <div className="chips mt-16">
            {Object.entries(stats.by_kind).map(([k, count]) => (
              <span className="tag" key={k}>
                {k} · {count}
              </span>
            ))}
          </div>
        )}
        {error && (
          <div className="alert alert-danger mt-16">
            <div>
              <strong>Search failed.</strong> {error}
            </div>
          </div>
        )}
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-head">
            <h2>Entries</h2>
            <span className="muted mb-0">{entries.length} shown</span>
          </div>
          {entries.length === 0 ? (
            <div className="empty">
              <strong>Nothing captured yet</strong>
              <span>Run a build or an engineering task — its report lands here automatically.</span>
            </div>
          ) : (
            <ul className="entries">
              {entries.map((entry) => (
                <li key={entry.id}>
                  <button
                    className={selected?.id === entry.id ? "entry on" : "entry"}
                    onClick={() => open(entry.id)}
                  >
                    <span className="inline">
                      <span className={badgeClass(entry.kind)}>{entry.kind}</span>
                      <span className="entry-title">{entry.title}</span>
                    </span>
                    {entry.summary && <div className="entry-meta">{entry.summary.slice(0, 160)}</div>}
                    {entry.tags?.length > 0 && (
                      <div className="tags">
                        {entry.tags.map((tag) => (
                          <span key={tag} className="tag">
                            {tag}
                          </span>
                        ))}
                      </div>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="stack">
          {selected ? (
            <div className="card">
              <div className="card-head">
                <h2>{selected.title}</h2>
                <span className={badgeClass(selected.kind)}>{selected.kind}</span>
              </div>
              <p className="muted">{selected.summary}</p>
              <p className="small mb-0">
                captured {when(selected.created_at)} · id <span className="mono">{selected.id.slice(0, 8)}</span>
              </p>
              <details>
                <summary>Full record</summary>
                <pre>{JSON.stringify(selected.content, null, 2).slice(0, 6000)}</pre>
              </details>
            </div>
          ) : (
            <div className="card">
              <div className="empty">
                <strong>Select an entry</strong>
                <span>The full report opens here without leaving the list.</span>
              </div>
            </div>
          )}

          <div className="card">
            <h2>Add a note</h2>
            <form onSubmit={save}>
              <label htmlFor="note-title">Title</label>
              <input
                id="note-title"
                placeholder="Why we chose SQLite for development"
                value={draft.title}
                onChange={(e) => setDraft({ ...draft, title: e.target.value })}
              />
              <label htmlFor="note-summary">Summary</label>
              <textarea
                id="note-summary"
                rows={2}
                placeholder="One line a future teammate can search for"
                value={draft.summary}
                onChange={(e) => setDraft({ ...draft, summary: e.target.value })}
              />
              <label htmlFor="note-body">Details</label>
              <textarea
                id="note-body"
                rows={4}
                placeholder="Decisions, trade-offs, links"
                value={draft.body}
                onChange={(e) => setDraft({ ...draft, body: e.target.value })}
              />
              <div className="row">
                <button type="submit" disabled={draft.title.trim().length < 3}>
                  Save note
                </button>
                <span className="small">Notes are searchable alongside machine reports.</span>
              </div>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
