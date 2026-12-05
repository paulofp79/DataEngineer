-- Phase 1, step 3: give the Oracle service principal read access from outside Databricks.
-- Where: Databricks SQL Editor.
-- Who: the owner of the iceberg_demo catalog (the user who ran step 1). Only the catalog
--      owner can grant EXTERNAL USE SCHEMA.
-- Before running: replace <application-id> with the service principal's application ID
-- (the same value as DATABRICKS_CLIENT_ID in .env). Keep the backticks.

GRANT USE CATALOG ON CATALOG iceberg_demo TO `<application-id>`;
GRANT USE SCHEMA ON SCHEMA iceberg_demo.web TO `<application-id>`;
GRANT SELECT ON TABLE iceberg_demo.web.web_events TO `<application-id>`;

-- Required for any external engine. ALL PRIVILEGES does not include it.
GRANT EXTERNAL USE SCHEMA ON SCHEMA iceberg_demo.web TO `<application-id>`;

-- Check
SHOW GRANTS `<application-id>` ON SCHEMA iceberg_demo.web;
SHOW GRANTS `<application-id>` ON TABLE iceberg_demo.web.web_events;
