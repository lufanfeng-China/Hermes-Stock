# Step 15 — Windows-Safe Background PIT Spawn

Scope: make the stock-filter historical point-in-time on-demand builder safe on native Windows while preserving the existing POSIX behavior and historical-data contract.

## Initial risks

`app/stock_filter.py::_historical_universe` previously:

- Always passed `start_new_session=True`, a POSIX-only launch option.
- Opened the background log without closing the parent handle.
- Left the request-owned `.building` file behind if log opening or `Popen` failed.
- Checked `lock.exists()` before `lock.touch(exist_ok=False)`, adding an unnecessary time-of-check/time-of-use window.

The child command already used `sys.executable`, a date-specific `--trading-day`, and `--adopt-lock`; those semantics were preserved.

## TDD RED

Extended `tests/test_stock_filter_daily_pit.py` to verify:

- POSIX options use `start_new_session=True` and no `creationflags`.
- Windows options use detached/new-process-group creation flags and no `start_new_session`.
- The parent log handle is closed after successful spawn.
- A failed spawn closes the log and removes the lock owned by that request.
- A duplicate request preserves the existing lock and spawns only once.
- The child command retains `--adopt-lock`.

Initial result:

```text
7 passed, 3 failed
```

The failures matched the expected missing behavior: unclosed handles, no platform option helper, and no failed-spawn lock cleanup.

## GREEN implementation

Added to `app/stock_filter.py`:

- `_BackgroundProcessOptions` typed dictionary.
- `_background_process_options(os_name=None)`.
- `_spawn_historical_builder(as_of_date, lock)`.

Windows launch options:

```text
creationflags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
```

Fallback numeric constants are used only so the Windows branch can be tested while running on POSIX; native Windows uses the constants exposed by `subprocess`.

POSIX launch option:

```text
start_new_session = True
```

The log is opened with a context manager. `Popen` duplicates the redirected handle before returning, so closing the parent's copy does not close the child's output destination.

If log open or spawn fails, cleanup attempts to unlink only the lock already created by this request, then re-raises the original exception.

The pre-check was removed. Lock ownership now depends solely on:

```python
lock.touch(exist_ok=False)
```

A `FileExistsError` means another request owns the lock; the request does not spawn or remove anything.

## Verification

Focused PIT suite:

```text
10 passed
```

PIT/history/data-update related suite:

```text
35 passed, 1 existing anyio/pytest deprecation warning
```

Static/runtime checks:

- `git diff --check`: passed.
- Python compile checks: passed.
- Application modules discovered/imported: 107/107.
- Original project worktree: clean.
- Compatibility worktree `data/`: absent.

## Scope preserved

Unchanged:

- Historical snapshot schema and reuse rules.
- Announcement-date financial cutoff.
- Raw/QFQ date consistency requirements.
- `--adopt-lock` builder ownership contract.
- Historical-condition restrictions and filter algorithms.
- Temperature multiprocessing (Phase 16).
- Parquet latest publication (Phase 17).
- Dependency manifests (Phase 18).
- Full suite (Phase 20).

No real historical build, data update, service restart, commit, or push was performed.
