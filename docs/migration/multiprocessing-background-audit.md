# Multiprocessing and Background-Task Audit

Audit base commit: `085be5ad85a08670e9f7fcb614322a7daf0f71a4`

This step audited the registered daily-update scripts, application background threads, subprocess lifecycle, update-state synchronization, and Windows spawn implications. It did not run an update or modify implementation/data. Machine-readable entrypoint results are in `concurrency-entrypoint-audit.json`.

## Executive conclusion

The registered daily pipeline is safer for Windows than the raw script count suggests:

- All 25 actual registered scripts have a `if __name__ == "__main__"` guard.
- No registered script performs an unguarded data build or publication at import time.
- Seven scripts perform only project-path `sys.path.insert` calls at import time; one of those also inserts the old Linux venv path and must be repaired in the path phase.
- The pipeline currently has no enabled inter-task parallel groups (`PARALLEL_GROUPS = ()`).
- A single in-process `DATA_UPDATE_LOCK` prevents two API-triggered full/sequence/single-task updates in the same server process.
- The one true process-level portability blocker remains concept/industry temperature's explicit `fork` context.

However, the audit found lifecycle defects that should be repaired or explicitly constrained before native-Windows acceptance:

1. Progress-mode subprocess handling can deadlock because stdout is drained before stderr.
2. The progress timeout is not enforced while waiting on stdout iteration.
3. On exceptions the child is killed but not waited/reaped.
4. The on-demand historical builder leaks the parent log handle and uses POSIX detachment semantics.
5. Update exclusivity/state is process-local only; a server restart can forget a running child/update.
6. Text-mode subprocess decoding is implicit and may differ on Windows with Chinese output.

## Registered script entrypoints

The audit extracted 25 actual daily-update scripts from `app/pipeline/commands.py` (excluding the commented optional Kronos task).

Result:

- 25/25 have a `__main__` guard.
- 0/25 have an unguarded top-level build loop.
- 0/25 publish data at import time.

Import-time effects were limited to `sys.path.insert` in:

- `build_concept_temperature.py`
- `build_good_stock_financial_snapshot.py`
- `build_good_stock_undervaluation_current.py`
- `build_market_relative_strength.py`
- `build_stock_filter_fundamental_history.py`
- `build_stock_filter_market_snapshot.py`
- `update_financial_ts.py`

The first six derive the inserted path from the script/project location. `update_financial_ts.py` additionally inserts the fixed old Linux `site-packages` path; Step 5 already classifies that line as a Windows blocker.

## Windows spawn analysis

### Concept/industry temperature

Worker target `_window_worker` is module-level, and the script has a correct `__main__` guard. Those facts are necessary for spawn but not sufficient.

Worker arguments include:

- Mapping structures.
- Thousands of pandas DataFrames.
- Prepared time-series data.
- Output path and window configuration.

Under `spawn`, these values would be serialized and copied to each child. The current memory model and comments explicitly depend on fork copy-on-write. Therefore:

- Initial Windows migration forces serial execution (`jobs=1`).
- It does not switch blindly to spawn.
- POSIX retains existing fork behavior.
- A future Windows-parallel redesign should pass compact file references and let each worker reload only its window inputs.

### Other registered tasks

No other actual registered script requests a multiprocessing context or pool. `ProcessPoolExecutor` occurs in a manual Wyckoff audit script, not the daily pipeline. Historical backtests using `Pool` remain out of migration scope.

## Data-update orchestration

Files:

- `app/pipeline/runner.py`
- `app/pipeline/state.py`

Current contract:

- Full update, sequence update, and single-task update all attempt a non-blocking `DATA_UPDATE_LOCK`.
- The lock is released in `_run_data_update_worker(...).finally`.
- The worker itself runs in a daemon thread.
- Each actual task executes as a child Python process.
- State updates are guarded by `DATA_UPDATE_JOB_STATE_LOCK`.

Positive findings:

