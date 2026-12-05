-- Phase 1, step 1: catalog, schema and the native Iceberg table.
-- Where: Databricks SQL Editor (any SQL warehouse) or a notebook on serverless compute.
-- Who: you, as the user who will own the catalog.
-- Before running: replace <your-bucket> with your S3 bucket name. The path must be inside
-- the external location created in docs/setup-guide.md, step B2.

-- 1. Catalog whose managed tables live in your own S3 bucket, so Oracle can read the files.
CREATE CATALOG IF NOT EXISTS iceberg_demo
  MANAGED LOCATION 's3://<your-bucket>/iceberg-demo'
  COMMENT 'Oracle + Databricks Iceberg demo';

-- 2. Schema for the web events.
CREATE SCHEMA IF NOT EXISTS iceberg_demo.web
  COMMENT 'Behavioral data (web events)';

-- 3. Native Iceberg table (USING ICEBERG, not Delta with UniForm).
--    Managed Iceberg tables use format version 2 by default; we keep that.
--    The table stays append-only: Oracle can't read Iceberg tables with delete files.
CREATE TABLE IF NOT EXISTS iceberg_demo.web.web_events (
  event_id     BIGINT    COMMENT 'Unique event id',
  customer_id  INT       COMMENT 'Matches customers.customer_id in Oracle',
  session_id   STRING    COMMENT 'Web session id',
  event_type   STRING    COMMENT 'page_view, product_view, add_to_cart, checkout',
  page         STRING    COMMENT 'Page path',
  device       STRING    COMMENT 'desktop, mobile, tablet',
  event_ts     TIMESTAMP COMMENT 'Event time (UTC)'
)
USING ICEBERG
COMMENT 'Synthetic web events, append-only';

-- Check: the provider must say iceberg.
DESCRIBE TABLE EXTENDED iceberg_demo.web.web_events;
