"""Small files after MERGE on a skewed, partitioned Iceberg table.

Local reproduction for https://github.com/apache/iceberg/issues/16854.
See README.md in this folder for what it shows and what it does not.

    python repro.py                          # downloads the Iceberg jar from Maven
    ICEBERG_JAR=/path/to/runtime.jar python repro.py
"""
import argparse
import os
import platform
import shutil
import statistics
import tempfile
from datetime import datetime, timezone

from pyspark.sql import SparkSession

ICEBERG = "org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.9.2"
T = "local.db.events"
MB = 1024 * 1024
HOT = 3
SKEW_SPLIT = "spark.sql.adaptive.optimizeSkewsInRebalancePartitions.enabled"
ADVISORY = "write.spark.advisory-partition-size-bytes"
AQE = "spark.sql.adaptive.enabled"

ap = argparse.ArgumentParser()
ap.add_argument("--hot-rows", type=int, default=40_000, help="rows in each of the 3 hot partitions")
ap.add_argument("--tiny-partitions", type=int, default=200)
ap.add_argument("--tiny-rows", type=int, default=64)
ap.add_argument("--shuffle-partitions", type=int, default=32)
ap.add_argument("--only", help="run only scenarios whose label contains this text")
args = ap.parse_args()
N = args.shuffle_partitions