- Duplicate API starts in the same server process are rejected.
- Command arguments remain lists, so paths with spaces do not require shell quoting.
- Task dependencies and non-blocking failure policies are explicit.
- Inter-task parallel execution is implemented but currently disabled (`PARALLEL_GROUPS = ()`).
- Windows fallback for `/proc/meminfo` naturally disables memory-gated inter-task parallelism.

## Process-local exclusivity risk

Both `DATA_UPDATE_LOCK` and `DATA_UPDATE_JOB_STATE` exist only in the server process.

Consequences:

- A server restart resets the lock and state to idle.
- If an old child survives the restart, a new server can start a second update against the same data.
- Two separately launched server instances do not share the lock.
- The UI can lose the truthful running state after restart.

This behavior already exists on WSL, but Windows service/process lifetimes may make it more visible.

Initial migration safety rule:

- Run exactly one dashboard server instance.
- Do not restart it during a data update.
- Verify no child update process exists before starting an update after a restart.

Preferred durable follow-up:

- Add a process-wide file lock and persisted owner metadata (PID, task, started time) around the full update lifecycle.
- On startup, reconcile stale state versus a live owner before accepting a new update.

This durable lock is not silently added during path refactoring; it requires its own tests and approval because it changes operational semantics.

## Inter-task parallelism

`PARALLEL_GROUPS` is currently empty. The code retains a threaded grouped-task implementation, but it does not run in current production configuration.

If enabled later:

- Each thread starts and watches one child process.
- Shared progress fields can be overwritten by whichever task emits last.
- Per-task state read-copy-write sequences can lose updates if two threads start/finish simultaneously, despite individual state-update calls being locked.
- Current comments correctly warn that temperature-task parallelism can exhaust memory.

Windows migration rule:

- Keep inter-task parallelism disabled.
- Keep global update concurrency at one.
- Keep concept/industry temperature internally serial on Windows.
- Do not increase concurrency during migration verification.

## Progress-mode subprocess deadlock risk

`_run_data_update_command` starts a child with both stdout and stderr piped. It then:

1. Iterates stdout to EOF.
2. Reads stderr only afterward.
3. Calls `wait(timeout=...)` last.

Risk:

- If the child writes enough stderr to fill the pipe while stdout remains open, the child blocks and the parent remains waiting on stdout: deadlock.
- This is cross-platform, but Windows pipe buffering/encoding can expose it differently.

Required contract before reliable Windows operation:

- Drain stderr concurrently (reader thread or selector-compatible design).
- Continue streaming stdout progress.
- Bound retained output to the configured tail instead of retaining unlimited lines for very long jobs.
- Preserve the exact progress callback contract.

## Timeout defect in progress mode

The timeout is applied only after stdout iteration reaches EOF. A silent or hung child that keeps stdout open may never reach `wait(timeout=...)`, so the nominal task timeout is not actually enforced.

Required behavior:

- Track a monotonic deadline from process start.
- Poll/wait against that deadline while draining streams.
- On expiry, terminate/kill according to platform policy.
- Return the final stdout/stderr tails and mark the task timed out.

## Child cleanup defect

On an exception, current code calls `process.kill()` and immediately raises.

Risk:

- POSIX can retain a zombie until reaped.
- Windows can retain process handles/resources and incomplete pipe-reader state.

Required cleanup:

- Kill/terminate as appropriate.
- Always call `wait()` after kill with a bounded timeout.
- Close stdout/stderr handles.
- Preserve diagnostic tails.

## Text encoding risk

The pipeline uses `text=True` without explicit encoding/error handling. The child scripts emit Chinese progress and errors.

On Windows, console/locale encodings can differ from UTF-8, causing decode failures or corrupted progress.

Required contract:

- Launch project child Python with a deterministic UTF-8 environment (for example `PYTHONIOENCODING=utf-8`).
- Decode with `encoding="utf-8", errors="replace"` or an equivalently tested policy.
- Keep command arguments as lists.
- Test a child that emits Chinese text to both stdout and stderr.

## On-demand historical snapshot builder

File: `app/stock_filter.py`

