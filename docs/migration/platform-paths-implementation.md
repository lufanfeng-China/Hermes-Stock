# Step 11 — Platform Path Resolver Implementation

Scope: add a pure cross-platform path resolver and expose its values through `app.config`. No business caller outside `app.config` was migrated in this step.

## Files

Created:

- `app/platform_paths.py`
- `tests/test_platform_paths.py`

Modified:

- `app/config.py`
- Migration documentation reflecting the actual old-WSL CW default.

## TDD evidence

RED command:

```text
/home/lufanfeng/.venvs/moontdx-china-stock-data/bin/python -m pytest tests/test_platform_paths.py -q
```

RED result:

```text
6 failed
```

Expected causes:

- `ModuleNotFoundError: app.platform_paths` for five tests.
- Missing `app.config.DATA_DIR` for the config-export test.

GREEN result:

```text
6 passed, 1 existing anyio/pytest deprecation warning
```

## Contract implemented

`PlatformPaths` exposes:

- project root.
- project data root.
- Tongdaxin installation root.
- raw daily root.
- QFQ export root.
- CW package root.
- blocknew root.
- hq_cache root.
- output root.
- optional Kronos root.

`resolve_platform_paths` accepts injectable environment, OS name, and home path so Windows and WSL behavior can be tested on the current host without touching the filesystem.

## Windows defaults

- Tongdaxin install: `C:/new_tdx64`.
- Raw daily: `C:/new_tdx64/vipdoc`.
- QFQ export: `C:/new_tdx64/T0002/export`.
- CW: `C:/new_tdx64/vipdoc/cw`.
- Output: `C:/StockSystem/output`.

## Old WSL defaults preserved

Filesystem prerequisite check confirmed both old roots exist. The resolver preserves the actual current script defaults:

- Raw daily: `Path.home() / "tdx_data"`.
- CW: `Path.home() / "tdx_data/vipdoc/cw"`.
- Tongdaxin install: `/mnt/c/new_tdx64`.
- QFQ export: `/mnt/c/new_tdx64/T0002/export`.

The initial specification had placed POSIX CW under `/mnt/c/new_tdx64/vipdoc/cw`; it was corrected before implementation to avoid changing old-WSL behavior.

## Environment precedence

Supported names:

- `HERMES_STOCK_DATA_DIR`
- `HERMES_STOCK_TDX_INSTALL_DIR`
- `HERMES_STOCK_TDX_DAILY_DIR`
- `HERMES_STOCK_TDX_QFQ_EXPORT_DIR`
- `HERMES_STOCK_TDX_CW_DIR`
- `HERMES_STOCK_OUTPUT_DIR`
- `HERMES_STOCK_KRONOS_ROOT`

Legacy `TDX_CW_DIR` remains a lower-priority alias. Blank values fall back to defaults.

## app.config compatibility exports

New explicit names:

- `PLATFORM_PATHS`
- `DATA_DIR`
- `TDX_INSTALL_DIR`
- `TDX_DAILY_DIR`
- `TDX_CW_DIR`
- `TDX_BLOCKNEW_DIR`
- `TDX_HQ_CACHE_DIR`
- `OUTPUT_DIR`
- `KRONOS_ROOT`

Compatibility names retained:

- `TONGDAXIN_DIR` as the string form of `TDX_DAILY_DIR`.
- `TDX_QFQ_EXPORT_DIR` remains a `Path`.
- `TONGDAXIN_PYTHON` now equals `sys.executable`.

Project data-derived constants now derive from `DATA_DIR`, so a test or Windows deployment can redirect the whole project data root explicitly.

## Focused regression

Command:

```text
python -m pytest tests/test_stock_qfq_trend.py tests/test_market_index_temperature.py -q
```

Result:

```text
15 passed, 1 existing warning
```

Application import smoke:

```text
105 modules discovered
105 imported
0 failures
```

The module count increased from 104 to 105 because `app.platform_paths` was added.

## Scope boundary

Not changed in Step 11:

- Fixed paths in other application modules.
- Fixed paths in registered scripts.
- Pipeline child-process behavior.
- File locks.
- Temperature multiprocessing.
- latest.parquet publication.
- Dependency manifests.
- Production data or Tongdaxin data.

Those remain later confirmed phases.
