# Native Windows x64 Compatibility Specification and Implementation Plan

> **For Hermes:** Execute this plan only after explicit user confirmation for each numbered implementation phase. Use TDD. Do not modify `main`; work only in `/home/lufanfeng/Project-Hermes-Stock-windows` on `migration/windows-native`.

**Goal:** Make Project-Hermes-Stock run natively on Windows 11 x64/Intel from `C:` while preserving the old WSL installation, data semantics, audited outputs, and rollback path.

**Architecture:** Centralize all external paths behind a pure, testable platform-path resolver; keep project data relative to the repository; use the active project interpreter for child tasks; isolate OS-specific file locking and process creation in small adapters; keep Windows data-update concurrency at one; publish real files instead of Linux symlinks. Build a minimal dependency manifest instead of copying or freezing the WSL virtual environment.

**Tech stack:** Python 3.12 x64, pathlib, stdlib HTTP server, pandas/NumPy/PyArrow, mootdx, PyMuPDF, requests, uv, pytest, vanilla HTML/JS.

---

## 1. Authoritative target

- OS: Windows 11 64-bit.
- Architecture: x64 / AMD64.
- Processor platform: Intel.
- Drives: `C:` only.
- WSL: not used on the new computer.
- Recommended code root: `C:\StockSystem\Project-Hermes-Stock`.
- Recommended project venv: `C:\StockSystem\venvs\hermes-stock`.
- Tongdaxin installation: `C:\new_tdx64` unless overridden.
- Project data: `<project>\data`.
- Optional output root: `C:\StockSystem\output` unless overridden.
- Hermes runtime and project Python environment remain separate.

The old computer remains supported at:

- Code: `/home/lufanfeng/Project-Hermes-Stock`.
- Recovery tag: `save-latest-progress-20261209-082833`.
- Recovery commit: `085be5ad85a08670e9f7fcb614322a7daf0f71a4`.
- Existing WSL data and Tongdaxin paths continue to work.

## 2. Non-negotiable safety rules

1. Never implement on `main`.
2. Use only `/home/lufanfeng/Project-Hermes-Stock-windows` and branch `migration/windows-native`.
3. Each implementation phase requires explicit user confirmation.
4. If a phase fails, stop in that phase; do not advance automatically.
5. Use explicit `git add <file...>` paths; never `git add -A`.
6. Do not push, merge, tag, or delete worktrees without explicit confirmation.
7. Do not modify, rebuild, move, or delete production `data/` during WSL compatibility tests.
8. Tests that write files use `tmp_path`, `TemporaryDirectory`, or an explicitly temporary copied fixture.
9. Do not modify or recopy Tongdaxin during compatibility implementation.
10. Do not copy the WSL venv to Windows.
11. Do not install project packages into Hermes's Python.
12. Do not accept a silent fallback from QFQ to raw prices.
13. Do not increase data-update concurrency during migration.
14. Do not call a focused test run “the full suite.”
15. A Windows version change in NumPy/pandas must be disclosed and regression-tested.

## 3. Scope

### In scope

- Central external-path resolution.
- Core service/API path consumers.
- Seven registered daily scripts with fixed paths.
- Cross-platform file locking.
- Windows-safe child process lifecycle and encoding.
- Windows serial temperature builds.
- Real-file `latest.parquet` publication.
- Minimal dependency declaration and lock.
- Focused and full WSL tests.
- Native-Windows setup, import tests, full tests, API/browser smoke tests.
- Two real trading-day data updates before cutover.

### Explicitly out of scope for initial migration

- The 83 historical/manual research scripts listed in `fixed-path-audit.json`.
- Windows multiprocessing optimization for temperature jobs.
- Multiple dashboard service instances.
- Distributed/cross-host data-update coordination.
- Changing financial scoring, strategy logic, RPS semantics, or UI behavior.
- Kronos as a core requirement.
- Replacing the HTTP server framework.
- Refactoring every `os.replace` call without a demonstrated Windows failure.
- Copying or changing Tongdaxin data.

## 4. Platform path contract

### New module

Create:

```text
app/platform_paths.py
```

Expose a frozen dataclass or equivalent immutable object:

