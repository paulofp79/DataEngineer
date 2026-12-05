# oracle-databricks-iceberg-demo

A reproducible demo of Oracle Autonomous AI Database working as one more engine in an open
lakehouse next to Databricks, using Apache Iceberg and Parquet. Web events live in a
Databricks-managed Iceberg table; customers and orders stay in Oracle. Oracle reads the
Iceberg table without copying it, joins it with its own data, and hands the result back
to Databricks as Parquet.

![Architecture](docs/images/architecture.png)

Details: [docs/architecture.md](docs/architecture.md).

Work in progress. The plan is in [PLAN.md](PLAN.md), and the step-by-step setup is in
[docs/setup-guide.md](docs/setup-guide.md) (start with
[docs/prerequisites.md](docs/prerequisites.md)).
