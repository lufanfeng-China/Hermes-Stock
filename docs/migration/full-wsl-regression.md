# Step 20 — Full Old-WSL Regression and Data-Path Completion

Scope: run the complete test suite in the isolated Windows-compatibility worktree, compare it with the migration baseline, repair only migration-caused regressions, and prove selected production data remained byte-identical.

## Environment

```text
Code: /home/lufanfeng/Project-Hermes-Stock-windows
Branch: migration/windows-native
Python: /home/lufanfeng/.venvs/moontdx-china-stock-data/bin/python
Configured data: /home/lufanfeng/Project-Hermes-Stock/data
```

No data update, build, service, commit, or push was run.

## Pre-test production-data baseline

Six non-empty production files were selected across major data domains. For each, the baseline stored byte size, nanosecond mtime, and complete SHA-256:

1. `dataset_stock_industry_current.json`
2. `strategy_pool_plans.json`
3. `snapshot_stock_rps_current.json` for archive trading day 2026-07-31
4. `financial_ts/by_quarter/2026Q3.parquet`
5. `financial_ts/meta.json`
6. `financial_health_peer_snapshot_current.json`

The initially considered RPS Parquet archive was a zero-byte placeholder, so it was replaced before testing by its non-empty JSON counterpart. Production `financial_ts/latest.parquet` did not exist; `meta.json` and the latest quarter file were used instead.

## Baseline

The pre-migration result recorded in `windows-native-baseline.md` was:

```text
1272 passed
4 failed
78 subtests passed
3 warnings
```

The four pre-existing failures were fully identified by node ID and observed assertion.

## Full run 1

```text
1294 passed
13 failed
78 subtests passed
3 warnings
```

Nine failures were new. Failure traces proved that later tests had imported modules from the original repository, not the compatibility worktree.

### Root cause A: test-process import contamination

Three old tests inserted a fixed original-repository path at `sys.path[0]`:

```text
tests/test_backtest_ma25_rps_three_position_v1.py
tests/test_macd_backtest_cash_accounting.py
tests/test_tdx_qfq_kline.py
```

They were redirected to `Path(__file__).resolve().parents[1]`. No assertion changed.

A fourth real-sample test read `ROOT/data` directly:

```text
tests/test_quarterly_profit_real_sample.py
```

It now reads from `app.config.DATA_DIR`, preserving the exact real-sample assertions.

A sequence-sensitive reproduction consisting of the former polluters followed by the newly failing compatibility tests passed:

```text
40 passed
```

## Full run 2

```text
1294 passed
13 failed
78 subtests passed
3 warnings
```

The original-module failures were gone. Nine different failures now reported missing stock-filter, RPS, financial, and watchlist snapshots.

### Root cause B: incomplete centralized data-path coverage

`test_config_exports_resolved_paths_and_active_interpreter` temporarily changed path environment variables, then unconditionally deleted them before reloading `app.config`. This discarded the externally supplied production-data override inside the loaded module. The test now saves every prior value, restores it, and only then reloads config.

More importantly, broad application scanning found runtime modules that still used:

```text
PROJECT_ROOT / "data"
Path(__file__) / "data"
Path("data/...")
```

These bypassed `HERMES_STOCK_DATA_DIR` and would also fail on native Windows when data is restored outside the clone or the process starts from another working directory.

All runtime data consumers found by the scan were rewired to existing centralized exports:

```text
DATA_DIR
DERIVED_FINAL_DIR
WATCHLIST_PATH
```

The affected domains included:

- Handler financial, forecast, buyback, industry, strategy-pool, and technical paths.
- Stock-filter market metrics and distribution.
- RPS history.
- Watchlist, technical-evaluation, and industry-temperature loaders.
- Search snapshots and competitive-edge cache.
- Financial warehouse, sector status, reports, peer snapshots, and health snapshots.
- Relative valuation and undervaluation.
- All-A equal-weight and market-relative-strength snapshots.
- Pipeline task duration and freshness paths.
- Concept and concept-temperature APIs.
- Price-position and PE history readers.

Archive manifest relative-path strings remain intentionally relative; the archive writer resolves them through its explicit context root.

A new whole-application source contract rejects reintroduction of direct project-root/relative runtime data paths.

The affected path/data batch then passed:

```text
107 application modules imported
32 tests passed
```

## Full run 3 — acceptance result

```text
1304 passed
4 failed
78 subtests passed
3 warnings
Duration: 58.50 seconds
```

Compared with baseline:

```text
Passing tests: +32
New failures: 0
Subtests: unchanged at 78
Warnings: unchanged at 3
```

The remaining failures exactly match the documented baseline:

1. `tests/test_all_a_equal_weight_page.py::test_equal_weight_api_route_and_builder_are_registered_before_mrs`
   - Missing handler source-text registration assertion.
2. `tests/test_stock_filter_contract.py::StockFilterContractTest::test_price_five_year_percentile_ascending_sorts_before_pagination_and_stale_last`
   - Expected 52, actual 51.
3. `tests/test_swing_analysis_freshness.py::test_stock_analysis_labels_published_swing_date_and_old_chart_boundary`
   - Missing disclosure text in HTML.
4. `tests/test_wyckoff_pipeline.py::test_wyckoff_daily_command_follows_qfq_sync_and_is_retryable`
   - Expected retry tail Wyckoff task, actual all-A equal-weight task.

No test was deleted, skipped, xfailed, or weakened.

## Final production-data integrity

All six selected files retained identical:

```text
size
mtime_ns
SHA-256
```

Result:

```text
6/6 unchanged
```

## Final static and isolation checks

```text
git diff --check: passed
uv lock --check: passed
Application import: 107/107
Compatibility worktree data/: absent
Compatibility worktree .venv: absent
Original project worktree: clean
```

## Boundary

Step 20 does not save or publish the branch. Commit, push, and any save tag belong to Step 21 and require separate confirmation. It also does not prove native-Windows runtime acceptance; that begins on the new computer after the compatibility branch is saved.