```python
@dataclass(frozen=True)
class PlatformPaths:
    project_root: Path
    data_dir: Path
    tdx_install_dir: Path
    tdx_daily_dir: Path
    tdx_qfq_export_dir: Path
    tdx_cw_dir: Path
    tdx_blocknew_dir: Path
    tdx_hq_cache_dir: Path
    tdx_signals_dir: Path
    output_dir: Path
    kronos_root: Path | None
```

Expose a pure resolver whose inputs can be supplied by tests:

```python
def resolve_platform_paths(
    *,
    project_root: Path,
    environ: Mapping[str, str] | None = None,
    os_name: str | None = None,
    home: Path | None = None,
) -> PlatformPaths:
    ...
```

### Environment variables

Use these exact variables:

```text
HERMES_STOCK_DATA_DIR
HERMES_STOCK_TDX_INSTALL_DIR
HERMES_STOCK_TDX_DAILY_DIR
HERMES_STOCK_TDX_QFQ_EXPORT_DIR
HERMES_STOCK_TDX_CW_DIR
HERMES_STOCK_OUTPUT_DIR
HERMES_STOCK_KRONOS_ROOT
```

Compatibility rule:

- Existing `TDX_CW_DIR` remains accepted temporarily as a lower-priority alias.
- `HERMES_STOCK_TDX_CW_DIR` wins if both are present.
- Emit no secrets or full environment dump.

### Defaults

Project paths:

- `data_dir = project_root / "data"` on both OSes.

Windows defaults:

- `tdx_install_dir = Path("C:/new_tdx64")`.
- `tdx_daily_dir = tdx_install_dir / "vipdoc"`.
- `tdx_qfq_export_dir = tdx_install_dir / "T0002/export"`.
- `tdx_cw_dir = tdx_install_dir / "vipdoc/cw"`.
- `tdx_blocknew_dir = tdx_install_dir / "T0002/blocknew"`.
- `tdx_hq_cache_dir = tdx_install_dir / "T0002/hq_cache"`.
- `tdx_signals_dir = tdx_install_dir / "T0002/signals"`.
- `output_dir = Path("C:/StockSystem/output")`.

POSIX/old-WSL defaults:

- `tdx_install_dir = Path("/mnt/c/new_tdx64")`.
- `tdx_daily_dir = Path.home() / "tdx_data"` to preserve the old raw-reader layout.
- `tdx_cw_dir = tdx_daily_dir / "vipdoc/cw"` to preserve the existing WSL financial-reader default.
- `tdx_blocknew_dir = tdx_daily_dir / "T0002/blocknew"`.
- `tdx_hq_cache_dir = tdx_daily_dir / "T0002/hq_cache"`.
- `tdx_signals_dir = tdx_daily_dir / "T0002/signals"`.
- QFQ export derives from `tdx_install_dir`.
- `output_dir = Path.home() / "output"` unless overridden.

No username such as `lufanfeng` or `Sky.Lu` may appear in implementation defaults.

### Validation

Path resolver must not require every external path to exist at import time. Each feature validates only the path it needs and returns an explicit, auditable error. QFQ freshness checks remain unchanged.

## 5. Required implementation files

### Create

- `app/platform_paths.py`
- `app/platform_lock.py`
- `app/platform_process.py`
- `tests/test_platform_paths.py`
- `tests/test_platform_lock.py`
- `tests/test_platform_process.py`
- `tests/test_financial_ts_latest_publication.py`
- `pyproject.toml` after the dependency decision gate.
- `uv.lock` after successful resolution.

### Modify: central/application

- `app/config.py`
- `app/pipeline/commands.py`
- `app/pipeline/runner.py`
- `app/financial/sector_external_update.py`
- `app/strategy_pool.py`
- `app/handler.py`
- `app/search/index.py`
- `app/tdx/kline.py`
- `app/stock_filter_scope.py`
- `app/stock_filter.py`
- `app/wyckoff_snapshot.py`
- `app/relative_valuation/daily_pe_percentile.py`
- `app/industry/heatmap.py`
- `app/archive/jobs.py`

### Modify: registered scripts

- `scripts/sync_tdx_qfq_exports.py`
- `scripts/parse_industry_dataset.py`
- `scripts/build_concept_temperature.py`
- `scripts/build_macd_signals.py`
- `scripts/refresh_rps_daily.py`
- `scripts/build_stock_filter_pe_percentile_snapshot.py`
- `scripts/update_financial_ts.py`
- `scripts/financial_ts_builder.py`

