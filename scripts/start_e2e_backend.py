"""
ATLAS — Dedicated Isolated E2E Backend Server
Runs an isolated backend instance on a dedicated test port (default 8085)
backed strictly by a dedicated temporary test database.
Enforces a hard fail-closed guardrail preventing any connection to data/atlas_persistent.db.
"""
from __future__ import annotations

import os
import socket
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# ─────────────────────────────────────────────────────────────────────────────
# FAIL-CLOSED E2E DATABASE GUARDRAIL (Requirement 2)
# ─────────────────────────────────────────────────────────────────────────────
db_url = os.environ.get("DATABASE_URL", "")
clean_db = db_url.split(":///")[-1].split("?")[0].replace("\\", "/").lower()

if not db_url or "atlas_persistent.db" in clean_db:
    sys.stderr.write(
        "\n" + "!" * 80 + "\n"
        "FATAL E2E ISOLATION VIOLATION:\n"
        "E2E test suite attempted to boot against data/atlas_persistent.db!\n"
        f"Configured DATABASE_URL was: '{db_url}'\n"
        "Playwright is strictly forbidden from mutating the persistent demo database.\n"
        + "!" * 80 + "\n\n"
    )
    sys.stderr.flush()
    sys.exit(1)

# Ensure PORT is isolated (default 8085)
test_port = int(os.environ.get("PORT", "8085"))
os.environ["PORT"] = str(test_port)
os.environ["ATLAS_TESTING"] = "1"
os.environ["ATLAS_E2E_MODE"] = "1"

import uvicorn
from app.core.config import get_settings


def is_port_available(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex((host, port)) != 0


def main():
    settings = get_settings()
    host = settings.HOST
    port = test_port

    if not is_port_available(host, port):
        print(f"\n[ATLAS E2E ERROR] Test port {host}:{port} is already in use.")
        sys.exit(1)

    print("\n" + "=" * 66)
    print(" ATLAS — Dedicated Isolated E2E Test Server Online")
    print(f" Port:          {port}")
    print(f" Test DB:       {clean_db}")
    print(f" Persistence:   ISOLATED (atlas_persistent.db PROTECTED)")
    print("=" * 66 + "\n")

    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=False,
        log_level="warning",
    )


if __name__ == "__main__":
    main()

