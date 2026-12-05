-- Phase 1: reference numbers. Phase 2 compares Oracle's results with these.
-- Where: Databricks SQL Editor.
SELECT count(*)                    AS events,
       count(DISTINCT session_id)  AS sessions,
       count(DISTINCT customer_id) AS customers
FROM iceberg_demo.web.web_events;
