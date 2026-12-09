# Step 12 — Core and Registered-Script Path Wiring

Scope: replace machine-specific paths in the approved core application and daily-script whitelist with centralized values from `app.config` / `PlatformPaths`. Historical/manual research scripts were intentionally not changed.

## TDD evidence

New test:

- `tests/test_platform_path_wiring.py`

Extended:

- `tests/test_platform_paths.py`

Initial RED result:

```text
5 failed, 4 passed
```

The failures proved:

- `tdx_signals_dir` did not yet exist.
- POSIX hq_cache/blocknew paths did not preserve old WSL behavior.
- 45 machine-specific path literals remained in the 18-file whitelist.
- Application modules still owned duplicate path constants.

Final path-contract result:

```text
9 passed, 1 existing warning
```

## Central path extension

Added `tdx_signals_dir`.

Actual old-WSL prerequisite checks found that both the copied `~/tdx_data/T0002/...` directories and the client `/mnt/c/new_tdx64/T0002/...` directories exist. Existing production code used the copied home paths for hq_cache, signals, and blocknew, so the resolver now preserves that behavior:

WSL/POSIX:

```text
TDX daily:     ~/tdx_data
TDX CW:        ~/tdx_data/vipdoc/cw
TDX hq_cache:  ~/tdx_data/T0002/hq_cache
TDX signals:   ~/tdx_data/T0002/signals
TDX blocknew:  ~/tdx_data/T0002/blocknew
TDX QFQ:       /mnt/c/new_tdx64/T0002/export
```

Windows:

```text
TDX daily:     C:/new_tdx64/vipdoc
TDX CW:        C:/new_tdx64/vipdoc/cw
TDX hq_cache:  C:/new_tdx64/T0002/hq_cache
TDX signals:   C:/new_tdx64/T0002/signals
TDX blocknew:  C:/new_tdx64/T0002/blocknew
TDX QFQ:       C:/new_tdx64/T0002/export
```

## Core application files wired

- `app/handler.py`
- `app/search/index.py`
- `app/tdx/kline.py`
- `app/stock_filter.py` (added during Phase 13 verification after an omitted data-root consumer was exposed)
- `app/stock_filter_scope.py`
- `app/wyckoff_snapshot.py`
- `app/relative_valuation/daily_pe_percentile.py`
- `app/industry/heatmap.py`
- `app/archive/jobs.py`
- `app/pipeline/commands.py`
- `app/pipeline/runner.py`

Key effects:

- mootdx daily readers now use `TONGDAXIN_DIR`.
- Raw client readers use `TDX_INSTALL_DIR` where the prior path was the client root.
- TNF/config/signals sources use hq_cache/signals config paths.
- Concept mapping uses `TDX_QFQ_EXPORT_DIR`.
- Kronos uses optional `KRONOS_ROOT`; absence is explicit instead of inserting a user path.
- Pipeline interpreter/path constants come from `app.config`.
- Project dataset paths use `DATA_DIR`/`DERIVED_FINAL_DIR`.
- Heatmap `source_dataset` is a stable logical `data/derived/...` identifier even when physical data lives outside the worktree.

## Registered/operational scripts wired

- `scripts/sync_tdx_qfq_exports.py`
- `scripts/parse_industry_dataset.py`
- `scripts/build_concept_temperature.py`
- `scripts/build_macd_signals.py`
- `scripts/refresh_rps_daily.py`
- `scripts/build_stock_filter_pe_percentile_snapshot.py`
- `scripts/update_financial_ts.py`
- `scripts/financial_ts_builder.py`

The fixed Linux site-packages injection was removed from both financial scripts. They now import the project configuration after adding only the repository root to `sys.path` when launched by absolute script path.

## Test realignment

Updated machine-specific test expectations to derive paths from `app.pipeline.commands.PROJECT_ROOT`:

- `tests/test_data_update_plan.py`
- `tests/test_data_update_runner_progress.py`

Updated data-root-aware tests:

- `tests/test_industry_heatmap.py`
- `tests/test_industry_temperature_scope.py`

No assertion was removed or weakened. Tests now verify logical/configured paths rather than one user's checkout.

## Focused regression

The first broad focused run produced:

```text
115 passed, 6 failed
```

The failures identified two path-test hardcodes and four tests that required ignored production data unavailable in the compatibility worktree.

After wiring `DATA_DIR`, correcting test path contracts, and running against the old project's read-only data root:

```text
121 passed, 1 existing anyio/pytest warning
```

No update/build command was run; the data root was read only.

## Static and import verification

- 19 approved implementation files scanned (18 at initial Phase 12 completion plus the authorized `app/stock_filter.py` correction).
- Forbidden machine-specific path hits: 0.
- Application modules discovered: 105.
- Application modules imported: 105.
- Import failures: 0.
- `git diff --check`: passed.

Forbidden patterns included:

- `/home/lufanfeng`
- `/mnt/c/new_tdx64`
- `Sky.Lu`
- fixed `moontdx-china-stock-data` venv paths

The centralized OS defaults in `app/platform_paths.py` are intentionally outside the consumer whitelist.

## Test side-effect cleanup

Importing `financial_ts_builder` initially created only an empty ignored worktree directory because that legacy module calls `mkdir` at import time.

Evidence:

```text
files: 0
bytes: 0
```

The explicit empty directory chain was removed with `rmdir`. The wiring test was changed to inspect builder path assignments without importing the side-effectful module. Final verification confirms:

```text
worktree_data=absent
```

Production data was never written or modified.

## Scope boundary preserved

Not changed:

- Cross-platform file locking (`fcntl`/`msvcrt`) — Phase 13.
- Subprocess streaming/timeout/reap — Phase 14.
- Background PIT creation flags — Phase 15.
- Temperature fork/Windows serial behavior — Phase 16.
- Real-file latest Parquet publication — Phase 17.
- Dependency manifest/lock — Phase 18.
- Full suite — Phase 20.
- Historical/manual research scripts.
