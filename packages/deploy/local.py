"""Local smoke deployment.

Starts the generated backend with uvicorn on a loopback port, waits for
``/health``, records the log output, then terminates the process group.

This is a *verification* step: it proves the app boots and answers, without
touching any external service. It is bounded in time and always cleaned up.
"""
from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from packages.deploy.base import DeploymentResult, resolve_backend_dir

BOOT_TIMEOUT_S = float(os.environ.get("DEVMIND_DEPLOY_BOOT_TIMEOUT", "40"))
KEEP_ALIVE_S = float(os.environ.get("DEVMIND_DEPLOY_KEEPALIVE", "0"))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LocalProvider:
    name = "local"

    def available(self) -> bool:
        return True

    def deploy(self, source_dir: str, *, environment: str, name: str,
               approve: bool = False) -> DeploymentResult:
        started = time.time()
        backend = resolve_backend_dir(source_dir)
        logs: list[str] = []
        if not backend:
            return DeploymentResult(False, self.name, environment, "blocked",
                                    detail="no backend/app/main.py found in this build")

        port = free_port()
        env = {
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", "/tmp"),
            "PYTHONPATH": backend,
            "PYTHONUNBUFFERED": "1",
            "DATABASE_URL": f"sqlite:///{os.path.join(backend, 'deploy.sqlite3')}",
            "CORS_ORIGINS": "http://localhost:3000",
            "APP_SECRET": "deploy-smoke-secret",
        }
        cmd = [sys.executable or "python3", "-m", "uvicorn", "app.main:app",
               "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"]
        logs.append(f"$ {' '.join(cmd)}  (cwd={backend})")

        proc = subprocess.Popen(cmd, cwd=backend, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, start_new_session=True)
        url = f"http://127.0.0.1:{port}"
        healthy = False
        health_body = ""
        try:
            deadline = time.time() + BOOT_TIMEOUT_S
            while time.time() < deadline:
                if proc.poll() is not None:
                    logs.append(f"process exited early with code {proc.returncode}")
                    break
                try:
                    with urllib.request.urlopen(f"{url}/health", timeout=2) as response:
                        health_body = response.read().decode()[:400]
                        healthy = response.status == 200
                        if healthy:
                            break
                except (urllib.error.URLError, ConnectionError, OSError):
                    time.sleep(0.3)
            logs.append(f"health: {health_body or 'no response'}")

            # Exercise the API once so the logs show a real request path.
            try:
                with urllib.request.urlopen(f"{url}/api/v1/meta", timeout=3) as response:
                    logs.append(f"GET /api/v1/meta -> {response.status}")
            except Exception as exc:  # noqa: BLE001
                logs.append(f"GET /api/v1/meta failed: {exc}")

            if KEEP_ALIVE_S:
                time.sleep(KEEP_ALIVE_S)
            return DeploymentResult(
                ok=healthy,
                provider=self.name,
                environment=environment,
                status="deployed" if healthy else "failed",
                url=url if healthy else "",
                duration_ms=int((time.time() - started) * 1000),
                logs=logs,
                detail="API booted and answered /health" if healthy else "API did not become healthy",
            )
        finally:
            self._stop(proc, logs)

    def _stop(self, proc: subprocess.Popen, logs: list[str]) -> None:
        if proc.poll() is not None:
            return
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            proc.wait(timeout=5)
            logs.append("process stopped (SIGTERM)")
        except Exception:  # noqa: BLE001
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                logs.append("process killed (SIGKILL)")
            except Exception:  # noqa: BLE001
                logs.append("process could not be stopped")
