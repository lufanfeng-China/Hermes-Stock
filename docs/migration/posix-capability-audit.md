# POSIX Capability Audit for Native Windows

Audit base commit: `085be5ad85a08670e9f7fcb614322a7daf0f71a4`

Scope: production `app/`, registered daily-update scripts and their operational dependencies, tests, and historical/manual scripts. No implementation or production data was modified. Exact AST findings are stored in `posix-capability-audit.json`.

## Executive conclusion

The core project has four native-Windows blockers:

1. `app/financial/sector_external_update.py` imports and uses `fcntl` unconditionally.
2. `scripts/build_concept_temperature.py` explicitly requests multiprocessing context `fork`.
3. `scripts/financial_ts_builder.py` publishes `latest.parquet` as a Linux symbolic link.
4. `app/stock_filter.py` uses POSIX-oriented `start_new_session=True` for an on-demand background builder.

The project does **not** use `shell=True`, `os.system`, or a core Bash/GNU-utility subprocess pipeline in the audited runtime. Most subprocesses already pass argument lists and are structurally portable after interpreter/path centralization.

Many modules use `os.replace` for atomic publication. File replacement is supported on Windows, but Windows denies replacement when another process still holds the destination open. These paths need targeted native-Windows tests; they are not automatically classified as defects.

## P0 blocker 1 — unconditional `fcntl`

File:

`app/financial/sector_external_update.py`

Current behavior:

- Imports `fcntl` at module import time.
- Opens one lock file per stock.
- Uses `fcntl.flock(..., LOCK_EX)` across the full read-modify-write update.
- Unlocks with `LOCK_UN`.

Impact:

- Native Windows has no `fcntl`; importing this module fails before any update runs.
- The daily pipeline registers `update_financial_sector_external`, so this blocks the financial-sector update path and may block app imports depending on module registration.

Required compatibility contract:

- Introduce one shared cross-platform file-lock abstraction.
- POSIX: preserve `fcntl.flock` semantics.
- Windows: use `msvcrt.locking` on a seeded byte in a binary lock file.
- Preserve the same critical section: acquire before the latest read, hold through processing and terminal status publication, release in `finally`.
- Test two-process exclusion, exception release, and queued second writer behavior.

Existing reference implementation:

`app/strategy_pool.py` already branches on `os.name == "nt"` and uses `msvcrt` versus `fcntl`. It is a useful starting point, but should not be copy-pasted. A shared helper avoids two subtly different lock contracts.

## Existing dual-platform lock — verify, not assume

File:

`app/strategy_pool.py`

Current Windows branch:

- Opens `<plans>.lock` in binary append mode.
- Seeds one byte when empty.
- Seeks to byte zero.
- Locks one byte with `msvcrt.LK_LOCK`.
- Unlocks in `finally`.

Current publication:

- Writes a temp JSON in the destination directory.
- Flushes and `fsync`s it.
- Re-reads and parses the temp JSON.
- Replaces the destination with `os.replace`.

Assessment:

- Design is directionally correct.
- Native Windows tests are still required for lock contention and replacement while readers are active.
- The implementation should be routed through the same shared lock helper used by financial-sector status rather than maintained separately.

## P0 blocker 2 — forced `fork`

File:

`scripts/build_concept_temperature.py`

Current behavior:

- Calculates a memory-based worker count.
- Uses `multiprocessing.get_context('fork')` when jobs exceed one.
- Relies on inherited in-memory mappings, thousands of DataFrames, and prepared series.
- Comments explicitly assume fork copy-on-write behavior.

Impact:

- Windows supports `spawn`, not `fork`.
- Replacing the context string with `spawn` is not a safe one-line fix: all worker arguments would be pickled, multiplying memory and startup cost and possibly failing on serialization.
- The same script builds concept and industry temperature and is in the real daily pipeline twice.

Safe first Windows contract:

- Keep current fork-based bounded parallelism on POSIX.
- Force `jobs=1` on Windows for the initial migration.
- Reject or clamp an explicit Windows `--jobs > 1` with a clear explanation; do not attempt an unvalidated spawn of the full frame map.
- Keep output schema and calculation identical.
- After migration, a separate optimization may redesign workers to reload compact shared inputs per window.

Existing fallback observation:

The available-memory reader returns `None` when `/proc` is unavailable, which tends to choose one job automatically. This is not sufficient because a user can explicitly pass `--jobs > 1`; the platform contract must be explicit and tested.

## P0 blocker 3 — Linux symbolic link publication

File:

`scripts/financial_ts_builder.py`

Current behavior:

```text
latest.parquet -> <latest-period>.parquet
```

Impact:

- Windows symlink creation may require Developer Mode or elevated privileges.
- OneDrive/NTFS transfer can change link semantics.
- The existing backup contains exactly one Linux symlink, confirming this is active historical state.

Dependency nuance:

`update_financial_ts.py` imports `load_cw_zip` from `financial_ts_builder.py`; importing the module does not execute the symlink publication block. The link is nevertheless part of warehouse construction/recovery and must be portable before native-Windows restore is accepted.

Required contract:

- Consumers should resolve the latest real period from warehouse metadata or period filenames.
- If a `latest.parquet` compatibility artifact is retained, publish a real file copy atomically rather than requiring a symlink.
- Do not duplicate a large file unless a consumer actually requires that alias.
- Add tests for latest-period selection and stale/missing alias behavior.

## P0 blocker 4 — background process detachment

File:

`app/stock_filter.py`

Current behavior:

- On demand, creates a `.building` lock and log.
- Spawns `build_stock_filter_fundamental_history.py` with `start_new_session=True`.
- The builder is expected to outlive the HTTP request and publish progress.

