"""
Isolated Playwright E2E runner for Windows.
Starts isolated E2E backend (port 8085, data/e2e_test_temp.db) and Vite frontend (port 3005),
runs the full Playwright suite, and tears down both servers and temp DB cleanly.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"


def wait_ready(url: str, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=2.0)
            if r.status_code < 500:
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Server did not become ready at {url}")


def main() -> int:
    env = os.environ.copy()
    env["DATABASE_URL"] = "sqlite+aiosqlite:///D:/ATLAS/data/e2e_test_temp.db"
    env["PORT"] = "8085"
    env["ATLAS_E2E_MODE"] = "1"
    env["ATLAS_TESTING"] = "1"
    env["ATLAS_PW_MANAGED"] = "1"
    env["CORS_ORIGINS"] = '["http://localhost:3000","http://127.0.0.1:3000","http://localhost:3005","http://127.0.0.1:3005"]'
    env["VITE_API_URL"] = ""
    env["VITE_PROXY_TARGET"] = "http://127.0.0.1:8085"

    # 1. Seed isolated temp DB
    subprocess.run([str(VENV_PY), str(ROOT / "scripts" / "setup_e2e_db.py")], cwd=ROOT, env=env, check=True)

    backend_proc = subprocess.Popen(
        [str(VENV_PY), str(ROOT / "scripts" / "start_e2e_backend.py")],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    vite_proc = subprocess.Popen(
        ["node", "node_modules/vite/bin/vite.js", "--port", "3005", "--host", "127.0.0.1"],
        cwd=FRONTEND,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_ready("http://127.0.0.1:8085/api/v1/health", 30.0)
        wait_ready("http://127.0.0.1:3005", 30.0)

        pw_args = ["node", "node_modules/@playwright/test/cli.js", "test"] + sys.argv[1:]
        result = subprocess.run(pw_args, cwd=FRONTEND, env=env)
        return result.returncode
    finally:
        for p in (vite_proc, backend_proc):
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        subprocess.run([str(VENV_PY), str(ROOT / "scripts" / "teardown_e2e_db.py")], cwd=ROOT, env=env)


if __name__ == "__main__":
    sys.exit(main())
