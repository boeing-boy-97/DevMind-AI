"use client";
import { useEffect, useState } from "react";
import { api, KnowledgeEntry } from "../../lib/api";

export default function Knowledge() {
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("");
  const [entries, setEntries] = useState<KnowledgeEntry[]>([]);
  const [stats, setStats] = useState<{ total: number; by_kind: Record<string, number> } | null>(null);
  const [selected, setSelected] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState({ title: "", summary: "", body: "" });

  const load = async (q = query, k = kind) => {
    setBusy(true); setError("");
    try {
      const [result, s] = await Promise.all([api.knowledge(q, k), api.knowledgeStats()]);
      setEntries(result.entries);
      setStats(s);
    } catch (e: any) { setError(e?.message?.slice(0, 200) || "Search failed"); }
    finally { setBusy(false); }
  };

  useEffect(() => { void load("", ""); }, []);

  const open = async (id: string) => {
    try { setSelected(await api.knowledgeEntry(id)); }
    catch (e: any) { setError(e?.message?.slice(0, 200) || "Unable to open entry"); }
  };

  const save = async () => {
    if (draft.title.trim().length < 3) return;
    await api.addKnowledge({ ...draft, kind: "note", tags: ["manual"] });
    setDraft({ title: "", summary: "", body: "" });
    await load();
  };

  return (
    <div>
      <h1>Knowledge Center</h1>
      <p className="muted">
        Every engineering and build report is captured automatically and becomes searchable memory —
        what was attempted, what broke, and what fixed it.
      </p>

      <div className="card">
        <div className="row" style={{ alignItems: "center" }}>
          <input placeholder="Search reports, decisions, incidents…" value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && load()}
            style={{ flex: 1 }} />
          <select value={kind} onChange={(e) => { setKind(e.target.value); void load(query, e.target.value); }}
            style={{ maxWidth: 160 }}>
            <option value="">all kinds</option>
            <option value="report">reports</option>
            <option value="decision">decisions</option>
            <option value="note">notes</option>
            <option value="incident">incidents</option>
          </select>
          <button onClick={() => load()} disabled={busy}>{busy ? "Searching…" : "Search"}</button>
        </div>
        {stats && <p className="muted" style={{ marginTop: 10 }}>
          {stats.total} entries · {Object.entries(stats.by_kind).map(([k, v]) => `${k}: ${v}`).join(" · ") || "none yet"}
        </p>}
        {error && <p style={{ color: "#dc2626" }}>{error}</p>}
      </div>

      <div className="card">
        <h2>Entries {entries.length > 0 && <span className="muted">({entries.length})</span>}</h2>
        {entries.length === 0 && (
          <p className="muted">Nothing yet — run a build or engineering task and its report lands here.</p>
        )}
        <ul className="entries">
          {entries.map((entry) => (
            <li key={entry.id}>
              <button className="entry" onClick={() => open(entry.id)}>
                <span className="badge">{entry.kind}</span> <strong>{entry.title}</strong>
                <div className="muted">{entry.summary?.slice(0, 180)}</div>
                <div className="tags">{entry.tags?.map((t) => <span key={t} className="tag">{t}</span>)}</div>
              </button>
            </li>
          ))}
        </ul>
      </div>

      {selected && (
        <div className="card">
          <h2>{selected.title}</h2>
          <p>{selected.summary}</p>
          {selected.content?.report && <p className="muted">{selected.content.report}</p>}
          <details>
            <summary>Full record</summary>
            <pre>{JSON.stringify(selected.content, null, 2).slice(0, 6000)}</pre>
          </details>
        </div>
      )}

      <div className="card">
        <h2>Add a note</h2>
        <input placeholder="Title" value={draft.title}
          onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
        <textarea rows={2} placeholder="One-line summary" value={draft.summary}
          onChange={(e) => setDraft({ ...draft, summary: e.target.value })} style={{ marginTop: 8 }} />
        <textarea rows={4} placeholder="Details — decisions, trade-offs, links" value={draft.body}
          onChange={(e) => setDraft({ ...draft, body: e.target.value })} style={{ marginTop: 8 }} />
        <button onClick={save} disabled={draft.title.trim().length < 3} style={{ marginTop: 8 }}>
          Save note
        </button>
      </div>
    </div>
  );
}
