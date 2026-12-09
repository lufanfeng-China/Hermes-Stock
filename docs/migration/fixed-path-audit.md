# Fixed-Path Audit for Native Windows

Audit base commit: `085be5ad85a08670e9f7fcb614322a7daf0f71a4`

Scope: `app/`, `scripts/`, `tests/`, and `web/`. This step was read-only with respect to implementation and production data. The complete line-level machine-readable result is in `fixed-path-audit.json`.

## Executive conclusion

A clone cannot currently run natively on Windows without compatibility changes. The blocking paths are concentrated enough to address additively:

- 11 production `app` files contain OS/user-specific paths.
- 7 scripts in the actual daily-update command registry contain blocking paths.
- 1 optional Kronos pipeline script contains Linux-only paths.
- 13 tests contain fixed-path assumptions or fixtures.
- 83 historical/manual research scripts contain fixed paths but are not part of the current service or registered daily-update pipeline; they are deliberately deferred.
- No `web/*.html` or `web/*.js` file contains a matched filesystem path.

The migration must centralize runtime paths first, then wire only the production service and active daily-update scripts. Bulk-editing all 83 historical scripts would add risk without helping the current Windows service.

## Raw occurrence counts

Occurrences overlap when one literal matches more than one category.

| Pattern class | Occurrences |
|---|---:|
| `/home/lufanfeng` | 150 |
| `/mnt/<drive>/` | 83 |
| Tongdaxin root literals | 115 |
| `/tmp` | 34 |
| fixed virtual-environment paths | 14 |
| `Desktop/output` | 39 |
| fixed Windows username/path | 40 |

There are 115 affected files in total: 11 production app + 7 active pipeline + 1 optional pipeline + 83 historical/manual + 13 tests.

## Existing portable foundations

These parts are already suitable and should be retained:

- `app/config.py` derives `PROJECT_ROOT` from `Path(__file__).resolve()`.
- Most project-owned data paths derive from `PROJECT_ROOT / "data"`.
- `scripts/serve_stock_dashboard.py` derives its root and contains no fixed OS/user path.
- The frontend contains no local filesystem path.
- `scripts/update_financial_ts.py` already supports `TDX_CW_DIR`, although its fallback and manual `site-packages` injection are Linux-specific.

## P0 — production blockers that must be changed

### Central configuration and child interpreter

1. `app/config.py`
   - Fixed WSL interpreter: `/home/lufanfeng/.venvs/moontdx-china-stock-data/bin/python`.
   - Fixed TDX root: `/home/lufanfeng/tdx_data`.
   - Fixed QFQ export: `/mnt/c/new_tdx64/T0002/export`.
2. `app/pipeline/commands.py`
   - Repeats the fixed interpreter and TDX root.
   - All registered update commands inherit these values.
3. `app/pipeline/runner.py`
   - Repeats the fixed WSL interpreter.

Decision for later implementation:

- Child Python commands should default to `sys.executable`, ensuring the server and update jobs use the same active venv on both WSL and Windows.
- A deliberate environment override may be retained for operational recovery, but no user-specific interpreter path will remain as the default.

### Service/API source readers

4. `app/handler.py`
   - Three raw TDX `Reader.factory` calls use `/home/lufanfeng/tdx_data`.
   - Concept-source file uses `/mnt/c/new_tdx64/T0002/signals/extern_sys.txt`.
   - Optional Kronos import uses `/home/lufanfeng/Kronos`.
5. `app/search/index.py`
   - SH/SZ/BJ symbol-table paths are fixed under `/home/lufanfeng/tdx_data`.
   - Several reader calls and a subprocess argument use that root.
   - Another internal TDX root is `/mnt/c/new_tdx64`.
6. `app/tdx/kline.py`
   - Fixed WSL interpreter and `/mnt/c/new_tdx64`.
7. `app/stock_filter_scope.py`
   - Fixed `概念板块.txt` path.
8. `app/wyckoff_snapshot.py`
   - Fixed QFQ export path.
9. `app/relative_valuation/daily_pe_percentile.py`
   - Public/default argument hard-codes `/mnt/c/new_tdx64`.
10. `app/industry/heatmap.py`
    - Fixed WSL interpreter and TDX root.
11. `app/archive/jobs.py`
    - Fixed interpreter, TDX root, industry/config files, and concept source.
    - Also uses string-prefix comparisons against the old WSL path to decide source metadata; these must become path-independent provenance checks rather than Windows-string substitutions.

### Active daily-update scripts

The command registry contains 25 actual scripts plus one commented optional Kronos script. Seven actual scripts have blocking literals:

1. `scripts/sync_tdx_qfq_exports.py`
   - Fixed `/mnt/c/new_tdx64/T0002/export`.
2. `scripts/parse_industry_dataset.py`
   - Fixed `tdxhy.cfg`, `tdxzs3.cfg`, and `tdxzs.cfg` under `/home/lufanfeng/tdx_data`.
   - Path-prefix provenance logic is OS-specific.
3. `scripts/build_concept_temperature.py`
   - Fixed `概念板块.txt` path.
4. `scripts/build_macd_signals.py`
   - Fixed TDX root.
5. `scripts/refresh_rps_daily.py`
   - Fixed TDX root.
