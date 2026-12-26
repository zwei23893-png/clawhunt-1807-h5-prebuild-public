#!/usr/bin/env python3
"""Run the full prebuild test suite with one command.

Requires the mock (port 8000) and the H5 frontend (port 5173) to be running,
e.g. from `docker compose up -d --build` in the project root.
"""
import os
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
root = TESTS.parent


def run(script, env=None):
    print(f"\n=== python {script.name} ===")
    return subprocess.run([sys.executable, str(script)], cwd=root, env=env).returncode


def main():
    rc = run(TESTS / "api_contract_test.py")
    if rc:
        return rc
    env = os.environ.copy()
    env.setdefault("E2E_BASE_URL", "http://127.0.0.1:5173")
    return run(TESTS / "e2e.py", env)


if __name__ == "__main__":
    raise SystemExit(main())
