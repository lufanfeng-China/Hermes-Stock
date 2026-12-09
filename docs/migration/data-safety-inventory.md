# Data Safety Inventory for Native-Windows Migration

Recorded during migration Step 3. This inventory is read-only: no source data was copied, deleted, rebuilt, or modified.

## 1. Scope and recommendation

The safe migration unit is:

1. The complete project `data/` tree.
2. The complete Tongdaxin root `C:/new_tdx64` (currently mounted as `/mnt/c/new_tdx64`).
3. A separate official full Hermes backup created later with `hermes backup`.

Do not rely on Git for project data: `/data/` is intentionally ignored. Do not copy only `T0002/export`; the project also depends on `vipdoc`, `vipdoc/cw`, signals, caches, symbol/configuration files, and custom blocks.

Measured project-data payload is 24,919,293,916 bytes (23.208 GiB). Together with the approximately 16 GiB Tongdaxin tree, the current uncompressed transfer payload is approximately 39.208 GiB, excluding the later Hermes archive and transfer logs. Use an external transfer target with at least 80 GiB free so source copies, logs, verification metadata, and growth have adequate headroom.

## 2. Project data inventory

Root: `/home/lufanfeng/Project-Hermes-Stock/data`

| Area | Files | Bytes | Latest mtime | Safety classification |
|---|---:|---:|---|---|
| `archive/` | 391 | 3,540,104,783 | 2026-11-29 17:37:07 +08:00 | Must copy; historical audit evidence and manifests |
| `derived/` | 8,467 | 21,379,185,723 | 2026-11-30 09:19:22 +08:00 | Copy completely; large parts are rebuildable, but rebuilding is expensive and not guaranteed identical |
| `user/` | 2 | 3,410 | 2026-11-30 08:23:37 +08:00 | Highest priority; user-maintained state |

Total: 8,860 files, 24,919,293,916 bytes.

### Derived-data breakdown

| Area | Approximate file count | Bytes | Classification |
|---|---:|---:|---|
| `derived/datasets/` | 3,690 | 17,072,911,106 | Copy; operational snapshots, histories, Parquet and JSON datasets |
| `derived/financial_sector/` | 1,448 | 3,660,320,585 | Copy; includes external evidence/PDF material that may be costly or impossible to reproduce exactly |
| `derived/financial_ts/` | 82 | 612,011,547 | Must copy; financial time-series warehouse |
| `derived/cache/` | 3,238 | 29,734,301 | Copy for continuity; some entries are rebuildable but may represent expensive external/API work |
| `derived/backtest/` | 2 | 690 | Copy; negligible size |
| `derived/manifests/` | 1 | 100 | Must copy; audit/freshness metadata |

The predominant payload types are:

- JSON: 7,929 files, 19,682,941,548 bytes.
- PDF: 633 files, 3,657,768,949 bytes.
- Parquet: 188 files, 1,575,295,069 bytes.
- CSV: 4 files, 1,776,579 bytes.

### User-maintained state

- `data/user/strategy_pool_plans.json`: 3,410 bytes.
- `data/user/strategy_pool_plans.json.lock`: zero-byte lock artifact.

`strategy_pool_plans.json` receives full-file SHA-256 verification during backup. The lock file is not user content and does not prove an active process; it will not be used as restore evidence.

## 3. Historical archive observations

`data/archive/` contains dated audit snapshots and manifests. Several historical concept-membership JSON files are roughly 174-180 MB each. These are not treated as disposable caches because they preserve historical evidence and may not be reproducible from present-day source data.

The archive includes both successful and failed run evidence (for example `_SUCCESS.json` and `_FAILED.json`). Failed-run evidence must not be silently removed during migration.

## 4. Transient and runtime candidates

Observed without deleting anything:

- 91 `*.lock` files, mostly zero-byte financial-sector locks.
- 16 `*.progress.json` files.
- 1 `*.building` marker: `derived/datasets/staging/good_stock_diagnosis_sample.building` (50 bytes).

Policy:

- Preserve the source tree exactly until migration is accepted.
- Do not delete these files during compatibility development.
- Full data backup copies them unless the later copy plan explicitly separates runtime artifacts.
- On the Windows restore, stale lock/building markers are reviewed before the first update run; they are never used as business-data verification anchors.
- Progress JSON may contain useful audit state and is therefore copied by default.

## 5. Cross-platform symlink blocker

Observed symlink:

```text
data/derived/financial_ts/by_quarter/latest.parquet
  -> 2026Q1.parquet
```

Native Windows operation must not depend on recreating this Linux symlink. The compatibility implementation must use one of these verified portable contracts:

