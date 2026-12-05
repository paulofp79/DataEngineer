"""Phase 0 verification: check that the credentials in .env work on both sides.

Checks:
  1. Required variables are set in .env (values are never printed).
  2. The Databricks service principal can get an OAuth token from the workspace.
  3. The Oracle user can connect, and the database reports its version.

Output goes to the console and to results/00-prerequisites-<UTC date>.txt.

Usage:
    python scripts/check_prereqs.py
"""

from __future__ import annotations

import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "results"

DATABRICKS_VARS = ["DATABRICKS_HOST", "DATABRICKS_CLIENT_ID", "DATABRICKS_CLIENT_SECRET"]
ORACLE_VARS = ["ORACLE_USER", "ORACLE_PASSWORD", "ORACLE_DSN"]


def missing(names: list[str]) -> list[str]:
    return [n for n in names if not os.getenv(n)]


def check_databricks() -> tuple[str, str]:
    gaps = missing(DATABRICKS_VARS)
    if gaps:
        return "SKIP", f"missing in .env: {', '.join(gaps)}"

    host = os.environ["DATABRICKS_HOST"].removeprefix("https://").rstrip("/")
    try:
        resp = requests.post(
            f"https://{host}/oidc/v1/token",
            auth=(os.environ["DATABRICKS_CLIENT_ID"], os.environ["DATABRICKS_CLIENT_SECRET"]),
            data={"grant_type": "client_credentials", "scope": "all-apis"},
            timeout=30,
        )
    except requests.RequestException as exc:
        return "FAIL", f"could not reach https://{host}/oidc/v1/token: {exc.__class__.__name__}: {exc}"
    if resp.status_code != 200:
        # The error body from the token endpoint holds no secrets.
        return "FAIL", f"token endpoint returned HTTP {resp.status_code}: {resp.text[:300]}"
    expires = resp.json().get("expires_in")
    return "PASS", f"OAuth token issued for the service principal (expires_in={expires}s)"


def check_oracle() -> tuple[str, str]:
    gaps = missing(ORACLE_VARS)
    if gaps:
        return "SKIP", f"missing in .env: {', '.join(gaps)}"

    import oracledb  # thin mode by default

    params = {
        "user": os.environ["ORACLE_USER"],
        "password": os.environ["ORACLE_PASSWORD"],
        "dsn": os.environ["ORACLE_DSN"],
    }
    wallet = os.getenv("ORACLE_WALLET_DIR")
    if wallet:
        params.update(
            config_dir=wallet,
            wallet_location=wallet,
            wallet_password=os.getenv("ORACLE_WALLET_PASSWORD"),
        )

    try:
        with oracledb.connect(**params) as conn, conn.cursor() as cur:
            cur.execute("select sys_context('USERENV', 'CURRENT_USER') from dual")
            user = cur.fetchone()[0]
            # Reading V$VERSION may need a grant for a dedicated demo user.
            # conn.version comes from the connection handshake and needs none.
            try:
                cur.execute("select banner_full from v$version")
                version = " ".join(cur.fetchone()[0].split())
            except oracledb.Error:
                version = f"Oracle Database {conn.version} (V$VERSION not readable by this user)"
    except oracledb.Error as exc:
        return "FAIL", f"connection failed: {exc}"
    return "PASS", f"connected as {user}; {version}"


def main() -> int:
    load_dotenv(REPO_ROOT / ".env")
    now = datetime.now(timezone.utc)

    results = [
        ("Databricks OAuth (service principal)", *check_databricks()),
        ("Oracle connection", *check_oracle()),
    ]

    lines = [
        "Phase 0: prerequisites check",
        f"Run at (UTC): {now.isoformat(timespec='seconds')}",
        f"Client: Python {platform.python_version()} on {platform.system()}",
        f"Databricks host: {os.getenv('DATABRICKS_HOST') or '(not set)'}",
        "",
    ]
    lines += [f"[{status}] {name}: {detail}" for name, status, detail in results]
    report = "\n".join(lines) + "\n"

    print(report)
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"00-prerequisites-{now:%Y-%m-%d}.txt"
    out.write_text(report)
    print(f"Saved to {out.relative_to(REPO_ROOT)}")

    return 0 if all(status == "PASS" for _, status, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