Impact:

- `start_new_session` expresses POSIX session semantics.
- Windows needs an explicit process creation policy if the background build must survive independently of the request/server console.

Required contract:

- Centralize detached/background Popen keyword selection.
- POSIX: preserve `start_new_session=True`.
- Windows: use an approved `creationflags` combination after a focused process-lifecycle test.
- Keep stdout/stderr log handles valid and explicitly close the parent copy after spawn.
- Preserve the existing `.building`/progress protocol and prevent duplicate builders.

Other asynchronous `Popen` calls in `app/search/index.py` use argument lists and `sys.executable` without POSIX-only flags. They are not import blockers, but their lifetime/error behavior should be included in Windows smoke tests.

## Subprocess audit

Core runtime subprocesses appear in:

- `app/pipeline/commands.py`
- `app/pipeline/runner.py`
- `app/search/index.py`
- `app/industry/heatmap.py`
- `app/tdx/kline.py`
- `app/archive/jobs.py`
- `app/financial/sector_external_runtime.py`
- `app/financial/ai_report.py`
- `app/handler.py`
- `scripts/update_financial_ts.py`

Findings:

- Commands are passed as lists, not interpolated shell strings.
- No audited core call uses `shell=True`.
- No audited core call uses `os.system`.
- No core subprocess invokes Bash, `grep`, `sed`, `awk`, `cp`, `mv`, `rm`, `chmod`, or `chown` as a required pipeline component.
- Most portability risk is the fixed interpreter/path found in Step 5, not shell quoting.
- The pipeline runner's `subprocess.run`/`Popen` loop is structurally cross-platform.

Windows tests must still cover:

- Unicode/Chinese paths.
- Paths containing spaces.
- Timeouts and process termination.
- Streaming stdout/stderr without deadlock.
- Exit-code propagation.
- Child interpreter identity.

## Atomic publication audit

Production/app and registered scripts use `os.replace` extensively for JSON and Parquet publication, including:

- Strategy-pool plans.
- Historical stock-filter progress.
- Swing and Wyckoff snapshots.
- Task-duration history.
- Financial-sector state.
- RPS history.
- Financial warehouse periods and metadata.
- Market, valuation, health, and screener snapshots.

Positive properties:

- Temp files are generally created in the destination directory, preserving same-filesystem atomic replacement.
- Most writers close and often `fsync` before replacement.
- Several tests already verify failure retention and atomic-current semantics.

Windows-specific risks:

- Replacement fails if any reader keeps the target open.
- Antivirus/OneDrive scanning can briefly hold new files.
- `Path.replace` and `os.replace` need bounded retry only for well-defined transient sharing violations; blind retry can hide real permission errors.
- Directory replacement is materially different from file replacement and must not be generalized from file tests.

Initial migration rule:

- Do not rewrite all atomic publishers preemptively.
- Add a Windows-focused helper/test only where a real sharing violation is reproduced.
- Verify old-file retention, new-file integrity, and no partial current pointer.

## Temporary paths

Findings:

- Core application and registered pipeline do not rely on hard-coded `/tmp` business paths.
- Core code generally uses `tempfile`, which is platform-aware.
- The 34 `/tmp` literals found in Step 5 are in historical/manual scripts or test fixtures.
- Historical scripts remain deferred.
- Tests should move real temporary files to `tmp_path`/`TemporaryDirectory` when touched by the compatibility work.

## Permissions and filesystem metadata

- No core runtime requirement for POSIX `chmod`, `chown`, or executable mode was found.
- Python/PowerShell launchers on Windows therefore do not need Unix permission emulation.
- The data backup preserves POSIX mode metadata for disaster recovery, but Windows runtime correctness must not depend on it.

## Process-pool audit

- The only core forced process context is the `fork` use in concept/industry temperature.
- `ProcessPoolExecutor` was found in `scripts/audit_wyckoff_event_quality.py`, a manual audit script, not the registered daily pipeline.
- Historical backtests using `multiprocessing.Pool` are deferred and are not represented as Windows-compatible.
- No direct `os.fork` call was found.

## Test coverage gap

Existing tests cover many atomic-publish contracts, but no current test proves:

- Financial-sector lock import and exclusion on Windows.
- Strategy-pool `msvcrt` contention using real processes.
- Windows concept-temperature serial fallback.
- Portable latest-quarter publication without symlinks.
- Windows detached historical-snapshot builder lifecycle.
- Replacement behavior under a deliberately open destination handle.

These become mandatory focused tests before native-Windows acceptance.

## Implementation order forced by this audit

1. Add failing tests for a shared file-lock adapter.
2. Implement the adapter and route strategy pool plus financial-sector state through it.
3. Add failing tests for Windows concept-temperature job selection.
4. Implement explicit Windows serial fallback while preserving POSIX fork behavior.
5. Add failing tests for latest-quarter resolution/publication without a symlink requirement.
6. Implement portable financial warehouse latest handling.
7. Add tests for platform-specific detached subprocess options.
8. Implement the background-process adapter.
9. Run atomic publication focused tests on WSL.
10. Run the same focused tests on native Windows before the first real data update.

## Acceptance rules

- Importing every production module succeeds on native Windows.
- The financial-sector lock preserves full read-modify-write exclusion on both platforms.
- Windows never requests a `fork` context.
- Financial warehouse consumers do not require symlink privileges.
- Background snapshot creation remains single-flight and survives the HTTP request lifecycle.
- Atomic publishers either pass native-Windows tests or receive narrowly scoped sharing-violation handling.
- No historical/manual script is claimed to be Windows-compatible without separate tests.