### Modify/add tests as required

- `tests/test_financial_sector_external_update.py`
- `tests/test_strategy_pool.py`
- `tests/test_stock_filter_daily_pit.py`
- `tests/test_data_update_runner_progress.py`
- `tests/test_data_update_parallel_stage.py`
- `tests/test_temperature_jobs_memory_guard.py`
- `tests/test_update_financial_ts_package_refresh.py`
- `tests/test_update_financial_ts_revisions.py`
- Any existing path-source tests identified by focused failures.

## 6. File lock contract

Create `app/platform_lock.py` with one context manager used by both financial external updates and strategy-pool persistence.

Required API:

```python
@contextmanager
def exclusive_file_lock(lock_path: Path):
    ...
```

Behavior:

- Create parent directory.
- Open lock file in binary append/update mode.
- Ensure at least one byte exists before Windows byte-range locking.
- Windows: use `msvcrt.locking` on byte zero.
- POSIX: use `fcntl.flock` exclusively.
- Always unlock and close in `finally`.
- Never swallow lock-acquisition errors as if the write succeeded.
- Preserve the existing full read-modify-write critical section.

`app/financial/sector_external_update.py` must no longer import `fcntl` unconditionally.

`app/strategy_pool.py` must remove its duplicated OS-specific lock implementation and use the shared helper without changing JSON semantics.

## 7. Child process contract

Create `app/platform_process.py`.

### Project interpreter

All project child commands use:

```python
sys.executable
```

Remove fixed venv strings from `app/config.py`, `app/pipeline/commands.py`, and `app/pipeline/runner.py`.

### Deterministic text I/O

Child environment includes:

```text
PYTHONIOENCODING=utf-8
PYTHONUTF8=1
```

Parent pipes use:

```python
encoding="utf-8"
errors="replace"
```

### Streaming runner

Provide a tested helper capable of:

- Streaming stdout line-by-line to the existing progress callback.
- Draining stderr concurrently.
- Enforcing timeout from process start, including silent children.
- Retaining bounded stdout/stderr tails.
- Killing/terminating on timeout or parent exception.
- Calling `wait()` after kill.
- Closing all pipe handles.
- Returning return code and captured tails.

The helper must not use `shell=True`.

### Background process options

Provide a helper returning platform-specific options:

- POSIX: `start_new_session=True`.
- Windows: tested `creationflags` suitable for a detached background child without opening an unwanted console window.

Do not set both incompatible option families.

## 8. Historical PIT background build contract

In `app/stock_filter.py`:

1. Retain single-flight `.building` creation.
2. Open the log file only around spawn.
3. Pass the log handle to child stdout/stderr.
4. Close the parent's log handle immediately after successful spawn.
5. Close it on spawn failure.
6. If spawn fails, remove or terminally mark the newly created `.building` marker.
7. Keep `--adopt-lock` behavior.
8. Use `sys.executable`.
9. Use the platform background-process helper.

A duplicate request for the same date must not start a second child.

## 9. Temperature build contract

In `scripts/build_concept_temperature.py`:

- POSIX/WSL retains current fork-based auto-concurrency.
- Native Windows forces `jobs=1`.
- Explicit `--jobs > 1` on Windows must be clamped with an explicit message or rejected with an actionable message; it must not attempt `get_context("fork")`.
- Concept and industry temperature remain sequential in the data-update runner.
- `PARALLEL_GROUPS` stays empty.
- No spawn-based DataFrame fan-out is added in initial migration.

## 10. Financial time-series latest publication

Linux symlink publication is removed as a cross-platform dependency.

In `scripts/financial_ts_builder.py`:

- Publish the quarterly file first.
- Create a temporary real file for `latest.parquet` in the same directory.
- Copy bytes from the selected quarter file or write the same validated table.
- `flush`/`fsync` where applicable.
- Atomically replace `latest.parquet`.
- Final `latest.parquet` must be a regular file, not a symlink.

Existing metadata remains authoritative for the selected quarter. Consumers should prefer metadata/quarter selection where available.

Restore handling:

- The old backup contains a Linux symlink.
- During Windows restore, do not rely on creating that symlink.
- Materialize `latest.parquet` as a regular copy of the manifest-selected `2026Q1.parquet` before service acceptance.

## 11. Dependency contract and decision gate

### Manifest

Use:

```text
pyproject.toml
uv.lock
```

Groups:

- Core runtime: NumPy, pandas, PyArrow, mootdx, requests, PyMuPDF, PyYAML.
- Optional AI: openai.
- Development: pytest.
- Kronos excluded from base lock; separate optional procedure.

### NumPy/pandas resolution

Installed WSL versions:

- NumPy 2.4.4.
- pandas 3.0.2.

Phase 10 proved both exact versions are available as CPython 3.12 Windows AMD64 wheels from PyPI's simple index:

- `numpy-2.4.4-cp312-cp312-win_amd64.whl`
- `pandas-3.0.2-cp312-cp312-win_amd64.whl`

The exact pair and the rest of the 47-package stack resolved in a no-cache Windows-target uv dry-run. NumPy, pandas, and PyArrow were also downloaded/unpacked into an isolated temporary target and all three reported `cp312-cp312-win_amd64`; the temporary directory was deleted.

Decision gate:

1. Recommend preserving the exact current NumPy 2.4.4 and pandas 3.0.2 versions for initial migration.
2. Do not combine a data-library upgrade with the OS migration.
3. Require user approval of this exact pair before manifest creation.
4. Still run clean-environment, focused data/schema, full test, and native-Windows gates before accepting the lock.

Do not use a blind `pip freeze`.

## 12. Implementation phases and confirmation gates

Each phase below is a separate user-confirmed execution step.

### Phase 10: Dependency-resolution spike — completed

**Objective:** Resolve installable NumPy/pandas candidates without touching production venv.

**Files:**

- Used random temporary directories outside the repository.
- Updated migration documentation with results.

**Evidence:**

- No custom uv/PIP index environment variables were present; uv defaulted to PyPI.
- The uv cache held only Linux manylinux artifacts for the current exact versions.
- PyPI simple index exposed exact CPython 3.12 Windows AMD64 wheels.
- The exact current 47-package stack resolved with `--no-cache --no-config --python-platform x86_64-pc-windows-msvc --python-version 3.12 --only-binary :all:`.
- NumPy 2.4.4, pandas 3.0.2, and PyArrow 24.0.0 were downloaded into a temporary target and verified as `cp312-cp312-win_amd64`.
- All temporary directories were deleted; no production venv changed.

**Recommendation:** Approve the current exact NumPy 2.4.4 and pandas 3.0.2 pair for the initial migration.

**Stop condition:** Met — user approved NumPy 2.4.4 and pandas 3.0.2 for the initial migration. Manifest creation remains deferred to Phase 18.

### Phase 11: Platform-path resolver (TDD) — completed

**Objective:** Centralize all Windows/WSL external paths.

**Files:**

- Create `tests/test_platform_paths.py`.
- Create `app/platform_paths.py`.
- Modify `app/config.py`.

**RED tests:**

- Windows defaults resolve under `C:/new_tdx64`.
- WSL daily root resolves under `Path.home()/tdx_data`.
- Environment overrides win.
- `HERMES_STOCK_TDX_CW_DIR` wins over legacy `TDX_CW_DIR`.
- No username appears in returned defaults.

**Commands:**

```text
python -m pytest tests/test_platform_paths.py -q
```

**GREEN evidence:**

- RED run failed 6 tests for missing `app.platform_paths` / config exports.
- GREEN run passed 6/6 platform-path tests.
- Focused QFQ and market-index regression passed 15/15 tests.
- All 105 application modules (104 existing plus the new module) imported successfully.
- Old WSL defaults remain `~/tdx_data`, `~/tdx_data/vipdoc/cw`, and `/mnt/c/new_tdx64/T0002/export`.
- No production data or original worktree was modified.

### Phase 12: Replace core and registered-script fixed paths — completed

**Objective:** Wire all in-scope consumers to `PlatformPaths`.

**Files:** 11 core application consumers, pipeline command/runner modules, and 8 registered/operational script files listed in the Step 12 report.

**RED evidence:**