6. `scripts/build_stock_filter_pe_percentile_snapshot.py`
   - Fixed raw TDX root.
7. `scripts/update_financial_ts.py`
   - `TDX_CW_DIR` override exists, but fallback is WSL-only.
   - Manually inserts the old Linux venv's `site-packages`; this is invalid on Windows and must be removed once dependencies are installed normally.

The other registered scripts already use project-relative paths or imported application services and do not contain matched fixed paths.

## P1 — optional/secondary runtime paths

### Kronos

- `scripts/predict_kronos.py` uses `/home/lufanfeng/Kronos` and the WSL TDX root.
- `app/handler.py` also inserts `/home/lufanfeng/Kronos`.
- Kronos is optional and currently commented out of the daily rebuild chain.

Decision:

- Add a configurable `KRONOS_ROOT` only if the feature remains enabled on Windows.
- Missing Kronos must degrade gracefully and must not block the core dashboard, daily update, or migration acceptance.

### Legacy archive

`app/archive/jobs.py` is not in the current workbench update command list, but it is production application code and may still be invoked independently. Its paths are therefore migrated after the core path boundary, not dismissed as a historical script.

## P2 — tests that must follow the production contract

Thirteen test files contain path assumptions or fixtures:

- `tests/test_data_update_plan.py`
- `tests/test_data_update_runner_progress.py`
- `tests/test_tdx_qfq_kline.py`
- `tests/test_macd_backtest_cash_accounting.py`
- `tests/test_backtest_ma25_rps_three_position_v1.py`
- `tests/test_research_pre_surge_confirmation_v1.py`
- `tests/test_swing_structure.py`
- `tests/test_swing_presentation.py`
- `tests/test_audit_wyckoff_event_quality.py`
- `tests/test_stock_score_adjustment.py`
- `tests/test_update_financial_ts_revisions.py`
- `tests/test_build_industry_relative_valuation_snapshot_script.py`
- `tests/test_industry_heatmap.py`

Classification:

- Tests asserting the literal old interpreter/project path must be changed to assert the portable command contract, not merely updated to a new username.
- `/tmp` fixtures should use pytest temporary directories or `tempfile`; however fixture-only strings that intentionally test source metadata may remain when platform-neutral behavior is explicit.
- Desktop research-fixture paths are not core runtime tests and should be made optional/fixture-driven rather than required for test collection.
- No test will be deleted or weakened to obtain Windows compatibility.

## P3 — deferred historical/manual scripts

Eighty-three historical, backtest, scan, one-off repair, and report scripts contain fixed paths. Common patterns are:

- Hard-coded `Project-Hermes-Stock` root.
- `/mnt/c/new_tdx64` or `/home/lufanfeng/tdx_data`.
- `/mnt/c/Users/Sky.Lu/Desktop/output`.
- `/tmp` caches.
- Manual `sys.path.insert` calls.

These scripts are not called by `app/pipeline/commands.py` and are not required to start the dashboard or complete the current daily pipeline. They are excluded from the first compatibility implementation.

Deferred does not mean deleted. A later optional cleanup can migrate research scripts in families using the same centralized path contract. Any script selected for future research must be checked before use on Windows.

The complete names and line-level matches for all 83 files are retained in `fixed-path-audit.json`.

## Proposed centralized path boundary (not implemented in this step)

The next design stage should expose typed `Path` values from one module, with environment overrides and platform-preserving defaults:

- `PROJECT_ROOT` — derived from the repository, not user-configured by default.
- `DATA_DIR` — default `PROJECT_ROOT / "data"`.
- `TDX_DIR` — WSL default resolves the existing `/home/lufanfeng/tdx_data`; Windows default `C:/new_tdx64`.
- `TDX_QFQ_EXPORT_DIR` — default `TDX_DIR / "T0002/export"`.
- `TDX_CW_DIR` — default `TDX_DIR / "vipdoc/cw"`.
- `OUTPUT_DIR` — configurable; Windows target `C:/StockSystem/output`.
- `PYTHON_EXECUTABLE` — default `sys.executable`.
- `KRONOS_ROOT` — optional, no core-runtime requirement.

Old WSL behavior must remain the default on the old machine when no overrides are set. Windows paths use forward slashes in configuration and logs.

## Implementation order forced by this audit

1. Write failing tests for the centralized path contract.
2. Implement the path boundary in `app/config.py` or a dedicated path module.
3. Rewire interpreter selection in pipeline commands/runner.
4. Rewire service/API app modules.
5. Rewire the seven actual update scripts.
6. Update only the tests that assert affected contracts.
7. Run focused tests and the recorded full WSL baseline.
8. Leave the 83 historical/manual scripts unchanged in the first pass.

## Acceptance rules

- No production app or actual registered pipeline file may retain `/home/lufanfeng`, `/mnt/c`, `Sky.Lu`, or a fixed old venv path after the core compatibility stage, except explicit compatibility defaults isolated in one configuration boundary.
- `web/` remains filesystem-agnostic.
- The old WSL machine must resolve exactly the same source/data paths by default.
- Native Windows must resolve `C:/new_tdx64` and the project venv without source edits.
- No raw-price or QFQ source may silently fall back to the wrong basis.
- Historical/manual scripts are not represented as Windows-compatible until separately migrated and tested.
