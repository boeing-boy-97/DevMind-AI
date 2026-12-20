# Deployment
Frontend Vercel, FastAPI cloud containers, Workers dedicated containers, Postgres, Managed Redis, S3-compatible storage, Isolated sandbox provider, OpenTelemetry+Sentry, Custom domain.
Envs: DEV → STAGING → PROD (separate creds/storage/auth/sandbox/logs).
CI/CD: Push → GitHub Actions → Lint/TypeCheck → Unit → Integration → Security scans → Build → Deploy Staging → Smoke/E2E → Approval → Prod → Health monitoring. Releases traceable to commit+artifact+report.


## Deployment providers (implemented)

| Provider | Requires | What it does | Safety |
|---|---|---|---|
| `local` | nothing | boots the generated FastAPI app on a loopback port, waits for `/health`, calls `/api/v1/meta`, captures logs, then stops it (SIGTERM → SIGKILL) | loopback only, bounded boot timeout, process group always killed |
| `vercel` | `VERCEL_TOKEN` | resolves/creates the project and creates a deployment; returns the preview URL | **dry-run plan** without a token; production requires `approve: true` |

Policy enforced in `packages/deploy/service.py`, not in the UI:

- unknown environment/provider → `blocked` with a reason
- `production` → `approval_required` unless the caller passes `approve: true`
- the build must be `COMPLETED` before any deployment is attempted

The local provider is a *verification* step (does the generated app actually boot and
answer?) rather than a hosting service. Connecting a real host requires credentials the
operator supplies.
