#!/usr/bin/env python3
"""Smoke-run all read-only / --dry-run Python and TypeScript examples against env base URLs.

Respects:
  KAIROS_EXECUTION_URL    (default https://execution.kairos.trade)
  KAIROS_MARKET_DATA_URL  (default https://md.kairos.trade)
  KAIROS_DATA_URL         (default https://data.kairos.trade)
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_DIR = ROOT / "examples" / "python"
TS_DIR = ROOT / "examples" / "typescript"


def run_step(label: str, cmd: list[str], cwd: Path, env: dict[str, str]) -> None:
    print(f"==> {label}")
    res = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True)
    if res.stdout:
        for line in res.stdout.strip().splitlines()[:8]:
            print(f"    {line}")
    if res.returncode != 0:
        print(res.stderr, file=sys.stderr)
        raise RuntimeError(f"{label} failed (exit {res.returncode})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable, help="Python interpreter for Python examples")
    parser.add_argument("--skip-python", action="store_true")
    parser.add_argument("--skip-typescript", action="store_true")
    args = parser.parse_args()

    env = os.environ.copy()
    py_exe = str(Path(args.python).resolve()) if "/" in args.python else args.python

    if not args.skip_python:
        run_step("Python: verify_webhook.py", [py_exe, "verify_webhook.py"], PY_DIR, env)
        run_step("Python: data_markets.py", [py_exe, "data_markets.py", "--limit", "2"], PY_DIR, env)
        run_step("Python: v3_wallet_order.py --dry-run", [py_exe, "v3_wallet_order.py", "--dry-run"], PY_DIR, env)
        run_step("Python: quickstart.py --dry-run", [py_exe, "quickstart.py", "--dry-run"], PY_DIR, env)

    if not args.skip_typescript:
        run_step("TypeScript: typecheck", ["npm", "run", "typecheck"], TS_DIR, env)
        run_step("TypeScript: verify-webhook", ["npm", "run", "verify-webhook"], TS_DIR, env)
        run_step("TypeScript: data-markets", ["npm", "run", "data-markets"], TS_DIR, env)
        run_step("TypeScript: v3-wallet --dry-run", ["npm", "run", "v3-wallet", "--", "--dry-run"], TS_DIR, env)
        run_step("TypeScript: quickstart --dry-run", ["npm", "run", "quickstart", "--", "--dry-run"], TS_DIR, env)

    print("\nAll smoke checks PASSED.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit(f"Smoke runner failed: {exc}")
