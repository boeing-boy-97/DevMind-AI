# Sandbox Design
Agent → Policy Gateway (validate cmd/perms/budget) → Ephemeral isolated sandbox (FS/process/network policy) → Evidence (logs/exit codes/artifacts/test results).
Requirements: ephemeral FS, CPU/RAM/disk limits, timeout, process isolation, network restrictions, secret isolation, cleanup, monitoring. Evaluate Firecracker microVMs / gVisor; MVP via managed cloud sandbox.
Git: isolated branches/worktrees per agent (devmind/workflow-001 → agent/frontend, agent/backend, agent/database → integration → verified-release). Integration agent resolves conflicts.