- Initial path-contract run: 5 failed, 4 passed.
- Failures covered missing signals/config-root fields, 45 machine-specific literals, and uncentralized module constants.

**GREEN evidence:**

- Path contract: 9 passed.
- Focused behavior/integration set: 121 passed after explicitly pointing the compatibility worktree at the old project's read-only data root.
- 19 whitelisted implementation files scanned with zero forbidden machine-specific literals.
- All 105 application modules imported successfully.
- The compatibility worktree contains no generated `data/` directory.
- Historical/manual scripts were excluded and remain unchanged.
- QFQ staleness blockers and calculation algorithms were not changed.
- Full suite remains deferred to Phase 20.

### Phase 13: Cross-platform file lock (TDD) — completed

**Objective:** Make JSON/state locking importable and safe on both OSes.

**Files:**

- Created `tests/test_platform_lock.py`.
- Created `app/platform_lock.py`.
- Modified `app/financial/sector_external_update.py`.
- Modified `app/strategy_pool.py`.

**RED evidence:** 5/5 tests failed because the shared adapter did not exist and both business modules still owned platform-specific locking.

**GREEN evidence:**

- Simulated POSIX branch acquires/releases flock.
- Simulated Windows branch seeds one byte, locks/unlocks one byte, and closes its handle.
- Exception inside context still unlocks.
- Two real processes serialize writes on the host OS.
- Platform modules are imported lazily; Windows import no longer reaches top-level `fcntl`.
- The adapter also serializes same-process threads by normalized lock-file path.
- Platform-lock suite: 5 passed.
- Initial related suite: 55 passed and 1 path-prerequisite test failed; after the authorized repair, final combined lock/business suite: 61 passed.
- Phase 12 path contract after the repair: 9 passed.
- Full suite remains deferred to Phase 20.

### Phase 14: Robust process runner (TDD) — completed

**Objective:** Fix encoding, deadlock, timeout, and reap behavior.

**Files:**

- Created `tests/test_platform_process.py`.
- Created `app/platform_process.py`.
- Modified `app/pipeline/runner.py`.
- Modified `app/pipeline/commands.py`.
- Realigned `tests/test_data_update_slow_task_timeouts.py` and `tests/test_stock_score_data_update_status.py` to the shared-runner seam.

**RED evidence:** 6/6 tests failed because the shared runner and delegation points did not exist.

**Dynamic helper scripts:** created under pytest `tmp_path`, not the repository.

**GREEN evidence:**

- Child writes Chinese stdout/stderr using explicit UTF-8 with replacement for invalid bytes.
- Dedicated reader threads drain both pipes beyond normal capacity without deadlock.
- Silent child times out by wall clock.
- Timed-out child is killed, waited/reaped, and returns captured text on `TimeoutExpired`.
- Progress callback receives complete stdout lines on the caller thread.
- Non-zero exit preserves full stdout and stderr.
- Pipe handles are closed after completion.
- Runner uses per-task timeout values; timeout messages report the actual value rather than a hard-coded 1800 seconds.
- Minute-date probe in `commands.py` uses the same runner.
- Platform-process suite: 6 passed.
- Final combined process/data-update/status suite: 68 passed.
- Full suite remains deferred to Phase 20.

**Test-isolation incident:** two legacy tests initially mocked `subprocess.run` after the seam moved to `run_process`, so one test invocation unintentionally launched three early worktree tasks. It created only three ignored files under the compatibility worktree (`tdx_qfq_export_sync.json` and two industry membership JSON files; about 9.7 MB). The exact files and resulting empty directories were removed. Production data was not targeted or modified, and final verification requires the worktree `data/` directory to be absent.

### Phase 15: Background PIT process (TDD) — completed

**Objective:** Make on-demand historical builds Windows-safe.

**Files:**

- Modified `tests/test_stock_filter_daily_pit.py`.
- Modified `app/stock_filter.py`.

**RED evidence:** 3 tests failed and 7 passed. Failures proved the parent log handle stayed open, Windows/POSIX option selection did not exist, and failed spawn left the owned lock behind.

**GREEN evidence:**