Current flow:

- Atomically creates `<date>.building`.
- Opens `<date>.log` in the parent.
- Starts a child using `sys.executable` and `start_new_session=True`.
- Passes the open log handle as stdout and stderr.
- Does not explicitly close the parent's log handle after spawn.

Windows risks:

- POSIX detachment semantics do not define the intended Windows process group/lifetime.
- The leaked parent handle can keep the log file locked until garbage collection/process exit.
- A failed spawn after `.building` creation may leave stale state.

Required contract:

- Use a platform-specific background-process options helper.
- Close the parent's log handle immediately after a successful spawn and also on failure.
- Remove or terminally mark `.building` if spawn fails.
- Retain the child-side handle.
- Verify that duplicate requests stay single-flight.
- Verify the process can publish progress and completion on Windows.

## Search-index best-effort background builders

`app/search/index.py` starts MACD and technical-evaluation builders with `sys.executable`, list arguments, and `DEVNULL` streams.

Findings:

- No POSIX-only process flag is used.
- Child lifetime is not tracked.
- Exceptions are intentionally swallowed.
- Multiple requests can potentially start duplicate best-effort builds because there is no persistent single-flight marker in these helpers.

These are not immediate import blockers. Native-Windows smoke tests should verify that missing-date requests do not create runaway duplicate children. A broader single-flight redesign is separate from path compatibility.

## Financial-sector update concurrency

`scripts/update_financial_sector_external.py` processes the 90-stock cohort sequentially. It creates one `requests.Session` and uses it only in that single process.

Positive consequences:

- No shared-session thread-safety issue.
- Per-symbol lock semantics remain simple.
- No Windows spawn issue inside this task.

Migration should not add stock-level parallelism. First make the per-symbol lock portable and retain sequential operation.

## Daemon-thread lifecycle

Data updates run in daemon threads in the HTTP server process.

Consequences:

- Server shutdown does not wait for the thread to finish.
- The child process may receive closed pipes or continue independently depending on platform and shutdown type.
- In-memory status can remain stale or disappear.

Initial Windows operational constraint:

- Do not close/restart the service during a running update.
- The UI must expose running state before shutdown is permitted operationally.

A graceful shutdown/join protocol is useful but is not mixed into the initial path refactor without separate approval.

## Recommended native-Windows concurrency limits

For the first accepted Windows release:

- Dashboard server instances: 1.
- Global data-update jobs: 1.
- Inter-task parallel groups: disabled.
- Concept temperature window jobs: 1.
- Industry temperature window jobs: 1.
- Financial-sector stock workers: 1 (current sequential behavior).
- Historical PIT builders per date: 1 via `.building` protocol.
- No historical/manual multiprocessing script is considered supported.

These limits prioritize semantic equivalence and data safety. Performance optimization comes only after two successful real update cycles.

## Tests required before acceptance

1. Every registered script imports on Windows without executing `main`.
2. Concept/industry temperature clamps Windows to one worker.
3. Concurrent update-start requests yield one accepted and one `data_update_busy` response.
4. Child stdout and stderr can both exceed pipe capacity without deadlock.
5. Timeout fires while a child is silent and keeps pipes open.
6. Killed child is waited/reaped and no process handle remains.
7. Chinese stdout/stderr is preserved or safely replaced without decoder crashes.
8. Historical PIT spawn closes the parent log handle.
9. Historical PIT spawn failure does not leave a permanent `.building` marker.
10. Server restart policy detects or operationally blocks overlap with a surviving child.

## Implementation boundary

The initial Windows compatibility work should implement only what is needed for safe operation:

- Explicit Windows serial temperature mode.
- Cross-platform file locks.
- Cross-platform background Popen options and handle cleanup.
- Robust child stream/timeout/reap behavior.
- Deterministic UTF-8 child I/O.

A durable cross-process update lock, graceful server shutdown, and Windows parallel temperature redesign are valuable follow-ups, but each changes runtime behavior and should be separately approved rather than hidden inside path changes.
