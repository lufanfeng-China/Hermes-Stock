# Step 17 — Atomic Regular-File latest.parquet Publication

Scope: replace the financial time-series warehouse's `latest.parquet` symlink publication with a cross-platform regular-file atomic publication. No production warehouse rebuild was run.

## Initial risks

`scripts/financial_ts_builder.py` previously:

1. Deleted the existing `latest.parquet` before publishing a replacement.
2. Created a relative symbolic link to the selected quarter file.
3. Required symlink permission/behavior that is not reliable on native Windows or OneDrive.
4. Left an availability gap between unlink and symlink creation.
5. Deleted `latest.parquet` at the beginning of `--force`, so a later build/publication failure could not preserve the prior trusted latest file.
6. Created the configured output directory at module import time, which made isolated testing and inspection cause filesystem side effects.

## TDD RED

Created `tests/test_financial_ts_latest_publication.py` using a synthetic `app.config` whose paths all point under pytest temporary directories.

The first RED invocation exposed a test-harness issue: dynamically importing pandas repeatedly in one process caused NumPy's extension module to reject repeated loading. The fixture was corrected to load the builder once per test module. No production implementation was changed before rerunning RED.

Clean RED result:

```text
5 failed
```

Tests cover:

- Regular-file publication with source-identical bytes.
- Same-directory random temporary file.
- File flush/fsync and `os.replace` use.
- Copy failure preserving the previous latest file.
- Replace failure preserving the previous latest file.
- Temporary-file cleanup on both failure paths.
- Safe repeated publication of the same quarter.
- `--force` retaining the prior latest file until replacement.
- Removal of `.symlink_to(...)` publication.

## GREEN implementation

Added:

```python
publish_latest_parquet(source, latest=None)
```

Publication sequence:

1. Ensure the destination directory exists.
2. Create a random temporary file in that same directory with `tempfile.mkstemp`.
3. Copy source bytes into the temporary file.
4. Flush the Python stream.
5. `fsync` the temporary file.
6. Atomically publish with `os.replace`.
7. On POSIX, best-effort `fsync` the parent directory after replacement.
8. In all paths, close the descriptor and remove any remaining temporary file.

Because the temporary file and destination are in the same directory, the replace does not cross filesystems.

If copying, fsync, or replacement fails before `os.replace` succeeds, the previous `latest.parquet` remains untouched.

`--force` now skips deletion of `latest.parquet`; quarter files may be rebuilt, but the old latest remains available until a new regular file is successfully published.

The module-level output-directory creation was removed. Writer functions and `main()` create their required directories only when invoked.

## Verification

Focused publication suite:

```text
5 passed
```

Financial package refresh, revision handling, warehouse reports, path wiring, and data-update registration:

```text
36 passed, 1 existing anyio/pytest deprecation warning
```

Static/runtime checks:

- `git diff --check`: passed.
- Python compile checks: passed.
- Application modules discovered/imported: 107/107.
- Original project worktree: clean.
- Compatibility worktree `data/`: absent.
- No `.symlink_to(...)` call remains in the builder.

## Authorized compatibility repair

The combined regression exposed an unrelated Phase 14 omission: `app.pipeline.runner` no longer re-exported `TONGDAXIN_PYTHON`, although the path-wiring contract requires it. After explicit user authorization, the import was restored:

```python
from app.config import PROJECT_ROOT, TONGDAXIN_PYTHON
```

This is a compatibility export only and does not alter runner execution behavior. The previously failing path-contract test then passed, followed by the complete 36-test related suite.

## Scope preserved

Unchanged:

- Quarter selection ordering.
- Financial report parsing and schemas.
- Revision/full-period refresh behavior.
- Meta content and update rules.
- Production financial warehouse contents.
- Dependency manifests (Phase 18).
- Full suite (Phase 20).

No real financial build, data update, service restart, commit, or push was performed.
