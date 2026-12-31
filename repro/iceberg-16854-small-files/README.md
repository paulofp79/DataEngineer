# Small files after MERGE on a skewed Iceberg table

A local test case for [apache/iceberg#16854](https://github.com/apache/iceberg/issues/16854):
hot partitions come out well sized, but a tiny partition can end up with as many files as a hot one.
It is independent of the Oracle and Databricks demo in the rest of this repository.

## Run it

You need Java (17 is the newest version Spark 3.5 officially supports; the saved results used 21) and
Python 3. No cloud account is needed. It takes about a minute.

```
cd repro/iceberg-16854-small-files
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python repro.py
```

The first run downloads the Iceberg 1.9.2 jar from Maven. If you already have it, set `ICEBERG_JAR` to
its path. The table goes in a temporary folder that is deleted at the end.

## What it does

It loads 3 hot partitions and 200 tiny ones, one file each. It then runs the same copy-on-write
`MERGE` once per scenario, rolling back to the same snapshot each time, and counts files per partition.

## What it shows

From [the saved run](../../results/iceberg-16854-small-files.txt):

| Scenario | Files | Most files in a tiny partition |
|---|---|---|
| Before the MERGE | 203 | 1 |
| Table defaults | 435 | 13, same as the hot partitions |
| `write.distribution-mode` set to `range` or `hash` | 435 | 13 |
| `write.target-file-size-bytes` raised | 435 | 13 |
| Half the shuffle partitions | 646 | 16 |
| 4x the shuffle partitions | 253 | 11 |
| `write.spark.advisory-partition-size-bytes` 8x larger | 224 | 2 |
| `spark.sql.adaptive.optimizeSkewsInRebalancePartitions.enabled=false` | 203 | 1 |
| `rewrite_data_files` after the default MERGE | 203 | 1 |

The cause here:

1. `MERGE` uses `write.merge.distribution-mode`, which is `hash` by default on a partitioned table.
   It ignores `write.distribution-mode`.
2. Hashing sends some tiny partitions to the same shuffle partition as a hot one.
3. Adaptive query execution (AQE) sees that shuffle partition as skewed and splits it into several
   tasks by map output. The tiny partition's rows come from many map tasks, so they are spread over
   the splits too, and every split writes its own file.

The script checks step 2 directly: all 18 tiny partitions that share a shuffle partition with a hot
one were split, and none of the other 182 were.

It also asks Iceberg which advisory size it requests. With zstd Parquet and Spark's default lz4
shuffle, that is 384 MiB whether Spark's own setting is 64 or 128 MiB.

## Limits

- The data is about 70 MB on one machine and the advisory size is scaled down to match. The file
  counts show the mechanism. They do not predict counts at 415 GB.
- The issue doesn't give the partition spec, sort order or MERGE mode. This uses one string partition
  column, no sort order and copy-on-write. Merge-on-read was not tested.
- The MERGE join is a shuffled full outer join. A broadcast join has a different map side and was not
  tested.
- Turning the skew split off leaves one task writing each hot partition, which can be slow or run out
  of memory at real volume. This test does not measure that.
- `write.merge.distribution-mode=range` gave unstable results: 0 tiny partitions were split in this
  run, but 99 of 200 (2 files each) in [a run with 60,000 rows per hot
  partition](../../results/iceberg-16854-small-files-60k.txt).
- `rewrite_data_files` skips groups with fewer than 5 files by default (`min-input-files`), so
  partitions split into 2 to 4 files can stay that way.
