# Databricks notebook source
# MAGIC %md
# MAGIC # Phase 1, step 2: load synthetic web events
# MAGIC
# MAGIC Where: a Databricks notebook on serverless compute (Import this file into your workspace).
# MAGIC
# MAGIC Appends `event_rows` rows to `iceberg_demo.web.web_events`. The data is deterministic:
# MAGIC the same `batch` number always gives the same rows. `customer_id` goes from 1 to
# MAGIC `customers`, and Oracle's `customers` table in Phase 2 uses the same range.
# MAGIC
# MAGIC Append-only on purpose: run it again with a new `batch` number to add more data.

# COMMAND ----------

dbutils.widgets.text("event_rows", "10000", "Events to add")
dbutils.widgets.text("customers", "1000", "Number of customers")
dbutils.widgets.text("batch", "1", "Batch number (use a new one per run)")

event_rows = int(dbutils.widgets.get("event_rows"))
customers = int(dbutils.widgets.get("customers"))
batch = int(dbutils.widgets.get("batch"))
table = "iceberg_demo.web.web_events"

# COMMAND ----------

# About 8 events per session. Event ids don't overlap between batches.
spark.sql(f"""
INSERT INTO {table}
SELECT
  {batch} * 100000000 + id                                            AS event_id,
  CAST(pmod(hash({batch}, floor(id / 8)), {customers}) + 1 AS INT)    AS customer_id,
  concat('S', {batch}, '-', lpad(CAST(floor(id / 8) AS STRING), 8, '0')) AS session_id,
  element_at(array('page_view', 'page_view', 'product_view', 'product_view',
                   'add_to_cart', 'checkout'),
             CAST(pmod(hash({batch}, id, 2), 6) + 1 AS INT))           AS event_type,
  concat('/product/', CAST(pmod(hash({batch}, id, 3), 50) + 1 AS STRING)) AS page,
  element_at(array('desktop', 'mobile', 'tablet'),
             CAST(pmod(hash({batch}, floor(id / 8), 4), 3) + 1 AS INT)) AS device,
  timestampadd(SECOND,
               CAST(pmod(hash({batch}, floor(id / 8), 5), 30 * 86400) + pmod(id, 8) * 45 AS INT),
               TIMESTAMP'2026-11-01 00:00:00')                        AS event_ts
FROM range({event_rows})
""")

# COMMAND ----------

display(spark.sql(f"""
SELECT count(*) AS events,
       count(DISTINCT session_id) AS sessions,
       count(DISTINCT customer_id) AS customers,
       min(event_ts) AS first_event,
       max(event_ts) AS last_event
FROM {table}
"""))
