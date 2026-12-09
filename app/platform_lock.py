"""Cross-platform exclusive file locking with in-process serialization."""
from __future__ import annotations

import importlib
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


_THREAD_LOCKS: dict[str, threading.RLock] = {}
_THREAD_LOCKS_GUARD = threading.Lock()


def _thread_lock_for(path: Path) -> threading.RLock:
    key = os.path.normcase(str(path.resolve()))
    with _THREAD_LOCKS_GUARD:
        return _THREAD_LOCKS.setdefault(key, threading.RLock())


@contextmanager
def exclusive_file_lock(
    path: Path,
    *,
    os_name: str | None = None,
    fcntl_module: Any | None = None,
    msvcrt_module: Any | None = None,
) -> Iterator[None]:
    """Hold an exclusive lock for ``path`` across threads and processes.

    Platform modules are imported lazily so importing this module is safe on
    both Windows and POSIX. Optional module arguments exist for deterministic
    branch tests; production callers should provide only ``path``.
    """
    lock_path = Path(path)
    platform_name = os.name if os_name is None else os_name
    if platform_name not in {"nt", "posix"}:
        raise ValueError(f"unsupported os_name: {platform_name}")

    with _thread_lock_for(lock_path):
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a+b") as handle:
            if platform_name == "nt":
                module = msvcrt_module or importlib.import_module("msvcrt")
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"\0")
                    handle.flush()
                    os.fsync(handle.fileno())
                handle.seek(0)
                module.locking(handle.fileno(), module.LK_LOCK, 1)
                try:
                    yield
                finally:
                    handle.seek(0)
                    module.locking(handle.fileno(), module.LK_UNLCK, 1)
            else:
                module = fcntl_module or importlib.import_module("fcntl")
                module.flock(handle.fileno(), module.LOCK_EX)
                try:
                    yield
                finally:
                    module.flock(handle.fileno(), module.LOCK_UN)
