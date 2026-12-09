# Step 13 — Cross-Platform File Lock Implementation

Scope: replace platform-specific locking embedded in business modules with one import-safe adapter. No subprocess lifecycle, background-process, temperature-worker, Parquet-publication, or dependency-manifest work was included.

## Initial findings

`app/strategy_pool.py` already had inline Windows/POSIX branches, plus a per-path `threading.RLock`.

`app/financial/sector_external_update.py` imported `fcntl` unconditionally at module import time. That prevents the dashboard from importing on native Windows before any update is attempted.

Both business critical sections were already correctly scoped:

- Strategy pool: lock wraps complete read—validate—modify—atomic replace.
- Financial external status: per-symbol lock wraps load—processing publish—processor—final/failure publish.

The implementation preserved those boundaries.

## TDD RED

Created `tests/test_platform_lock.py` with five tests:

1. Simulated POSIX acquire/release.
2. Simulated Windows one-byte seed, acquire, and release.
3. Exception path still releases.
4. Two real processes serialize the same lock file.
5. Business modules use only the shared adapter and contain no direct `fcntl`/`msvcrt` imports.

Initial result:

```text
5 failed
```

Expected causes:

- `app.platform_lock` did not exist.
- Child processes could not import it.
- Business modules still contained their private implementations.

## GREEN implementation

Created `app/platform_lock.py` with:

- `exclusive_file_lock(path)` context manager.
- Normalized per-path `threading.RLock` for same-process thread serialization.
- Lazy `fcntl` import on POSIX.
- Lazy `msvcrt` import on Windows.
- Binary `a+b` lock file handle.
- Windows one-byte seed and flush/fsync before locking.
- One-byte Windows lock/unlock from offset zero.
- POSIX exclusive flock/unlock.
- Guaranteed unlock through `finally`.
- Handle closure through the file context manager.
- Optional deterministic branch-injection arguments used only by tests.

Modified:

- `app/strategy_pool.py`
- `app/financial/sector_external_update.py`

Neither business module now imports `fcntl` or `msvcrt` directly.

GREEN result:

```text
5 passed
```

The real-process test starts two independent Python processes. The first writes `first-start`, holds the lock for 0.6 seconds, then writes `first-end`; the second waits for the acquisition marker and writes `second` under the same lock. Verified order:

```text
first-start
first-end
second
```

## Related regression

Related files:

- `tests/test_financial_sector_external_update.py`
- `tests/test_strategy_pool.py`
- `tests/test_strategy_pool_handler.py`
- `tests/test_strategy_pool_page.py`

Initial result in the compatibility worktree:

```text
55 passed, 1 failed
```

The failure was not caused by locking. It exposed an omitted Phase 12 consumer: `app/stock_filter.py` still derived `FINAL` from the Git worktree instead of `DERIVED_FINAL_DIR`. The original project passed the same test, while the compatibility branch failed it in isolation.

Work stopped and the user explicitly authorized the minimal prerequisite repair.

Authorized repair:

```text
ROOT = PROJECT_ROOT
FINAL = DERIVED_FINAL_DIR
```

No filter algorithm or data was changed. The failing test then passed in isolation.

The path-wiring whitelist was expanded from 18 to 19 files and now asserts the stock-filter constants against central configuration.

Final separated regression:

```text
Path contract: 9 passed
Lock + financial-sector + strategy-pool: 61 passed
```

One existing anyio/pytest deprecation warning remains.

## Scope and safety

- No production update/build command ran.
- The old project was used only for one read-only control test and as a read-only data root.
- No production data or Tongdaxin data was modified.
- No full test suite was claimed; Phase 20 remains responsible for it.
- The compatibility branch was not committed or pushed.
