/** Presentation helpers shared by pages — one source of truth for status tone. */

const TONES = ["badge-success", "badge-warn", "badge-danger", "badge-info", "badge-violet"];

const SUCCESS = new Set([
  "completed", "deployed", "passed", "ok", "healthy", "done", "merged", "active", "verified",
]);
const WARN = new Set([
  "queued", "running", "pending", "dry_run", "blocked", "approval_required", "waiting",
  "fallback", "partial",
]);
const DANGER = new Set(["failed", "error", "cancelled", "canceled", "critical", "high", "unhealthy"]);
const INFO = new Set(["build", "engineer", "note", "preview", "info", "low"]);
const VIOLET = new Set(["decision", "incident", "report", "runbook"]);

/** Map a run status / finding severity / kind to a badge class. */
export function tone(value: unknown): string {
  const key = String(value ?? "").toLowerCase();
  if (SUCCESS.has(key)) return TONES[0];
  if (WARN.has(key)) return TONES[1];
  if (DANGER.has(key)) return TONES[2];
  if (INFO.has(key)) return TONES[3];
  if (VIOLET.has(key)) return TONES[4];
  return "badge";
}

export function badgeClass(value: unknown): string {
  return `badge ${tone(value)}`;
}

export function money(value: unknown, digits = 4): string {
  const n = Number(value ?? 0);
  return `$${(Number.isFinite(n) ? n : 0).toFixed(digits)}`;
}

export function compact(value: unknown): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return "0";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
}

export function when(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const diff = Date.now() - d.getTime();
  const mins = Math.round(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function errorText(e: unknown): string {
  const message = e instanceof Error ? e.message : String(e);
  try {
    const parsed = JSON.parse(message);
    return parsed?.detail || parsed?.error || message;
  } catch {
    return message;
  }
}
