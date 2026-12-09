from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest


def _script(tmp_path: Path, name: str, source: str) -> Path:
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    return path


def test_large_stdout_and_stderr_are_drained_without_deadlock(tmp_path: Path) -> None:
    from app.platform_process import run_process

    script = _script(
        tmp_path,
        "flood.py",
        """import os\nfor i in range(2500):\n os.write(1, f'out-{i:04d}-' .encode() + b'x' * 80 + b'\\n')\n os.write(2, f'err-{i:04d}-' .encode() + b'y' * 80 + b'\\n')\n""",
    )
    result = run_process([sys.executable, str(script)], cwd=tmp_path, timeout=10)

    assert result.returncode == 0
    assert result.stdout.count("out-") == 2500
    assert result.stderr.count("err-") == 2500


def test_silent_timeout_kills_waits_and_preserves_text_output(tmp_path: Path) -> None:
    from app.platform_process import run_process

    pid_path = tmp_path / "pid.txt"
    script = _script(
        tmp_path,
        "hang.py",
        """import os, pathlib, sys, time\npathlib.Path(sys.argv[1]).write_text(str(os.getpid()), encoding='utf-8')\nprint('启动', flush=True)\ntime.sleep(60)\n""",
    )
    started = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired) as error:
        run_process(
            [sys.executable, str(script), str(pid_path)],
            cwd=tmp_path,
            timeout=0.25,
        )
    elapsed = time.monotonic() - started

    assert elapsed < 3
    assert error.value.output == "启动\n"
    assert isinstance(error.value.output, str)
    assert isinstance(error.value.stderr, str)
    pid = int(pid_path.read_text(encoding="utf-8"))
    if os.name == "posix":
        with pytest.raises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)


def test_utf8_nonzero_exit_and_stdout_progress_callback(tmp_path: Path) -> None:
    from app.platform_process import run_process

    script = _script(
        tmp_path,
        "utf8_failure.py",
        """import sys\nprint('阶段一', flush=True)\nprint('阶段二', flush=True)\nprint('错误：数据缺失', file=sys.stderr, flush=True)\nraise SystemExit(7)\n""",
    )
    observed: list[str] = []
    result = run_process(
        [sys.executable, str(script)],
        cwd=tmp_path,
        timeout=5,
        stdout_callback=observed.append,
    )

    assert result.returncode == 7
    assert result.stdout == "阶段一\n阶段二\n"
    assert result.stderr == "错误：数据缺失\n"
    assert observed == ["阶段一", "阶段二"]


def test_pipe_handles_are_closed_after_completion(tmp_path: Path, monkeypatch) -> None:
    import app.platform_process as platform_process

    script = _script(tmp_path, "quiet.py", "print('ok')\n")
    real_popen = subprocess.Popen
    captured: dict[str, subprocess.Popen] = {}

    def capture(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        captured["process"] = process
        return process

    monkeypatch.setattr(platform_process.subprocess, "Popen", capture)
    result = platform_process.run_process(
        [sys.executable, str(script)], cwd=tmp_path, timeout=5
    )

    process = captured["process"]
    assert result.stdout == "ok\n"
    assert process.poll() == 0
    assert process.stdout is not None and process.stdout.closed
    assert process.stderr is not None and process.stderr.closed


def test_pipeline_runner_delegates_timeout_and_progress(tmp_path: Path) -> None:
    from app.pipeline import runner

    observed: list[tuple[str, str]] = []
    completed = subprocess.CompletedProcess(["mock"], 0, "line\n", "warning\n")
    with (
        mock.patch.object(runner, "_task_timeout", return_value=321),
        mock.patch.object(runner, "run_process", return_value=completed) as delegated,
    ):
        result = runner._run_data_update_command(
            "sample", ["mock"], progress_callback=lambda step, line: observed.append((step, line))
        )

    assert result is completed
    callback = delegated.call_args.kwargs["stdout_callback"]
    callback("progress")
    assert observed == [("sample", "progress")]
    assert delegated.call_args.kwargs["timeout"] == 321
    assert delegated.call_args.kwargs["cwd"] == runner.PROJECT_ROOT


def test_minute_probe_uses_shared_runner_and_keeps_contract() -> None:
    from app.pipeline import commands

    commands._latest_minute_trading_day.cache_clear()
    completed = subprocess.CompletedProcess(["mock"], 0, "2026-12-09\n", "")
    try:
        with mock.patch.object(commands, "run_process", return_value=completed) as delegated:
            assert commands._latest_minute_trading_day() == "2026-12-09"
        assert delegated.call_args.kwargs["timeout"] == 60
        assert delegated.call_args.kwargs["cwd"] == commands.PROJECT_ROOT
    finally:
        commands._latest_minute_trading_day.cache_clear()
