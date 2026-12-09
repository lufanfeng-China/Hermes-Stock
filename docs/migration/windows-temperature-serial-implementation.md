# Step 16 — Native Windows Serial Temperature Mode

Scope: prevent concept/industry temperature window builders from selecting POSIX `fork` on native Windows. This phase does not change temperature formulas, datasets, data-update task order, or POSIX concurrency.

## Initial state

`scripts/build_concept_temperature.py` selected jobs as follows:

- `--jobs > 0`: use the explicit value.
- Otherwise: use CPU and available-memory heuristics.
- Any effective value above one called `multiprocessing.get_context('fork')`.

That is valid for the existing WSL/POSIX deployment but invalid on native Windows. Replacing `fork` with `spawn` would serialize/copy the large frame collection into workers and was explicitly rejected for the first Windows version.

The data-update runner already ships with:

```python
PARALLEL_GROUPS = ()
```

Therefore concept and industry temperature tasks already execute one after another. No runner change was needed.

## TDD RED

Added tests to `tests/test_temperature_jobs_memory_guard.py` for:

- Windows automatic jobs resolve to one.
- Windows explicit `jobs=4` resolves to one.
- The clamp returns/prints a visible explanation.
- A direct Windows call to `build_windows(..., jobs=4)` never requests a multiprocessing context.
- POSIX explicit jobs remain unchanged.
- POSIX automatic memory-based jobs remain unchanged.

Initial result:

```text
5 passed, 3 failed
```

The failures were the expected missing `resolve_jobs` function and missing platform guard on `build_windows`.

## GREEN implementation

Added:

```python
resolve_jobs(requested_jobs, window_count, frames_mb, platform_name=None)
```

Native Windows behavior:

```text
automatic request -> jobs=1
explicit request >1 -> jobs=1
```

Visible message example:

```text
Windows 原生模式禁用 fork 窗口并行：请求 jobs=4，强制 jobs=1
```

`build_windows` also has an independent platform guard. This prevents a caller that bypasses the CLI resolver from reaching:

```python
multiprocessing.get_context('fork')
```

The CLI help now states that native Windows always uses one job.

POSIX behavior remains:

- Explicit jobs are honored.
- Automatic jobs use the existing CPU/memory calculation.
- Multi-job builds continue using `fork`.
- Serial and parallel output parity is unchanged.

Both concept and industry temperature builds use the same script and therefore share the protection.

## Verification

Focused jobs guard suite:

```text
8 passed
```

Temperature and data-update related suite:

```text
79 passed
```

Warnings:

- One existing anyio/pytest deprecation warning.
- Two POSIX multiprocessing warnings from the existing parity test intentionally exercising `fork` in the multithreaded pytest process.

Static/runtime checks:

- `git diff --check`: passed.
- Python compile checks: passed.
- Application modules discovered/imported: 107/107.
- Original project worktree: clean.
- Compatibility worktree `data/`: absent.

## Scope preserved

Unchanged:

- Temperature score and level formulas.
- Heat-history and streak calculations.
- Concept and industry membership inputs.
- Output schemas and paths.
- POSIX memory guard and concurrency cap.
- Data-update task order.
- Parquet publication (Phase 17).
- Dependency manifests (Phase 18).
- Full suite (Phase 20).

No real temperature build, data update, service restart, commit, or push was performed.