1. Resolve the latest real quarter file from metadata/directory contents; or
2. Atomically publish a real `latest.parquet` copy.

The choice is deferred to the compatibility specification. The source symlink is not modified during inventory or backup.

## 6. Tongdaxin inventory

Root: `/mnt/c/new_tdx64` (`C:/new_tdx64` on Windows), approximately 16 GiB total.

| Area | Size | Inode/file-entry count from `du --inodes` | Directory mtime | Classification |
|---|---:|---:|---|---|
| `T0002/export` | 695 MB | 5,596 | 2026-11-19 19:35:50 +08:00 | Must copy; QFQ signal source |
| `vipdoc/cw` | 2.6 GB | 9,358 | 2026-11-11 18:22:50 +08:00 | Must copy; financial packages |
| `vipdoc` | 12 GB | 28,746 | directory mtime 2026-04-25 | Must copy; raw market history including `cw` |
| `T0002/blocknew` | 52 KB | 35 | 2026-07-31 21:21:10 +08:00 | Must copy; custom blocks/user state |
| `T0002/signals` | 209 MB | 17 | 2026-04-25 18:24:35 +08:00 | Must copy; source signal/mapping material |
| `T0002/hq_cache` | 83 MB | 98 | 2026-11-28 18:01:50 +08:00 | Copy for continuity |

The complete `C:/new_tdx64` directory is the transfer unit. Individual subdirectory sizes overlap (`vipdoc/cw` is inside `vipdoc`) and must not be added as if independent.

A first full recursive Python detail scan of the NTFS tree exceeded five minutes and was stopped without writes. The successful inventory therefore uses bounded native directory-size/inode scans for critical subtrees. This timeout itself is recorded so later verification uses `robocopy` summaries and targeted hashes rather than an inefficient repeated Python walk.

## 7. Backup priority

### Priority A — indispensable

- `data/user/strategy_pool_plans.json`
- `data/archive/`
- `data/derived/financial_ts/`
- `data/derived/financial_sector/`
- Complete `C:/new_tdx64`, especially `T0002/export`, `vipdoc/cw`, `T0002/blocknew`, and `T0002/signals`

### Priority B — operational continuity

- `data/derived/datasets/`
- `data/derived/cache/`
- Current snapshots and historical date-specific snapshots

### Priority C — runtime artifacts, copied but not trusted as evidence

- `*.lock`
- `*.building`
- `*.progress.json`
- task-duration caches and logs

Even though some Priority B/C content is rebuildable, the approved safe plan copies the complete `data/` directory. Classification controls verification and restore handling, not source deletion.

## 8. Verification design for the later copy step

### Copy-level checks

- `robocopy` exit code interpreted correctly (0-7 acceptable depending on copied/different files; 8+ failure).
- Source and destination total bytes and file counts recorded.
- Preserve data timestamps (`/COPY:DAT /DCOPY:DAT`).
- Do not use `/MIR` during initial migration.
- Keep a permanent copy log on the transfer drive.

### Full hashes for small/high-value files

- `data/user/strategy_pool_plans.json`
- Dataset manifests and current summaries.
- Representative archive `day_manifest.json` and `_SUCCESS.json`/`_FAILED.json` files.
- Project migration inventory documents.

### Representative hashes for large data

At minimum hash source and destination copies of:

- `dataset_stock_rps_history.parquet`
- `stock_filter_qfq_daily.parquet`
- `stock_filter_market_metrics_current.json`
- `dataset_industry_temperature_current.json`
- `dataset_concept_temperature_current.json`
- `financial_ts/by_quarter/2026Q1.parquet` and several older quarter files
- One recent and one older large Wyckoff snapshot
- One recent and one older archive concept-membership snapshot
- Representative files from `T0002/export`
- Representative daily files from each market under `vipdoc`
- Representative `vipdoc/cw` packages
- `T0002/blocknew` user block files
- `T0002/signals` source files

### Logical checks after restore

- RPS row count and min/max trading day match the recorded baseline.
- Current snapshot schema versions and as-of dates match.
- Financial quarter inventory and latest real quarter agree.
- Representative JSON files parse.
- Representative Parquet files open and retain expected columns/row counts.
- QFQ latest-bar date and financial package availability agree with the source.

## 9. Restore rule

The old machine remains authoritative until:

1. The transfer copy passes count/size/hash checks.
2. Native Windows reads the restored sources successfully.
3. At least two real update cycles succeed.
4. API and browser results are compared against the source baseline.

No source data is deleted merely because a transfer archive exists.
