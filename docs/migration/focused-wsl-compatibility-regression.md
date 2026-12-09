# Step 19 — Focused WSL Compatibility Regression

Scope: run focused regression and static checks for all contracts changed in Steps 11–18. The production data tree was configured read-only; no real data update or service process was started.

## Environment

```text
Project: /home/lufanfeng/Project-Hermes-Stock-windows
Branch: migration/windows-native
Python: /home/lufanfeng/.venvs/moontdx-china-stock-data/bin/python
Data input: /home/lufanfeng/Project-Hermes-Stock/data (read-only test configuration)
```

No project-local `.venv` was created.

## Focused regression group 1

Contracts:

- Platform path resolution and wiring.
- Cross-platform file lock and real process contention.
- Robust subprocess lifecycle.
- Historical PIT background spawn.
- Data-update progress and per-task timeouts.
- Windows serial temperature mode.
- Data-update task ordering and parallel-policy behavior.

Files:

```text
tests/test_platform_paths.py
tests/test_platform_path_wiring.py
tests/test_platform_lock.py
tests/test_platform_process.py
tests/test_stock_filter_daily_pit.py
tests/test_data_update_runner_progress.py
tests/test_data_update_slow_task_timeouts.py
tests/test_temperature_jobs_memory_guard.py
tests/test_data_update_parallel_stage.py
tests/test_data_update_parallel_notice.py
tests/test_data_update_plan.py
```

Result:

```text
66 passed
1 existing anyio/pytest deprecation warning
```

## Focused regression group 2

Contracts:

- Financial external-update lock and API behavior.
- Strategy-pool store, handler, page, and complete read-modify-write lock coverage.
- Data-update status/error output.
- Atomic regular-file latest Parquet publication.
- Financial package refresh and revision replacement.
- Financial warehouse report access.

Files:

```text
tests/test_financial_sector_external_update.py
tests/test_financial_sector_update_api.py
tests/test_strategy_pool.py
tests/test_strategy_pool_handler.py
tests/test_strategy_pool_page.py
tests/test_stock_score_data_update_status.py
tests/test_financial_ts_latest_publication.py
tests/test_update_financial_ts_package_refresh.py
tests/test_update_financial_ts_revisions.py
tests/test_financial_warehouse_reports.py
```

Result:

```text
94 passed
1 existing anyio/pytest deprecation warning
```

Combined focused result:

```text
160 passed
```

## Dependency and import checks

```text
uv lock --check: passed
Locked resolution: 48 packages
Changed Python files: compile passed
OpenAI intentionally blocked: yes
Application modules: 107 discovered, 0 import failures
```

The blocked-OpenAI probe confirms that the optional AI extra remains optional for base application imports.

## Platform dependency checks

Business code under `app/` was scanned for direct top-level imports of:

```text
fcntl
msvcrt
```

Result:

```text
0 hits
```

Platform-specific lock modules remain isolated in `app/platform_lock.py` through delayed imports.

## Machine-specific path checks

A broad scan of every historical script still finds legacy machine-specific paths. These belong to archival research/backtest scripts and were never part of the Windows operational migration scope; they are not misreported as production-path compliance.

The actual contracts were scanned separately:

```text
19 core path-consumer files: 0 forbidden literal hits
25 registered production update scripts: 0 forbidden literal hits
```

Forbidden patterns included the old WSL home, `/mnt/c/new_tdx64`, the old desktop username, and the old WSL venv path.

## Safety and isolation

```text
git diff --check: passed
Compatibility worktree data/: absent
Compatibility worktree .venv: absent
Original project worktree: clean
Remaining /tmp/hermes-verify-*.py before final probe: 0
```

No production data file, Tongdaxin file, running service, or current venv was modified.

## Verification-command corrections

Two command/helper mistakes occurred without exercising product code incorrectly:

1. The initial group-2 command referenced nonexistent `tests/test_strategy_pool_store.py`; pytest stopped during collection and ran no tests. The command was rebuilt from the actual file list.
2. The first literal-scan helper executed a test module source without defining `__file__`; it was replaced with AST extraction of the whitelist constant.

Neither was a product failure or required implementation changes.

## Boundary

This focused suite does not replace Phase 20. The full `tests/` regression, baseline comparison against the four documented pre-migration failures, and selected production-data integrity checks remain pending explicit confirmation.