- Windows options contain `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` and do not include `start_new_session`.
- POSIX options retain `start_new_session=True`.
- Parent log handle closes after successful or failed spawn.
- Failed log open/spawn removes only the lock atomically created by that request.
- Existing lock is never adopted or deleted by a duplicate request.
- Duplicate request spawns exactly once.
- The child command still uses the current `sys.executable` and `--adopt-lock`.
- The prior `exists()`/`touch()` TOCTOU window was removed; `touch(exist_ok=False)` remains the atomic ownership boundary.
- PIT focused suite: 10 passed.
- PIT/history/data-update related suite: 35 passed.
- Full suite remains deferred to Phase 20.

### Phase 16: Windows serial temperature mode (TDD) — completed

**Objective:** Prevent Windows fork/spawn hazards.

**Files:**

- Modified `tests/test_temperature_jobs_memory_guard.py`.
- Modified `scripts/build_concept_temperature.py`.
- `tests/test_data_update_parallel_stage.py` required no change because the shipped `PARALLEL_GROUPS=()` policy already runs every data-update task separately.

**RED evidence:** 3 tests failed and 5 passed. The missing behavior was the platform-aware jobs resolver and a Windows-safe `build_windows` entry point.

**GREEN evidence:**

- `resolve_jobs(...)` returns one job for native Windows in both automatic and explicit modes.
- A visible message identifies the requested value and the forced `jobs=1` result.
- `build_windows(...)` independently clamps direct Windows calls before the `get_context('fork')` line, so callers cannot bypass the CLI resolver.
- POSIX explicit jobs and memory-based automatic jobs remain unchanged.
- POSIX serial/parallel output parity remains covered and passed.
- Concept and industry scopes share the same protected implementation.
- The shipped data-update policy still runs concept and industry temperature as separate sequential tasks.
- Focused jobs guard suite: 8 passed.
- Temperature/data-update related suite: 79 passed.
- Full suite remains deferred to Phase 20.

### Phase 17: Real-file latest Parquet publication (TDD) — completed

**Objective:** Remove symlink dependency.

**Files:**

- Created `tests/test_financial_ts_latest_publication.py`.
- Modified `scripts/financial_ts_builder.py`.
- Restored the `app.pipeline.runner.TONGDAXIN_PYTHON` compatibility export after explicit user authorization when the related path-contract regression exposed the Phase 14 omission.

**RED evidence:** after correcting a test-harness-only repeated NumPy import issue, the clean RED result was 5 failed. Missing behavior was the publication helper, atomic-copy dependencies, force preservation, and symlink removal.

**GREEN evidence:**

- `latest.parquet` is published as a regular file with bytes identical to the selected quarter file.
- The temporary file is generated by `tempfile.mkstemp` in the destination directory.
- The temporary file is flushed and file-fsynced before publication.
- `os.replace` atomically replaces the prior latest file; the parent directory is additionally fsynced where supported.
- Copy or replace failure preserves the prior valid latest file and removes the temporary file.
- Repeating publication for the same quarter is safe.
- `--force` no longer deletes the prior latest file before a successful replacement exists.
- Importing the builder no longer creates the output directory as a side effect.
- Focused publication suite: 5 passed.
- Financial refresh/warehouse/path/data-update related suite: 36 passed.
- Full suite remains deferred to Phase 20.

### Phase 18: Dependency manifest — completed

**Objective:** Produce reproducible core/AI/dev dependency groups.

**Files:**

- Created `pyproject.toml`.
- Created `uv.lock`.

**Approved direct versions:**

- NumPy 2.4.4.
- pandas 3.0.2.
- PyArrow 24.0.0.

**Dependency groups:**

- Core: mootdx, NumPy, pandas, PyArrow, PyMuPDF, PyYAML, requests.
- Optional `ai`: OpenAI SDK.
- Development `dev`: pytest.
- akshare/openpyxl remain outside the migration baseline because they occur only in unregistered historical research scripts, not the dashboard or 25 registered daily-update scripts.

**GREEN evidence:**

- `uv lock --check`: passed.
- Universal lock resolution: 48 packages including the virtual project.
- Windows CPython 3.12 x64 binary-only dry-run from the locked export: 47 install packages resolved.
- Required environment marker: native Windows AMD64.
- Core import probe with OpenAI intentionally blocked: 107/107 app modules imported.
- Clean temporary WSL Python 3.12 environment installed the locked core+AI+dev export.
- `uv pip check`: 46 installed Linux packages checked; all compatible (the Windows-only colorama marker accounts for the platform count difference).
- Clean-environment app import: 107/107 succeeded.
- The temporary environment was removed and the existing project venv was not modified.
- Full suite remains deferred to Phase 20.

