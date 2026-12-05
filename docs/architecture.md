# Architecture

![Architecture: Oracle Autonomous AI Database and Databricks sharing one Iceberg table on S3](images/architecture.png)

The same diagram as Mermaid source, which GitHub renders below. The source file is
[`images/architecture.mmd`](images/architecture.mmd); `architecture.png` and
`architecture.svg` are rendered from it.

```mermaid
flowchart LR
    subgraph OCI["Oracle Autonomous AI Database 26ai (OCI, US West Phoenix)"]
        direction TB
        OLTP[("customers, orders<br/>OLTP tables")]
        EXT["External table<br/>over web_events"]
        JOIN["Join query<br/>sessions vs orders"]
        OLTP --> JOIN
        EXT --> JOIN
    end

    subgraph AWS["Databricks on AWS"]
        direction TB
        UC["Unity Catalog<br/>Iceberg REST catalog"]
        subgraph S3["Amazon S3"]
            direction TB
            EVT[("web_events<br/>native Iceberg table")]
            OUT[("conversion results<br/>Parquet files")]
        end
        DBX["Databricks<br/>Spark / SQL"]
    end

    GG["OCI GoldenGate<br/>later: Phase 4"]

    DBX -- "1 write events<br/>(append-only)" --> EVT
    EXT -- "2 table metadata<br/>OAuth service principal" --> UC
    EXT -- "3 read data files<br/>no copy" --> EVT
    JOIN -- "4 EXPORT_DATA<br/>to Parquet" --> OUT
    OUT -- "5 read as a table" --> DBX
    OLTP -. "6 change data capture" .-> GG
    GG -. "Iceberg" .-> S3

    classDef aws fill:#FFF4E5,stroke:#E8912D,color:#222
    classDef oci fill:#FDECEC,stroke:#C74634,color:#222
    classDef later fill:#F5F5F5,stroke:#999,stroke-dasharray: 5 5,color:#555
    class DBX,UC,EVT,OUT aws
    class OLTP,EXT,JOIN oci
    class GG later
    style OCI fill:#FFFAFA,stroke:#C74634
    style AWS fill:#FFFCF7,stroke:#E8912D
    style S3 fill:#FFFFFF,stroke:#569A31
```

## How it works

| Step | What happens | Where |
|---|---|---|
| 1 | Databricks writes synthetic web events into `web_events`, a **native Iceberg** table (`USING ICEBERG`) managed by Unity Catalog. The table is append-only. | Phase 1 |
| 2 | Oracle asks the Unity Catalog Iceberg REST catalog for the table's current metadata, authenticating with OAuth as a Databricks service principal that has read-only grants. | Phase 2 |
| 3 | Oracle reads the Parquet data files of the Iceberg table straight from S3, through an external table. Nothing is copied into Oracle. | Phase 2 |
| 4 | Oracle joins the events with its own `customers` and `orders` tables, which never leave the database, and writes the result to S3 as Parquet with `DBMS_CLOUD.EXPORT_DATA`. | Phases 2 and 3 |
| 5 | Databricks reads the Parquet files and registers them as a table. | Phase 3 |
| 6 | Later (Phase 4): OCI GoldenGate captures changes in the Oracle tables and writes them to Iceberg on S3. | Phase 4, stretch |

## Environment

- Databricks workspace on AWS, with Unity Catalog. Table data in an S3 bucket in our own
  AWS account, so Oracle can be given a read-only credential for it.
- Oracle Autonomous AI Database 26ai in OCI US West (Phoenix).

## Known limits shown in the picture

- Oracle reads Iceberg tables without delete files only, so `web_events` stays
  append-only. Phase 5 shows what happens when it isn't.
- The Oracle external table keeps the schema it was created with. A new column in
  Databricks means recreating the external table.
- GoldenGate writes merge-on-read Iceberg. Databricks can read it; Oracle can't read it
  back. That path only feeds the lakehouse.

## Regenerating the images

```bash
npx -p @mermaid-js/mermaid-cli mmdc -i docs/images/architecture.mmd -o docs/images/architecture.png -b white -s 2
npx -p @mermaid-js/mermaid-cli mmdc -i docs/images/architecture.mmd -o docs/images/architecture.svg -b white
```
