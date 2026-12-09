from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest


class FakeFcntl:
    LOCK_EX = 11
    LOCK_UN = 12

    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def flock(self, fileno: int, operation: int) -> None:
        self.calls.append((fileno, operation))


class FakeMsvcrt:
    LK_LOCK = 21
    LK_UNLCK = 22

    def __init__(self) -> None:
        self.calls: list[tuple[int, int, int]] = []

    def locking(self, fileno: int, operation: int, size: int) -> None:
        self.calls.append((fileno, operation, size))


def test_posix_branch_acquires_and_releases_flock(tmp_path: Path) -> None:
    from app.platform_lock import exclusive_file_lock

    fake = FakeFcntl()
    lock_path = tmp_path / "state.lock"
    with exclusive_file_lock(lock_path, os_name="posix", fcntl_module=fake):
        assert lock_path.exists()

    assert [operation for _, operation in fake.calls] == [fake.LOCK_EX, fake.LOCK_UN]


def test_windows_branch_seeds_one_byte_and_unlocks(tmp_path: Path) -> None:
    from app.platform_lock import exclusive_file_lock

    fake = FakeMsvcrt()
    lock_path = tmp_path / "state.lock"
    with exclusive_file_lock(lock_path, os_name="nt", msvcrt_module=fake):
        assert lock_path.read_bytes() == b"\0"

    assert [(operation, size) for _, operation, size in fake.calls] == [
        (fake.LK_LOCK, 1),
        (fake.LK_UNLCK, 1),
    ]


def test_exception_inside_context_still_unlocks(tmp_path: Path) -> None:
    from app.platform_lock import exclusive_file_lock

    fake = FakeMsvcrt()
    with pytest.raises(RuntimeError, match="boom"):
        with exclusive_file_lock(
            tmp_path / "state.lock", os_name="nt", msvcrt_module=fake
        ):
            raise RuntimeError("boom")

    assert [operation for _, operation, _ in fake.calls] == [
        fake.LK_LOCK,
        fake.LK_UNLCK,
    ]


def test_two_real_processes_serialize_the_same_lock(tmp_path: Path) -> None:
    lock_path = tmp_path / "shared.lock"
    output_path = tmp_path / "events.txt"
    ready_path = tmp_path / "ready"
    project_root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(project_root), env.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)

    first_code = textwrap.dedent(
        """
        import sys, time
        from pathlib import Path
        from app.platform_lock import exclusive_file_lock
        lock_path, output_path, ready_path = map(Path, sys.argv[1:4])
        with exclusive_file_lock(lock_path):
            with output_path.open('a', encoding='utf-8') as handle:
                handle.write('first-start\\n')
            ready_path.write_text('ready', encoding='utf-8')
            time.sleep(0.6)
            with output_path.open('a', encoding='utf-8') as handle:
                handle.write('first-end\\n')
        """
    )
    second_code = textwrap.dedent(
        """
        import sys, time
        from pathlib import Path
        from app.platform_lock import exclusive_file_lock
        lock_path, output_path, ready_path = map(Path, sys.argv[1:4])
        deadline = time.monotonic() + 5
        while not ready_path.exists():
            if time.monotonic() >= deadline:
                raise TimeoutError('first process never acquired the lock')
            time.sleep(0.01)
        with exclusive_file_lock(lock_path):
            with output_path.open('a', encoding='utf-8') as handle:
                handle.write('second\\n')
        """
    )
    arguments = [str(lock_path), str(output_path), str(ready_path)]
    first = subprocess.Popen(
        [sys.executable, "-c", first_code, *arguments],
        cwd=project_root,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    second = subprocess.Popen(
        [sys.executable, "-c", second_code, *arguments],
        cwd=project_root,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    first_stdout, first_stderr = first.communicate(timeout=10)
    second_stdout, second_stderr = second.communicate(timeout=10)

    assert (first.returncode, first_stdout, first_stderr) == (0, "", "")
    assert (second.returncode, second_stdout, second_stderr) == (0, "", "")
    assert output_path.read_text(encoding="utf-8").splitlines() == [
        "first-start",
        "first-end",
        "second",
    ]


def test_business_modules_use_shared_adapter_without_platform_imports() -> None:
    root = Path(__file__).resolve().parents[1]
    strategy_source = (root / "app/strategy_pool.py").read_text(encoding="utf-8")
    sector_source = (
        root / "app/financial/sector_external_update.py"
    ).read_text(encoding="utf-8")

    assert "exclusive_file_lock" in strategy_source
    assert "exclusive_file_lock" in sector_source
    assert "import fcntl" not in strategy_source
    assert "import msvcrt" not in strategy_source
    assert "import fcntl" not in sector_source
    assert "import msvcrt" not in sector_source
