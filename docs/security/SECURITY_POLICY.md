# Security Policy
Layers: Auth (sessions/OAuth), Authz (workspace/project RBAC), API (validation/rate limits), Repo (scoped GitHub perms), Secrets (encrypted vault), Exec (disposable sandbox), Network (deny-by-default egress), DB (tenant isolation/RLS), AI (prompt-injection defences), Audit (immutable logs), Deploy (explicit release policies).
Permission levels: L1 Autonomous dev (read/edit/test/branch in workspace), L2 Controlled external (PRs, approved deps, deploy config per policy), L3 Sensitive (prod deploy, destructive migrations, credential changes → explicit approval).
Never unrestricted access. Logs must not expose secrets.
