"""Phase 1 verification: read the Databricks Iceberg table from outside Databricks.

Uses pyiceberg against the Unity Catalog Iceberg REST endpoint, with the same service
principal OAuth credentials Oracle will use. If this fails, Oracle will fail too.

It reports the row count, the current snapshot, and whether the table has delete files
(Oracle can't read Iceberg tables with delete files).

Output goes to the console and to results/01-iceberg-rest-<UTC date>.txt.

Usage:
    python scripts/check_iceberg_rest.py
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "results"
REQUIRED = ["DATABRICKS_HOST", "DATABRICKS_CLIENT_ID", "DATABRICKS_CLIENT_SECRET", "AWS_REGION"]


def main() -> int:
    load_dotenv(REPO_ROOT / ".env")
    gaps = [n for n in REQUIRED if not os.getenv(n)]
    if gaps:
        print(f"Missing in .env: {', '.join(gaps)}")
        return 2

    from pyiceberg.catalog import load_catalog

    host = os.environ["DATABRICKS_HOST"].removeprefix("https://").rstrip("/")
    catalog_name = os.getenv("DEMO_CATALOG", "iceberg_demo")
    schema = os.getenv("DEMO_SCHEMA", "web")
    table_name = os.getenv("DEMO_EVENTS_TABLE", "web_events")
    region = os.environ["AWS_REGION"]
    # Databricks docs: Iceberg clients fail with "Unable to load region" without this.
    os.environ.setdefault("AWS_REGION", region)

    now = datetime.now(timezone.utc)
    lines = [
        "Phase 1: read the Databricks Iceberg table through the Unity Catalog Iceberg REST endpoint",
        f"Run at (UTC): {now.isoformat(timespec='seconds')}",
        f"Endpoint: https://{host}/api/2.1/unity-catalog/iceberg-rest",
        f"Table: {catalog_name}.{schema}.{table_name}",
        "",
    ]

    try:
        catalog = load_catalog(
            "unity",
            **{
                "type": "rest",
                "uri": f"https://{host}/api/2.1/unity-catalog/iceberg-rest",
                "warehouse": catalog_name,
                "credential": f"{os.environ['DATABRICKS_CLIENT_ID']}:{os.environ['DATABRICKS_CLIENT_SECRET']}",
                "oauth2-server-uri": f"https://{host}/oidc/v1/token",
                "scope": "all-apis",
                "s3.region": region,
            },
        )
        table = catalog.load_table((schema, table_name))
        snapshot = table.current_snapshot()
        rows = table.scan().to_arrow().num_rows
    except Exception as exc:  # report any failure in the results file
        lines.append(f"[FAIL] {exc.__class__.__name__}: {exc}")
        status = 1
    else:
        summary = dict(snapshot.summary.additional_properties) if snapshot and snapshot.summary else {}
        delete_files = int(summary.get("total-delete-files", "0"))
        lines += [
            f"[PASS] Rows read: {rows}",
            f"Format version: {table.metadata.format_version}",
            f"Current snapshot: {snapshot.snapshot_id if snapshot else None}",
            f"Data files: {summary.get('total-data-files', '?')}",
            f"Delete files: {delete_files}"
            + ("  <-- Oracle can't read this table while it has delete files" if delete_files else ""),
            "Schema:",
            *[f"  {f.name}: {f.field_type}" for f in table.schema().fields],
        ]
        status = 0

    report = "\n".join(lines) + "\n"
    print(report)
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"01-iceberg-rest-{now:%Y-%m-%d}.txt"
    out.write_text(report)
    print(f"Saved to {out.relative_to(REPO_ROOT)}")
    return status


if __name__ == "__main__":
    sys.exit(main())