# label, table properties, session settings, table sort order
SCENARIOS = [
    ("baseline: table defaults", {}, {}, None),
    ("write.distribution-mode=range (as in the issue)", {"write.distribution-mode": "range"}, {}, None),
    ("write.distribution-mode=hash", {"write.distribution-mode": "hash"}, {}, None),
    ("write.target-file-size-bytes=1 GiB", {"write.target-file-size-bytes": str(1024 * MB)}, {}, None),
    ("half the shuffle partitions", {}, {"spark.sql.shuffle.partitions": N // 2}, None),
    ("4x the shuffle partitions", {}, {"spark.sql.shuffle.partitions": N * 4}, None),
    ("write advisory size 8x", {ADVISORY: str(16 * MB)}, {}, None),
    ("AQE rebalance skew split off", {}, {SKEW_SPLIT: "false"}, None),
    ("AQE off", {}, {AQE: "false"}, None),
    ("merge mode range, no sort order", {"write.merge.distribution-mode": "range"}, {}, None),
    ("merge mode range, no sort order, AQE off", {"write.merge.distribution-mode": "range"}, {AQE: "false"}, None),
    ("merge mode range, sort order (p, id)", {"write.merge.distribution-mode": "range"}, {}, "p, id"),
]

warehouse = tempfile.mkdtemp(prefix="iceberg-16854-")
builder = (
    SparkSession.builder.master("local[4]")
    .appName("iceberg-16854")
    .config("spark.driver.memory", "4g")
    .config("spark.ui.enabled", "false")
    .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
    .config("spark.sql.catalog.local", "org.apache.iceberg.spark.SparkCatalog")
    .config("spark.sql.catalog.local.type", "hadoop")
    .config("spark.sql.catalog.local.warehouse", warehouse)
    # Sizes are scaled down with the data. 1 MiB keeps AQE from coalescing the
    # MERGE join, which at real volume would not be coalesced either.
    .config("spark.sql.adaptive.advisoryPartitionSizeInBytes", "1m")
    .config("spark.sql.shuffle.partitions", N)
)
jar = os.environ.get("ICEBERG_JAR")
builder = builder.config("spark.jars", jar) if jar else builder.config("spark.jars.packages", ICEBERG)
spark = builder.getOrCreate()
spark.sparkContext.setLogLevel("ERROR")
sql = spark.sql


def snapshot_id():
    return sql(f"SELECT snapshot_id FROM {T}.refs WHERE name = 'main'").first()[0]


def files():
    """[(partition, bytes)] for every live data file."""
    return [(r[0], r[1]) for r in sql(f"SELECT partition.p, file_size_in_bytes FROM {T}.files").collect()]


def props():
    return {r[0]: r[1] for r in sql(f"SHOW TBLPROPERTIES {T}").collect()}


BASE_PROPS = {
    "format-version": "2",
    "write.parquet.compression-codec": "zstd",
    "write.merge.mode": "copy-on-write",
    ADVISORY: str(2 * MB),
}


def set_props(extra):
    wanted = {**BASE_PROPS, **extra}
    drop = [k for k in props() if k.startswith("write.") and k not in wanted]
    if drop:
        sql(f"ALTER TABLE {T} UNSET TBLPROPERTIES ({', '.join(repr(k) for k in drop)})")
    sql(f"ALTER TABLE {T} SET TBLPROPERTIES ({', '.join(f'{k!r}={v!r}' for k, v in wanted.items())})")


def load():
    sql(f"CREATE TABLE {T} (id BIGINT, p STRING, payload BINARY) USING iceberg PARTITIONED BY (p)")
    set_props({})
    hot_total = HOT * args.hot_rows
    total = hot_total + args.tiny_partitions * args.tiny_rows
    payload = ", ".join(f"unhex(sha2(concat(id, '-{i}'), 512))" for i in range(8))  # 512 incompressible bytes
    spark.conf.set(SKEW_SPLIT, "false")  # start from a clean layout: one file per partition
    sql(f"""INSERT INTO {T}
        SELECT id, CASE WHEN id < {hot_total} THEN concat('hot-', id % {HOT})
                        ELSE concat('tiny-', lpad(id % {args.tiny_partitions}, 4, '0')) END,
               concat({payload})
        FROM range({total})""")
    spark.conf.unset(SKEW_SPLIT)


def merge():
    # One changed row per partition. Each partition is one file, so copy-on-write rewrites the table.
    # NOT MATCHED makes it a full outer join, so both sides are shuffled by the join key.
    sql(f"""MERGE INTO {T} t USING (SELECT min(id) AS id, p FROM {T} GROUP BY p) s
        ON t.id = s.id AND t.p = s.p
        WHEN MATCHED THEN UPDATE SET payload = cast('changed' AS BINARY)
        WHEN NOT MATCHED THEN INSERT (id, p, payload) VALUES (s.id, s.p, cast('new' AS BINARY))""")


def summarize(label):
    count = {}
    for p, _ in files():
        count[p] = count.get(p, 0) + 1
    tiny = {p: n for p, n in count.items() if p.startswith("tiny")}
    sizes = [s for _, s in files()]
    print(f"{label:<50}{len(sizes):>7}{statistics.median(sizes) / 1024:>11.0f}"
          f"{max(n for p, n in count.items() if p.startswith('hot')):>10}"
          f"{max(tiny.values()):>10}{sum(n > 1 for n in tiny.values()):>12}")
    return tiny


def header(title):
    print(f"\n## {title}\n")


def resolved_advisory():
    """Advisory partition size that Iceberg asks Spark for on a MERGE, from Iceberg's own code."""
    jvm = spark._jvm
    table = jvm.org.apache.iceberg.spark.Spark3Util.loadIcebergTable(spark._jsparkSession, T)
    conf = jvm.org.apache.iceberg.spark.SparkWriteConf(spark._jsparkSession, table, jvm.java.util.HashMap())
    merge_cmd = getattr(jvm, "org.apache.spark.sql.connector.write.RowLevelOperation$Command").MERGE
    return conf.copyOnWriteRequirements(merge_cmd).advisoryPartitionSize() // MB


try:
    print(f"date:        {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")
    print(f"environment: Spark {spark.version}, Iceberg 1.9.2, Java "
          f"{spark._jvm.System.getProperty('java.version')}, {platform.system()}, local[4]")
    print(f"data:        {HOT} hot partitions x {args.hot_rows} rows, {args.tiny_partitions} tiny partitions x "
          f"{args.tiny_rows} rows, ~0.5 KB per row, {N} shuffle partitions")

    load()
    base = snapshot_id()

    header("1. Files after one MERGE, from the same starting snapshot")
    print(f"{'scenario':<50}{'files':>7}{'median KB':>11}{'max hot':>10}{'max tiny':>10}{'tiny with >1':>14}")
    summarize("(before the MERGE)")
    base_tiny = None
    for label, table_props, conf, order in SCENARIOS:
        if args.only and args.only not in label:
            continue
        sql(f"CALL local.system.rollback_to_snapshot('db.events', {base})")
        if order:
            sql(f"ALTER TABLE {T} WRITE ORDERED BY {order}")
        set_props(table_props)
        for k, v in conf.items():
            spark.conf.set(k, str(v))
        merge()
        tiny = summarize(label)
        for k in conf:
            spark.conf.set(k, N) if k == "spark.sql.shuffle.partitions" else spark.conf.unset(k)
        if order:
            sql(f"ALTER TABLE {T} WRITE UNORDERED")
        if label.startswith("baseline"):
            base_tiny, base_merged = tiny, snapshot_id()

    if base_tiny:
        header("2. Which tiny partitions were split in the baseline")
        task = {r[0]: r[1] for r in sql(f"SELECT DISTINCT p, pmod(hash(p), {N}) FROM {T}").collect()}
        hot_tasks = {t for p, t in task.items() if p.startswith("hot")}
        shares = {p for p in base_tiny if task[p] in hot_tasks}
        split = {p for p, n in base_tiny.items() if n > 1}
        print(f"tiny partitions hashed to the same shuffle partition as a hot one: {len(shares)}")
        print(f"  of those, split into more than one file: {len(shares & split)}")
        print(f"tiny partitions with a shuffle partition free of hot data: {len(base_tiny) - len(shares)}")
        print(f"  of those, split into more than one file: {len(split - shares)}")

        header("3. rewrite_data_files after the baseline MERGE")
        sql(f"CALL local.system.set_current_snapshot('db.events', {base_merged})")
        set_props({})
        summarize("before")
        sql("CALL local.system.rewrite_data_files(table => 'db.events')")
        summarize("after")

    header("4. Advisory size Iceberg requests for the MERGE write (MiB)")
    sql(f"ALTER TABLE {T} UNSET TBLPROPERTIES ('{ADVISORY}')")
    for size in (64, 128, 512):
        spark.conf.set("spark.sql.adaptive.advisoryPartitionSizeInBytes", f"{size}m")
        print(f"spark.sql.adaptive.advisoryPartitionSizeInBytes={size} MiB -> {resolved_advisory()}")
    sql(f"ALTER TABLE {T} SET TBLPROPERTIES ('write.target-file-size-bytes'='{1024 * MB}')")
    print(f"write.target-file-size-bytes=1 GiB, Spark setting 512 MiB -> {resolved_advisory()}")
    sql(f"ALTER TABLE {T} SET TBLPROPERTIES ('{ADVISORY}'='{768 * MB}')")
    print(f"{ADVISORY}=768 MiB -> {resolved_advisory()}")
finally:
    spark.stop()
    shutil.rmtree(warehouse, ignore_errors=True)
