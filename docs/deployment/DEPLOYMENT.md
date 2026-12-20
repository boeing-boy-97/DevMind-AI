# Deployment
Frontend Vercel, FastAPI cloud containers, Workers dedicated containers, Postgres, Managed Redis, S3-compatible storage, Isolated sandbox provider, OpenTelemetry+Sentry, Custom domain.
Envs: DEV → STAGING → PROD (separate creds/storage/auth/sandbox/logs).
CI/CD: Push → GitHub Actions → Lint/TypeCheck → Unit → Integration → Security scans → Build → Deploy Staging → Smoke/E2E → Approval → Prod → Health monitoring. Releases traceable to commit+artifact+report.
