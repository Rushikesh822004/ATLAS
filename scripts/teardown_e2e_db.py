"""
ATLAS — E2E Test Database Teardown & Cleanup
Safely removes only the temporary E2E database files after Playwright test execution.
Enforces a hard fail-closed guardrail preventing any deletion of data/atlas_persistent.db.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
E2E_DB_FILE = ROOT_DIR / "data" / "e2e_test_temp.db"

# ─────────────────────────────────────────────────────────────────────────────
# FAIL-CLOSED CLEANUP GUARDRAIL (Requirement 2)
# ─────────────────────────────────────────────────────────────────────────────
if "atlas_persistent" in str(E2E_DB_FILE).lower():
    sys.stderr.write("FATAL SAFETY ERROR: Cleanup script target matches persistent DB name!\n")
    sys.exit(1)

import time

cleaned = []
for ext in ["", "-wal", "-shm"]:
    p = Path(f"{E2E_DB_FILE}{ext}")
    if p.exists():
        for _ in range(5):
            try:
                p.unlink()
                cleaned.append(p.name)
                break
            except Exception:
                time.sleep(0.3)

print(f"✓ Isolated temporary E2E database cleaned up ({len(cleaned)} files removed: {cleaned}).")
