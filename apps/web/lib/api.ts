const BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function req<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  const r = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    ...opts,
  });
  const text = await r.text();
  if (!r.ok) {
    let message = text;
    try {
      const parsed = JSON.parse(text);
      message = parsed?.detail || parsed?.message || text;
    } catch {
      /* non-JSON error body — keep the raw text */
    }
    if (r.status === 429) {
      const retry = r.headers.get("Retry-After");
      message = `${message}${retry ? ` — retry in ${retry}s` : ""}`;
    }
    throw new ApiError(message || `Request failed (${r.status})`, r.status);
  }
  return text ? JSON.parse(text) : ({} as T);
}

export type Project = { id: string; name: string; mode: string; status: string; description: string };
export type Finding = { rule: string; severity: string; title: string; file: string; line: number; evidence: string; remediation: string };
export type Analysis = {
  file_count: number; loc: number; summary: string; primary_language: string;
  frameworks: string[]; dependencies: string[]; routes: { method: string; path: string; file: string }[];
  tests: { frameworks: string[]; has_tests: boolean; python_test_files: number; js_test_files: number };
  risk_signals: { code: string; severity: string; message: string; file: string; hits: number }[];
};
export type ScanReport = {
  files_scanned: number; findings: Finding[]; counts: Record<string, number>;
  score: number; grade: string; passed: boolean; summary: string;
};
export type TestReport = {
  ran: boolean; ok?: boolean; passed: number; failed: number; errors: number;
  framework?: string; command?: string; failures: { test: string; message: string; location: string }[];
  output_tail?: string; bootstrap?: { ecosystem: string; ok: boolean };
};
export type KnowledgeEntry = {
  id: string; kind: string; title: string; summary: string; tags: string[];
  project_id?: string; source_id?: string; created_at?: string;
};
export type EngineeringRun = {
  id: string; status: string; repo_url: string; objective: string; pr_url: string;
  report: {
    status?: string; report?: string; steps?: { step: string; status: string; detail: string }[];
    analysis?: Analysis; verification?: { tests: TestReport; security: ScanReport };
    changed_files?: string[]; pull_request?: { url: string; number: number; simulated: boolean };
    repair_attempts?: number; cost_usd?: number; duration_ms?: number; errors?: string[];
  };
};

export type StreamEvent = { type: string; [key: string]: any };

/** Subscribe to a run's live activity stream (SSE). Returns an unsubscribe function. */
export function streamEvents(channel: string, onEvent: (e: StreamEvent) => void,
                            kind: "engineering" | "workflow" | "build" = "engineering") {
  const url = kind === "engineering"
    ? `${BASE}/engineering/runs/${channel}/events`
    : kind === "build"
    ? `${BASE}/builds/${channel}/events`
    : `${BASE}/workflows/${channel}/events`;
  const source = new EventSource(url);
  source.onmessage = (message) => {
    try {
      const parsed = JSON.parse(message.data);
      if (parsed && parsed.type) onEvent(parsed);
    } catch { /* ignore malformed frame */ }
  };
  source.addEventListener("done", () => source.close());
  source.onerror = () => source.close();
  return () => source.close();
}