### Phase 19: Focused WSL compatibility suite — completed

Focused tests for all changed contracts were run with the current project venv explicitly and production data configured read-only.

**Test result:**

- Platform/path/lock/process/PIT/temperature/data-update group: 66 passed.
- Financial external update/strategy pool/data-update state/latest publication group: 94 passed.
- Combined focused total: 160 passed.
- Existing warning: one anyio/pytest deprecation warning per pytest invocation.

**Additional checks:**

- `uv lock --check`: passed; 48 packages resolved.
- Changed implementation/test Python files compile: passed.
- Application modules with OpenAI intentionally blocked: 107/107 imported.
- Direct `fcntl`/`msvcrt` imports outside the platform adapter: 0.
- Nineteen path-contract implementation files with machine-specific literals: 0 hits.
- Twenty-five registered production update scripts with machine-specific literals: 0 hits.
- `git diff --check`: passed.
- Compatibility worktree `data/`: absent.
- Project-local `.venv`: absent.
- Original project worktree: clean.
- Remaining `/tmp/hermes-verify-*.py` scripts before final ad-hoc verification: 0.

Two verification-command issues were corrected without implementation changes: an initially listed nonexistent `test_strategy_pool_store.py`, and a scan helper that tried to execute a test module without defining `__file__`. Neither was a product/test failure.

The full suite was subsequently completed in Phase 20.

### Phase 20: Full old-WSL regression — completed

Command:

```text
/home/lufanfeng/.venvs/moontdx-china-stock-data/bin/python -m pytest tests/ -q
```

**Migration baseline:**

```text
1272 passed, 4 failed, 78 subtests passed, 3 warnings
```

**First full run:**

```text
1294 passed, 13 failed, 78 subtests passed, 3 warnings
```

Nine new failures exposed two migration-test issues: three old tests inserted the original repository into `sys.path[0]`, causing later tests to load original modules, and one real-sample test bypassed `HERMES_STOCK_DATA_DIR`.

**Second full run after test isolation redirects:**

```text
1294 passed, 13 failed, 78 subtests passed, 3 warnings
```

The original-module failures were eliminated. Nine different data-dependent failures exposed incomplete Phase 12 coverage: application modules still bound runtime data to `PROJECT_ROOT/data` or relative `data/...` paths, and the platform-path reload test discarded an externally supplied data override.

All application runtime data consumers were rewired to `DATA_DIR`, `DERIVED_FINAL_DIR`, or other centralized config exports. A whole-`app/` source contract now rejects direct project-root/relative runtime data paths. The environment-reload test now restores pre-existing values before reloading config.

**Final full run:**

```text
1304 passed, 4 failed, 78 subtests passed, 3 warnings
```

The four failures exactly match the documented pre-migration node IDs and observed reasons:

1. `tests/test_all_a_equal_weight_page.py::test_equal_weight_api_route_and_builder_are_registered_before_mrs`
2. `tests/test_stock_filter_contract.py::StockFilterContractTest::test_price_five_year_percentile_ascending_sorts_before_pagination_and_stale_last`
3. `tests/test_swing_analysis_freshness.py::test_stock_analysis_labels_published_swing_date_and_old_chart_boundary`
4. `tests/test_wyckoff_pipeline.py::test_wyckoff_daily_command_follows_qfq_sync_and_is_retryable`

**Acceptance:**

- New failures beyond the four documented baseline failures: 0.
- Tests weakened, deleted, or skipped: 0.
- Additional passing tests versus baseline: 32.
- Six selected production-data files retained identical size, nanosecond mtime, and SHA-256.
- Compatibility worktree `data/`: absent.
- Project-local `.venv`: absent.
- Original `/home/lufanfeng/Project-Hermes-Stock`: clean.
- `git diff --check`: passed.
- `uv lock --check`: passed.

### Phase 21: Save compatibility branch

Only after user confirmation:

- Explicitly add approved implementation/test/dependency/docs files.
- Commit to `migration/windows-native`.
- Push that branch only if authorized.
- Create a save tag only if authorized.
- Do not merge to `main`.

