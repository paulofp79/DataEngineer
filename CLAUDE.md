# oracle-databricks-iceberg-demo

## What this project is

A reproducible demo showing Oracle Autonomous AI Database working as one more engine in an
open lakehouse, side by side with Databricks, using Apache Iceberg and Parquet.

The audience is data engineers from the open-source world (Databricks, Spark, Iceberg).
They should be able to clone the repo, follow the README, and see it work. The demo will
also become a LinkedIn post and a short video.

The story:

- Behavioral data (web events) lives in the lakehouse, in a native Iceberg table managed by
  Databricks Unity Catalog.
- Transactional data (customers, orders) lives in Oracle and never leaves it.
- Oracle reads the Databricks Iceberg table without copying it, joins it with the OLTP
  data, and hands the result back in an open format for Databricks to use.
- Stretch goal: GoldenGate streams Oracle changes into Iceberg in real time.

The phase-by-phase plan is in `PLAN.md`. Read it before starting work, and tick the
checkboxes as phases are completed.

## How to work with me

- Reply in the language I write in (Portuguese or English). Everything committed to the
  repo (README, code comments, names, commit messages) is in English.
- Work one phase at a time. At the end of each phase, stop, show me what was done and the
  verification output, and wait for my OK before moving on.
- Ask me the Phase 0 questions before writing any code.
- Plain, direct writing. No marketing tone ("revolutionary", "game changer", and so on).

## Rules

1. **Don't invent syntax.** The `DBMS_CLOUD` JSON parameters for Iceberg (especially the
   `access_protocol` block and REST authentication) must be checked against the official
   sources listed below. If you can't confirm a field name, leave an explicit `TODO` and
   tell me. A TODO is better than a guessed parameter.
2. **Secrets never go into Git.** Use `.env` (in `.gitignore`) plus a `.env.example` with
   placeholders. This covers the ADB wallet, OAuth secrets, storage keys and connection
   strings.
3. **Every phase ends with a verification step**: a query or command whose output is saved
   in `results/` (text or CSV), with date and environment.
4. **Performance numbers come only from our own measurements**, with the environment
   described (region, ECPUs, Databricks cluster size, data volume). Never present
   third-party benchmarks as ours. If we quote Oracle's published numbers, say where they
   come from and link the source.
5. **Keep the demo small.** Full setup should take under 30 minutes for someone who already
   has the accounts. Small data volume by default, with a parameter to scale it up.
6. **Document what doesn't work.** The limitations section is part of the product, not a
   footnote. It's what earns credibility with this audience.
7. **Don't compare Oracle with Databricks** or claim one is better. Oracle is positioned as
   one more engine in their lakehouse.

## Known facts and constraints

These were checked against Oracle's documentation and blogs. Re-check if something fails.

- Oracle reads Databricks **native** Iceberg tables (`USING ICEBERG`, not UniForm) through
  the Unity Catalog Iceberg REST endpoint
  `https://<workspace-host>/api/2.1/unity-catalog/iceberg-rest`, with prefix
  `catalogs/<catalog>/` and OAuth through a service principal (`/oidc/v1/token`).
- On the Databricks side, the service principal needs `USE CATALOG`, `USE SCHEMA`, `SELECT`
  on the table and `EXTERNAL USE SCHEMA`, and external data access must be enabled on the
  metastore.
- Oracle does not read Iceberg merge-on-read tables (tables with delete files). Keep the
  Databricks table append-only, except when we deliberately test this limitation.
- An Oracle external table over Iceberg keeps the schema from when it was created. Schema
  changes mean recreating the external table.
- `DBMS_CLOUD.EXPORT_DATA` writes CSV, JSON, Parquet and XML (not ORC or Avro). For Parquet:
  no `RR` in the session's NLS date/timestamp masks, `DATE` loses the time part (cast to
  `TIMESTAMP`), `NUMBER` with a scale becomes `DOUBLE`, and `BLOB`, `BFILE`, `LONG`,
  `LONG RAW` and object types are not supported.
- GoldenGate's Iceberg replication writes merge-on-read. Databricks can read those tables;
  Oracle Autonomous AI Database can't read them back.

## Stack

- Python 3.11+ for orchestration and checks:
  - `oracledb` (thin mode) to run SQL against Oracle
  - `databricks-sdk` and/or `databricks-sql-connector` for the Databricks side
  - `pyiceberg` to test access to the Unity Iceberg REST catalog independently of Oracle
    (very useful for debugging)
- Plain SQL for the Oracle scripts (runnable in SQLcl or SQL Developer too)
- Databricks notebooks in `.py` source format or `.sql`, so they diff cleanly in Git
- Architecture diagram in Mermaid inside the README

## Repository layout

```
oracle-databricks-iceberg-demo/
├── README.md                  # the story, architecture, quickstart, limitations, results
├── CLAUDE.md
├── PLAN.md
├── .env.example
├── .gitignore
├── requirements.txt
├── docs/
├── 01-databricks/             # catalog, schema, native Iceberg table, grants, event data
├── 02-oracle/                 # OLTP schema, credentials, external table, join, exports
├── 03-databricks-readback/    # Databricks reading what Oracle produced
├── 04-goldengate/             # stretch: CDC from Oracle to Iceberg
├── 05-what-breaks/            # limitation tests, with the real errors captured
├── scripts/                   # Python checks (pyiceberg, oracledb, databricks-sdk)
├── results/                   # verification outputs
└── post/                      # linkedin-post.md, video-script.md
```

## References

- Oracle querying Databricks native Iceberg tables via Unity Catalog (June 2026):
  https://blogs.oracle.com/autonomous-ai-database/query-databricks-native-iceberg-tables-from-oracle-autonomous-ai-database
- Query Apache Iceberg Tables (Autonomous AI Database, including restrictions):
  https://docs.oracle.com/iaas/autonomous-database-serverless/doc/query-external-data-apache-iceberg.html
- Export to Parquet with DBMS_CLOUD.EXPORT_DATA:
  https://docs.oracle.com/en/cloud/paas/autonomous-database/adbsa/export-data-parquet.html
- Oracle to Parquet type mapping and NLS restrictions:
  https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/data-type-mapping-oracle-parquet.html
- CREATE ICEBERG TABLE (Oracle AI Database 26ai):
  https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/create-iceberg-table.html
- Iceberg optimization in AI Lakehouse (catalogs, pruning, Lake Cache):
  https://blogs.oracle.com/autonomous-ai-database/optimize-iceberg-tables-ai-lakehouse
- Lake Cache for external tables:
  https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/improve-application-performance-with-lake-cache.html
- OCI GoldenGate quickstart, Autonomous to Apache Iceberg:
  https://docs.oracle.com/en/cloud/paas/goldengate-service/ocigg/quickstarts/replicate-data-from-atp-to-apache-iceberg.html
- OCI GoldenGate Apache Iceberg connection:
  https://docs.oracle.com/en/cloud/paas/goldengate-service/caice/index.html
- GoldenGate Iceberg replication best practices and limitations:
  https://blogs.oracle.com/dataintegration/building-a-real-time-apache-iceberg-lakehouse-on-oci-object-storage-with-oci-goldengate
- Databricks docs: search for "Access Databricks tables from Apache Iceberg clients" and
  "Enable external data access to Unity Catalog".
