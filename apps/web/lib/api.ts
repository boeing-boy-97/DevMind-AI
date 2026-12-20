const BASE = "/api/v1";
async function req(path: string, opts: RequestInit = {}) {
  const r = await fetch(BASE + path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
export const api = {
  projects: () => req("/projects"),
  createProject: (name: string, mode = "build") => req("/projects", { method: "POST", body: JSON.stringify({ name, mode }) }),
  agents: () => req("/agents"),
  runWorkflow: (project_id: string, objective: string, mode = "build") => req("/workflows", { method: "POST", body: JSON.stringify({ project_id, objective, mode }) }),
  connectRepo: (project_id: string, repo_url: string) => req("/repositories/connect", { method: "POST", body: JSON.stringify({ project_id, repo_url }) }),
  runTests: (project_id: string) => req("/testing/run", { method: "POST", body: JSON.stringify({ project_id }) }),
  debug: (error: string) => req("/debugging/analyse", { method: "POST", body: JSON.stringify({ error }) }),
  deploy: (environment: string) => req("/deployments", { method: "POST", body: JSON.stringify({ environment }) }),
  usage: () => req("/billing/usage"),
};