## 13. Native-Windows installation phase

This begins only on the new computer after the compatibility branch is saved.

1. Install Git and uv for Windows x64.
2. Clone the repository into `C:\StockSystem\Project-Hermes-Stock`.
3. Check out `migration/windows-native`.
4. Create Python 3.12 x64 environment at `C:\StockSystem\venvs\hermes-stock`.
5. Install locked core and dev groups.
6. Run `uv pip check`.
7. Set external path environment variables if defaults differ.
8. Restore project data from OneDrive parts.
9. Validate every part hash and reconstructed archive hash.
10. Extract data without requiring symlink privilege.
11. Materialize `latest.parquet` as a real file.
12. Verify source file count/bytes and representative hashes.
13. Keep Tongdaxin validation separate; do not modify its data.

## 14. Native-Windows acceptance tests

### Dependency/import

- Python reports 3.12 x64.
- `pip/uv check` reports no broken requirements.
- All 107 app modules import.
- All 25 registered scripts import without running `main`.

### Focused/full tests

- All new cross-platform focused tests pass.
- Full suite has no new failures relative to WSL baseline.

### Data readers

- Read representative raw daily bar.
- Read representative QFQ export.
- Read representative CW finance package.
- Read representative JSON and Parquet snapshots.
- Read one financial-sector PDF with PyMuPDF.
- Confirm QFQ latest date equals required RPS trading date before enabling strategy signals.

### API

Launch with project venv Python. Verify:

- Root/dashboard route.
- Stock search.
- Stock detail/analysis.
- Stock screener.
- Industry/concept APIs.
- RPS/data freshness endpoints.
- Data-update status endpoint.
- Historical-date request and background-build behavior.

### Browser

Verify in a real browser:

- Unified header/menu.
- Current and historical screens.
- Full-data filtering, not current-page filtering.
- Industry-member modal.
- Financial annual-before-quarter ordering.
- No console errors or failed API requests.

### Process behavior

- Two simultaneous update starts yield one accepted and one busy response.
- A silent test child times out and disappears.
- Chinese progress displays correctly.
- Historical PIT log can be reopened/renamed after spawn.
- Temperature jobs report one worker on Windows.

## 15. Two-real-trading-day gate

Before considering cutover, run and audit at least two real trading-day updates on Windows.

For each day record:

- Trading date.
- Start/end time.
- Task outcomes.
- Failed/skipped task details.
- RPS continuity and first missing-gap check.
- QFQ source freshness.
- Industry/concept temperature dates.
- Financial snapshot dates/report periods.
- Key file sizes/hashes.
- API freshness values.
- Browser evidence.

Acceptance:

- Both updates finish without data corruption.
- No stale date is presented as current.
- No missing RPS middle date is hidden by a later max date.
- Failed non-blocking tasks remain visible and retryable.
- Results remain available after service restart.

## 16. Cutover and rollback

### Cutover conditions

All of the following are required:

- Windows x64 dependency environment reproducible from lock.
- Focused and full tests meet gates.
- Data restore hashes pass.
- API/browser acceptance passes.
- Two real trading-day updates pass.
- User explicitly approves cutover.

### Rollback

If Windows validation fails:

1. Stop using the Windows instance; do not merge the branch.
2. Keep OneDrive backup and Windows data for diagnosis.
3. Continue operating old WSL project at recovery tag/main.
4. Do not copy partially updated Windows datasets back over WSL production data.
5. Fix only in the compatibility branch and repeat the failed gate.

The old WSL installation remains the trusted operational fallback until explicit cutover approval.

## 17. Final definition of done

Migration is complete only when:

- Native Windows 11 x64 service runs from the dedicated project venv.
- No core/runtime file contains user-specific fixed paths.
- Core imports contain no unconditional POSIX-only module.
- Windows runs temperature builds serially.
- Child process I/O, timeout, cleanup, and encoding tests pass.
- `latest.parquet` is a regular file.
- Dependency lock recreates on clean Windows.
- Full suite introduces no regression beyond documented baseline.
- API and browser checks pass.
- Two real trading-day updates pass.
- User explicitly approves cutover.
- Old WSL recovery remains intact until then.
