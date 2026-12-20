"use client";
import { useState } from "react";
import { api } from "../../lib/api";

export default function Debugging() {
  const [trace, setTrace] = useState("");
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const analyse = async () => {
    setBusy(true); setError("");
    try { setResult(await api.debug(trace)); }
    catch (e: any) { setError(e?.message?.slice(0, 300) || "Analysis failed"); }
    finally { setBusy(false); }
  };

  return (
    <div>
      <h1>Debug Center</h1>
      <p className="muted">Paste a stack trace or failing test output. DevMind parses the frames, opens the suspect file and produces a root-cause analysis with a minimal patch.</p>
      <div className="card">
        <textarea rows={10} value={trace} onChange={(e) => setTrace(e.target.value)}
          placeholder={'Traceback (most recent call last):\n  File "/app/service.py", line 42, in run\n    x = 1 / 0\nZeroDivisionError: division by zero'} />
        <button onClick={analyse} disabled={busy || trace.trim().length < 10}>{busy ? "Analysing…" : "Analyse trace"}</button>
        {error && <p style={{ color: "var(--red)" }}>{error}</p>}
      </div>
      {result && (
        <div className="card">
          <h2>Root cause</h2>
          <p><strong>{result.analysis?.error_type}</strong>: {result.analysis?.message}</p>
          <p>Suspect: <code>{result.analysis?.suspect_file}:{result.analysis?.suspect_line}</code></p>
          <details><summary>Frames ({result.analysis?.frames?.length ?? 0})</summary>
            <ol>{result.analysis?.frames?.map((f: any, i: number) => (
              <li key={i}><code>{f.file}:{f.line}</code> {f.function}</li>))}</ol>
          </details>
          <h3>Analysis</h3>
          <pre>{result.summary}</pre>
        </div>
      )}
    </div>
  );
}
