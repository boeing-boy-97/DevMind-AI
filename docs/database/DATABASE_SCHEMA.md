# Database Schema (PostgreSQL / Supabase)
UUID PKs, workspace tenancy, FKs, indexes on workflow/project, RLS, encrypted secrets (vault, not agent-readable), audit logs, retention policies.
Tables: users, workspaces, workspace_members, projects, repositories, agents, workflows, agent_tasks, task_dependencies, agent_messages, tool_executions, artifacts, test_runs, bug_reports, security_findings, deployments, audit_logs + provider_credentials, model_usage, billing, workflow_checkpoints, webhook_deliveries.
See infrastructure/database/schema.sql for DDL.
