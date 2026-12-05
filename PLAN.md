# Plan

Work one phase at a time. Each phase ends with a verification whose output goes to
`results/`. Tick the boxes as we go.

## Phase 0: Discovery and prerequisites

Already known: I have accounts on Oracle Cloud (OCI) and Databricks.

Ask me before starting:

- [ ] Which cloud my Databricks workspace runs on (AWS, Azure or GCP). This decides where
      the Iceberg files live and which path we use in Phase 4.
- [ ] Where the Autonomous AI Database runs and which version. Some features (Lake Cache,
      `CREATE ICEBERG TABLE`) need 26ai.
- [ ] Whether my Databricks workspace has Unity Catalog and whether I can create a service
      principal and enable external data access on the metastore.
- [ ] Whether I want to include Phase 4 (GoldenGate) now or later.

Deliverables:

- [ ] `docs/prerequisites.md` with a checklist for each side
- [ ] Repository skeleton, `.gitignore`, `.env.example`, `requirements.txt`

## Phase 1: Databricks side

- [ ] Create a demo catalog and schema.
- [ ] Create the web events table as **native Iceberg** (`USING ICEBERG`). Not UniForm.
- [ ] Load synthetic events (customer_id, session_id, event_type, event_ts, page, ...),
      **append-only**.
- [ ] Create the service principal and grant `USE CATALOG`, `USE SCHEMA`, `SELECT` on the
      table, and `EXTERNAL USE SCHEMA`.
- [ ] Enable external data access on the metastore.
- [ ] Verification: read the table through the Unity Iceberg REST endpoint with `pyiceberg`,
      outside Databricks, using the service principal's OAuth credentials. If this fails,
      Oracle will fail too.

## Phase 2: Oracle side

- [ ] Create the OLTP schema (`customers`, `orders`) with data whose `customer_id` values
      match the events.
- [ ] Create credentials with `DBMS_CLOUD.CREATE_CREDENTIAL`: one for the Databricks service
      principal's OAuth, one for the storage that holds the Iceberg files.
- [ ] Create the external table over the Unity Iceberg table with
      `DBMS_CLOUD.CREATE_EXTERNAL_TABLE` and the `access_protocol` block
      (`protocol_type = iceberg`, `iceberg_catalog_type = unity`, REST endpoint, prefix,
      REST authentication, `table_path`). **Confirm exact field names in the sources.**
- [ ] Verification: `COUNT(*)` on the external table matches `COUNT(*)` in Databricks.
- [ ] Join query: events from the lake with orders from OLTP (for example, conversion per
      customer: sessions in the lake vs orders in Oracle).

## Phase 3: Back to the lake

- [ ] Export the join result to Parquet with `DBMS_CLOUD.EXPORT_DATA`, into storage that
      Databricks can read. Reuse `oracle_export_parquet.sql`, including the NLS settings
      and the `DATE` to `TIMESTAMP` cast.
- [ ] Read the Parquet files in Databricks and register them as a table.
- [ ] If the environment supports it, create an Iceberg table from Oracle
      (`CREATE ICEBERG TABLE ... AS SELECT`) and read it with `pyiceberg` or Spark. Check
      the documented restrictions first (no partitioning, no open transaction in the
      session).
- [ ] Verification: row count and the sum of one metric match between Oracle and Databricks.

## Phase 4 (stretch): CDC with OCI GoldenGate

What we need (from the OCI GoldenGate quickstart for Autonomous to Iceberg):

- [ ] Two deployments: one **Oracle** type (source, runs the Extract) and one **Big Data**
      type (target, runs the Iceberg Replicat). Iceberg replication only works on Big Data
      deployments.
- [ ] Connections: one for the Autonomous database, assigned to the Oracle deployment; one
      of type **Apache Iceberg**, assigned to the Big Data deployment.
- [ ] Source prep: supplemental logging enabled and the `ggadmin` user unlocked. Every
      replicated table needs a primary key or `KEYCOLS` in the Extract, otherwise the
      Iceberg replication fails.
- [ ] Flow: Extract, then Distribution Path, then Replicat with target Apache Iceberg
      (Parquet is the default file format).

Choosing storage and catalog:

- OCI GoldenGate writes Iceberg to Amazon S3, Azure Data Lake Storage or Google Cloud
  Storage, and supports Hadoop, Nessie, AWS Glue, Polaris, REST and JDBC catalogs. Use the
  storage of the cloud where Databricks runs.
- If Databricks is on AWS: S3 plus AWS Glue is the documented path on the Oracle side, and
  Databricks can read Glue through catalog federation (verify on the Databricks side).
- Writing directly to Unity Catalog through its Iceberg REST endpoint is plausible because
  GoldenGate supports REST catalogs, but I found no documentation of this combination.
  Treat it as an experiment, not a given.
- Bring me the options for my cloud before implementing.

Things to watch:

- The replication writes merge-on-read. Databricks reads it fine; Oracle Autonomous can't
  read it back. That's expected: this flow exists to feed the lakehouse.
- Merge-on-read replication aggregates changes in a window (15 minutes by default,
  configurable). Lower it for the demo, or the "real time" part won't look real time.
- OCI GoldenGate bills per OCPU while a deployment is running. Use the minimum OCPUs and
  stop the deployments when not in use.

- [ ] Verification: an INSERT/UPDATE in Oracle shows up in Databricks, with the delay
      measured and the aggregation window setting recorded.

## Phase 5: What breaks

Deliberate tests, with the real error captured in `05-what-breaks/` and explained in the
README:

- [ ] UPDATE or DELETE the events table in Databricks so it produces delete files
      (merge-on-read), then show what happens to the Oracle query.
- [ ] Change the Iceberg table schema (add a column) and show that the Oracle external
      table keeps the old schema until it's recreated.
- [ ] For each case, document the workaround.

## Phase 6: Packaging

- [ ] README: the problem, architecture (Mermaid), quickstart, measured results,
      limitations and source links.
- [ ] `post/linkedin-post.md`: short, first person, ends with a question to the community.
      No comparison with Databricks and no numbers we didn't measure.
- [ ] `post/video-script.md`: 60 to 90 second script showing the screen at each step.
