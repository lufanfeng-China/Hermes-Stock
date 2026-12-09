"""窗口并发的内存闸门 + runner 并行时的并发上限。"""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.pipeline import runner

ROOT = Path(__file__).resolve().parents[1]


def _builder():
    spec = importlib.util.spec_from_file_location(
        "build_concept_temperature", ROOT / "scripts" / "build_concept_temperature.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_jobs_follow_available_memory_not_just_cpu_count():
    builder = _builder()
    with patch.object(builder, "_available_memory_mb", return_value=6000):
        assert builder.default_jobs(5, frames_mb=600) >= 2
    with patch.object(builder, "_available_memory_mb", return_value=2200):
        assert builder.default_jobs(5, frames_mb=900) == 1      # 放不下两个 1.15GB 的子进程
    with patch.object(builder, "_available_memory_mb", return_value=None):
        assert builder.default_jobs(5, frames_mb=100) == 1      # 读不到内存就串行


def test_jobs_never_exceed_cpu_or_window_caps():
    builder = _builder()
    with patch.object(builder, "_available_memory_mb", return_value=64_000):
        assert builder.default_jobs(5, frames_mb=100) <= 5
        assert builder.default_jobs(2, frames_mb=100) == 2


def test_windows_resolves_auto_and_explicit_parallel_jobs_to_one():
    builder = _builder()

    auto_jobs, auto_notice = builder.resolve_jobs(0, 5, frames_mb=600, platform_name="nt")
    explicit_jobs, explicit_notice = builder.resolve_jobs(4, 5, frames_mb=600, platform_name="nt")

    assert auto_jobs == 1
    assert explicit_jobs == 1
    assert "Windows" in auto_notice
    assert "Windows" in explicit_notice
    assert "jobs=4" in explicit_notice


def test_windows_build_path_never_requests_fork_and_announces_clamp(capsys):
    builder = _builder()

    def fake_payload(window, *args, **kwargs):
        return {"window": window}

    with patch.object(builder, "_window_payload", side_effect=fake_payload), \
         patch.object(builder.multiprocessing, "get_context", side_effect=AssertionError("fork must not be requested")):
        built = builder.build_windows(
            (3, 5), [], {}, None, 3, jobs=4, platform_name="nt"
        )

    assert sorted(built) == ["3", "5"]
    output = capsys.readouterr().out
    assert "Windows" in output
    assert "jobs=4" in output
    assert "jobs=1" in output


def test_posix_job_resolution_preserves_explicit_and_memory_based_parallelism():
    builder = _builder()

    explicit, explicit_notice = builder.resolve_jobs(3, 5, frames_mb=600, platform_name="posix")
    with patch.object(builder, "_available_memory_mb", return_value=64_000):
        automatic, automatic_notice = builder.resolve_jobs(0, 2, frames_mb=100, platform_name="posix")

    assert explicit == 3
    assert automatic == 2
    assert explicit_notice is None
    assert automatic_notice is None


def test_two_parallel_temperature_builds_are_limited_to_two_window_processes():
    unit = [("build_concept_temperature", ["python", "build_concept_temperature.py"]),
            ("build_industry_temperature", ["python", "build_concept_temperature.py", "--scope", "industry"])]
    captured = []

    def _fake(step_name, command, progress_callback=None):
        captured.append((step_name, command))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    with patch.object(runner, "_run_data_update_command", side_effect=_fake):
        runner._run_parallel_unit(unit)

    for step_name, command in captured:
        assert step_name in runner.TEMPERATURE_TASKS
        assert command[-2:] == ["--jobs", str(runner.TEMPERATURE_JOBS_WHEN_PARALLEL)]


def test_commands_that_already_carry_jobs_are_not_double_flagged():
    unit = [("build_concept_temperature", ["python", "x.py", "--jobs", "3"])]
    seen = []

    def _fake(step_name, command, progress_callback=None):
        seen.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    with patch.object(runner, "_run_data_update_command", side_effect=_fake):
        runner._run_parallel_unit(unit)
    assert seen[0].count("--jobs") == 1


def test_non_temperature_tasks_are_untouched():
    unit = [("refresh_rps_daily", ["python", "refresh.py"])]
    seen = []

    def _fake(step_name, command, progress_callback=None):
        seen.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    with patch.object(runner, "_run_data_update_command", side_effect=_fake):
        runner._run_parallel_unit(unit)
    assert seen[0] == ["python", "refresh.py"]