export const api = {
  projects: () => req<Project[]>("/projects"),
  createProject: (name: string, mode = "build") =>
    req<Project>("/projects", { method: "POST", body: JSON.stringify({ name, mode }) }),
  agents: () => req<any[]>("/agents"),
  workflow: (id: string) => req<{ id: string; status: string; state: any }>(`/workflows/${id}`),
  runWorkflow: (project_id: string, objective: string, mode = "build") =>
    req("/workflows", { method: "POST", body: JSON.stringify({ project_id, objective, mode }) }),
  connectRepo: (project_id: string, repo_url: string) =>
    req("/repositories/connect", { method: "POST", body: JSON.stringify({ project_id, repo_url }) }),
  analyseRepo: (repo_url: string, project_id?: string) =>
    req<Analysis>("/repositories/analyse", { method: "POST", body: JSON.stringify({ repo_url, project_id }) }),
  runTests: (body: { project_id?: string; repo_url?: string; path?: string }) =>
    req<TestReport>("/testing/run", { method: "POST", body: JSON.stringify(body) }),
  debug: (error: string, path?: string) =>
    req("/debugging/analyse", { method: "POST", body: JSON.stringify({ error, path }) }),
  securityScan: (body: { path?: string; repo_url?: string } = {}) =>
    req<ScanReport>("/security/scan", { method: "POST", body: JSON.stringify(body) }),
  startEngineeringRun: (repo_url: string, objective: string, opts: { project_id?: string; open_pr?: boolean } = {}) =>
    req<{ id: string; status: string }>("/engineering/runs", {
      method: "POST",
      body: JSON.stringify({ repo_url, objective, open_pr: opts.open_pr ?? true, project_id: opts.project_id }),
    }),
  engineeringRuns: () => req<{ id: string; status: string; repo_url: string; objective: string; pr_url: string }[]>("/engineering/runs"),
  engineeringRun: (id: string) => req<EngineeringRun>(`/engineering/runs/${id}`),
  startBuild: (body: { name: string; description?: string; features?: string[]; resources?: string[]; publish?: boolean; project_id?: string }) =>
    req<{ id: string; status: string; name: string }>("/builds", { method: "POST", body: JSON.stringify(body) }),
  builds: () => req<{ id: string; name: string; status: string; repo_url: string }[]>("/builds"),
  build: (id: string) => req<any>(`/builds/${id}`),
  buildFiles: (id: string) => req<{ count: number; files: { path: string; content: string; language: string; size: number }[] }>(`/builds/${id}/files`),
  deployProviders: () => req<Record<string, { available: boolean; label: string; detail: string }>>("/deployments/providers"),
  deployments: () => req<any[]>("/deployments"),
  deployment: (id: string) => req<any>(`/deployments/${id}`),
  deploy: (body: { build_id: string; environment: string; provider: string; approve?: boolean }) =>
    req<any>("/deployments", { method: "POST", body: JSON.stringify(body) }),
  usage: () => req<{
    plan: string;
    cost_usd: number;
    calls: number;
    quota_usd: number;
    remaining_usd: number;
    live_session: { cost_usd: number; calls: number };
  }>("/billing/usage"),
  usageSummary: () => req<any>("/usage/summary"),
  usageCalls: (limit = 50) => req<any[]>(`/usage/calls?limit=${limit}`),
  knowledge: (q = "", kind = "") =>
    req<{ query: string; count: number; entries: KnowledgeEntry[] }>(
      `/knowledge?q=${encodeURIComponent(q)}${kind ? `&kind=${kind}` : ""}`),
  knowledgeEntry: (id: string) => req<any>(`/knowledge/${id}`),
  knowledgeStats: () => req<{ total: number; by_kind: Record<string, number> }>("/knowledge/stats"),
  addKnowledge: (body: { title: string; summary?: string; body?: string; kind?: string; tags?: string[] }) =>
    req("/knowledge", { method: "POST", body: JSON.stringify(body) }),
  secrets: () => req<{
    secrets: { name: string; key_id: string; fingerprint: string; updated_at: string }[];
    count: number;
    vault: { active_key: string | null; key_ids: string[]; previous_keys?: string[]; rotation_pending: boolean };
    stale: string[];
  }>("/secrets"),
  putSecret: (name: string, value: string) =>
    req<{ name: string; key_id: string; fingerprint: string; updated_at: string }>("/secrets", {
      method: "POST",
      body: JSON.stringify({ name, value }),
    }),
  deleteSecret: (name: string) =>
    req<{ deleted: string }>(`/secrets/${encodeURIComponent(name)}`, { method: "DELETE" }),
  rotateSecrets: () =>
    req<{ rotated: number; failed: string[]; active_key: string; remaining_stale: number }>(
      "/secrets/rotate",
      { method: "POST" },
    ),
  systemStatus: () => req<{
    auth: { mode: string; strict_isolation: boolean; role: string; tenant: string };
    vault: { configured: boolean; active_key: string | null; rotation_pending: boolean };
    limits: { keys: number; blocked: number; rules: Record<string, number> };
    streams: { max_per_identity: number; active: number };
    telemetry: { calls: number; cost_usd: number };
  }>("/system/status"),
};
