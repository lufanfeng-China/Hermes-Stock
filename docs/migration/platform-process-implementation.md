# Step 14 — Robust Cross-Platform Process Runner

Scope: unify bounded subprocess execution for the data-update runner and minute-data probe. This phase does not change background PIT spawn options, temperature multiprocessing, Parquet publication, or dependency manifests.

## Initial risks

The progress-enabled branch in `app/pipeline/runner.py`:

1. Iterated stdout to EOF before reading stderr.
2. Could deadlock when stderr filled its pipe.
3. Could block before reaching `wait(timeout=...)`, making the timeout ineffective.
4. Called `kill()` on exceptions without guaranteed `wait()`/reap.
5. Relied on the platform locale for text decoding.
6. Did not explicitly guarantee pipe closure.

The no-progress branch used `subprocess.run`, which drained both pipes safely but did not share explicit UTF-8 behavior or the progress implementation.

`app/pipeline/commands.py` had a separate `subprocess.run` path for minute-date detection.

## TDD RED

Created `tests/test_platform_process.py` with six tests. Helper scripts are written only under pytest `tmp_path`.

The tests cover:

- 2,500 stdout lines and 2,500 stderr lines, each large enough to exceed normal pipe capacity.
- Silent 60-second child with a 0.25-second timeout.
- POSIX proof that the timed-out child is both gone and already reaped.
- Chinese UTF-8 stdout/stderr.
- Non-zero exit code with complete captured output.
- Stdout progress callback line delivery.
- Closed stdout/stderr handles after normal completion.
- Pipeline runner delegation with the per-task timeout.
- Minute-date probe delegation with its 60-second timeout.

Initial result:

```text
6 failed
```

Expected causes:

- `app.platform_process` did not exist.
- `runner.py` and `commands.py` had no `run_process` delegation point.

## GREEN implementation

Created `app/platform_process.py` with `run_process(...)`.

Behavior:

- Always starts a non-shell child with separate stdout and stderr pipes.
- Uses `text=True`, `encoding="utf-8"`, and `errors="replace"`.
- Starts one reader thread per pipe so neither can block the child.
- Reader threads append complete output and enqueue line events.
- The caller thread invokes the stdout callback, preserving the previous callback threading contract.
- Uses a wall-clock deadline independent of output activity.
- On timeout or callback exception, kills a still-running child and always waits.
- Joins reader threads and closes both pipe handles.
- Raises standard `subprocess.TimeoutExpired` with captured string stdout/stderr.
- Returns `subprocess.CompletedProcess[str]` for zero and non-zero exits.

Integrated:

- `app/pipeline/runner.py`: both progress and no-progress modes now delegate to `run_process`.
- `app/pipeline/commands.py`: minute-date detection delegates to `run_process`.

The task command table, task ordering, timeout table, retry subsets, and failure policies were not changed.

Timeout messages now report `exc.timeout`, so 3,600/7,200-second tasks no longer incorrectly claim a fixed 1,800-second limit.

## GREEN evidence

Platform-process tests:

```text
6 passed
```

All data-update/status tests:

```text
62 passed
```

Final combined result:

```text
68 passed, 1 existing anyio/pytest deprecation warning
```

The worktree `data/` directory was asserted absent after the final run.

## Test-isolation incident and cleanup

Two existing status tests mocked `pipeline_runner.subprocess.run`. Once the implementation moved to `pipeline_runner.run_process`, those mocks no longer intercepted execution. An initial regression command unintentionally started the first few worktree update tasks and ran for about 77 seconds before a later task failed.

Inspection found exactly three generated files under the compatibility worktree:

```text
data/derived/cache/tdx_qfq_export_sync.json
data/derived/datasets/final/dataset_stock_industry_current.json
data/derived/datasets/final/snapshot_stock_industry_membership.json
```

Total size was about 9.7 MB. The command did not point at the original production data root.

The exact three files were removed, followed by `rmdir` of only the resulting empty directories. The tests were corrected to mock `pipeline_runner.run_process`. Final verification confirms the compatibility worktree has no `data/` directory.

## Scope and safety

- No existing service was stopped or restarted.
- No intentional update/build command was run against production data.
- Original project and Tongdaxin data were not modified.
- Full suite remains Phase 20.
- No commit or push was performed.
