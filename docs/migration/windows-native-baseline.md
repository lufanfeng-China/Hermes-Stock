# Windows Native Migration Baseline

Recorded: 2026-12-09T08:55:47+08:00

## Purpose

This is the read-only baseline captured before native-Windows compatibility changes. Later work must not introduce additional WSL regressions, modify the source production data during compatibility development, or misclassify pre-existing failures as migration regressions.

## Git anchors

- Source worktree: `/home/lufanfeng/Project-Hermes-Stock`
- Source branch: `main`
- Compatibility worktree: `/home/lufanfeng/Project-Hermes-Stock-windows`
- Compatibility branch: `migration/windows-native`
- Commit: `085be5ad85a08670e9f7fcb614322a7daf0f71a4`
- Recovery tag: `save-latest-progress-20261209-082833`
- Remote: `https://github.com/lufanfeng-China/Hermes-Stock.git`
- Source and compatibility worktrees were clean before this document was created.

## Runtime baseline

- Host: WSL2, `Linux-6.6.114.1-microsoft-standard-WSL2-x86_64-with-glibc2.39`
- Python: `3.12.3`
- Project interpreter: `/home/lufanfeng/.venvs/moontdx-china-stock-data/bin/python`
- pandas: `3.0.2`
- numpy: `2.4.4`
- pyarrow: `24.0.0`
- mootdx: `0.11.7`
- pytest: `9.2.0`

## Service and port baseline

At capture time there was no Project-Hermes-Stock server process and no business TCP listening port. Only Hermes itself and normal WSL system processes were present. Therefore no HTTP/API baseline was fabricated or obtained by starting a service; API status is recorded as `not running at capture time`.

## Storage baseline

- Project `data/`: approximately `24G`
  - `data/archive`: approximately `3.3G`
  - `data/derived`: approximately `20G`
  - `data/user`: approximately `8.0K`
- Tongdaxin root `/mnt/c/new_tdx64`: approximately `16G`
- Hermes data root `/home/lufanfeng/.hermes`: approximately `9.8G` before official backup exclusions
- `/home/lufanfeng/tdx_data` resolves to `/mnt/c/new_tdx64`
- WSL filesystem at capture: `1007G` total, `899G` available
- Windows C: at capture: `475G` total, `144G` available

## Key artifact baseline

| Artifact | Size | Modification time / logical date |
|---|---:|---|
| `dataset_stock_rps_history.parquet` | 97,455,398 bytes | mtime `2026-11-29 17:44:14 +0800` |
| `stock_filter_market_metrics_current.json` | 27,963,978 bytes | mtime `2026-11-30 09:19:22 +0800`; schema `stock-filter-market-metrics-v11` |
| `dataset_industry_temperature_current.json` | 15,081,069 bytes | as-of `2026-11-27`; generated `2026-11-29T10:32:27.184775+00:00` |
| `dataset_concept_temperature_current.json` | 111,651,018 bytes | as-of `2026-11-27`; generated `2026-11-29T10:26:16.438985+00:00` |
| `data/user/strategy_pool_plans.json` | 3,410 bytes | mtime `2026-11-30 08:23:37 +0800` |
| `good_stock_financial_current.json` | — | as-of `2026-11-29`; schema `good-stock-financial-current-v1` |
| `good_stock_undervaluation_current.json` | — | schema `good-stock-undervaluation-current-snapshot-v2` |

RPS history:

- Rows: `11,409,012`
- Minimum trading day: `2013-01-15`
- Maximum trading day: `2026-11-27`
- Columns: `trading_day, market, symbol, price_basis, rps_20, rps_50, rps_120, rps_250`

Tongdaxin directory mtimes observed:

- `/mnt/c/new_tdx64/T0002/export`: `2026-11-19 19:35:50 +0800`
- `/mnt/c/new_tdx64/vipdoc/cw`: `2026-11-11 18:22:50 +0800`

## Test baseline

Command:

```bash
/home/lufanfeng/.venvs/moontdx-china-stock-data/bin/python -m pytest tests/ -q
```

Result:

- `1272 passed`
- `4 failed`
- `78 subtests passed`
- `3 warnings`
- Duration: `114.55s`

Pre-existing failures:

1. `tests/test_all_a_equal_weight_page.py::test_equal_weight_api_route_and_builder_are_registered_before_mrs`
   - Expected text registration for `build_all_a_equal_weight_index` in `app/handler.py` was absent.
2. `tests/test_stock_filter_contract.py::StockFilterContractTest::test_price_five_year_percentile_ascending_sorts_before_pagination_and_stale_last`
   - Expected `total_matched == 52`, actual `51`.
3. `tests/test_swing_analysis_freshness.py::test_stock_analysis_labels_published_swing_date_and_old_chart_boundary`
   - Expected disclosure text `不要求全市场快照同步发布` was absent from `web/stock-analysis.html`.
4. `tests/test_wyckoff_pipeline.py::test_wyckoff_daily_command_follows_qfq_sync_and_is_retryable`
   - Expected retry task tail `build_wyckoff_snapshot`, actual `build_all_a_equal_weight_index`.

Warnings:

- One pytest/anyio deprecation warning.
- Two multiprocessing fork deprecation warnings.

## Integrity check after baseline tests

- Source Git worktree remained clean.
- The RPS history, market-metrics snapshot, and strategy-pool plan file retained their pre-test sizes and mtimes.
- No service was started or stopped.
- No data update was run.

## Regression rule

Compatibility work may retain these four known baseline failures temporarily, but must not add new failures. Any intentional repair of a baseline failure must be isolated, justified, tested, and separately approved; Windows compatibility work must not silently weaken or delete the assertions.
