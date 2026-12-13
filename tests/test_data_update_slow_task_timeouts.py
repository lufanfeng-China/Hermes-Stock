"""数据更新：慢任务超时放宽 + 计划页与命令表严格同序。"""
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_long_builders_get_a_hour_and_everything_else_keeps_thirty_minutes():
    from app.pipeline.runner import DEFAULT_TASK_TIMEOUT, LONG_TASK_TIMEOUTS, _task_timeout

    assert DEFAULT_TASK_TIMEOUT == 1800
    # Windows 串行概念温度冷缓存实测超过一小时。
    assert _task_timeout("build_concept_temperature") == 7200
    assert _task_timeout("build_industry_temperature") == 3600
    assert _task_timeout("refresh_rps_daily") == 1800
    assert _task_timeout("build_stock_filter_fundamental_history") == 7200
    # Native Windows full rebuild exceeded the generic 30-minute limit during
    # migration acceptance, so the all-industry valuation builder needs the
    # same two-hour first-build allowance as other full-universe scanners.
    assert _task_timeout("build_industry_relative_valuation_snapshot") == 7200
    assert _task_timeout("build_good_stock_undervaluation_current") == 7200
    assert _task_timeout("build_stock_filter_turnover_percentile_snapshot") == 7200
    assert set(LONG_TASK_TIMEOUTS) == {"build_stock_filter_fundamental_history", "build_wyckoff_snapshot", "build_swing_snapshot", "build_swing_state_runs", "build_concept_temperature", "build_industry_temperature", "build_industry_relative_valuation_snapshot", "build_good_stock_undervaluation_current", "build_stock_filter_turnover_percentile_snapshot", "update_financial_sector_external"}


def test_runner_uses_the_per_task_timeout_for_shared_process_runner():
    runner_source = (ROOT / "app" / "pipeline" / "runner.py").read_text(encoding="utf-8")
    process_source = (ROOT / "app" / "platform_process.py").read_text(encoding="utf-8")

    assert "timeout = _task_timeout(step_name)" in runner_source
    assert "return run_process(" in runner_source
    assert "timeout=timeout," in runner_source
    assert "process.kill()" in process_source
    assert "process.wait()" in process_source
    assert "subprocess.Popen(" not in runner_source
    assert "timeout=1800," not in runner_source


def test_industry_temperature_is_registered_in_chain_and_retry_subset():
    from app.pipeline.commands import _data_update_commands

    chain = _data_update_commands(trading_day="2026-10-30")
    names = [name for name, _ in chain]
    assert "build_industry_temperature" in names
    # 两个温度任务相邻且都排在尾段；Windows 日更不再运行威科夫。
    assert names.index("build_industry_temperature") > names.index("build_concept_temperature")
    assert names[-1] == ("build_industry_temperature" if sys.platform == "win32" else "build_wyckoff_snapshot")

    command = dict(chain)["build_industry_temperature"]
    assert "--scope" in command and "industry" in command

    retry = [name for name, _ in _data_update_commands(trading_day=None, retry_failed=True)]
    assert "build_industry_temperature" in retry
    assert "build_swing_snapshot" in retry
    swing_command=dict(_data_update_commands(trading_day="2026-10-30"))["build_swing_snapshot"]
    assert '--trading-day' not in swing_command
    assert names.index('build_swing_snapshot') > names.index('sync_tdx_qfq_exports')


def test_swing_chain_and_retry_use_current_source_and_parent_dates():
    from app.pipeline.commands import _data_update_commands

    full = dict(_data_update_commands(trading_day='2026-11-10'))
    retry = dict(_data_update_commands(trading_day='2026-11-10', retry_failed=True))
    for task in ('build_swing_snapshot', 'build_swing_state_runs'):
        assert '--trading-day' not in full[task]
        assert full[task] == retry[task]



def test_plan_catalog_and_command_table_stay_identical():
    from app.pipeline.commands import _data_update_commands
    from app.handler import DATA_UPDATE_TASK_PLAN

    commands = [name for name, _ in _data_update_commands(trading_day="2026-10-30")]
    planned = [task["id"] for task in DATA_UPDATE_TASK_PLAN]
    assert planned == commands, "计划页与命令表的任务或顺序不一致"
    assert "build_market_relative_strength" in planned


def test_industry_membership_refresh_runs_before_every_industry_consumer():
    from app.pipeline.commands import _data_update_commands

    names = [name for name, _ in _data_update_commands(trading_day="2026-10-30")]
    assert "refresh_industry_membership" in names
    refresh = names.index("refresh_industry_membership")
    for consumer in ("build_stock_filter_qfq_daily", "build_industry_metric_snapshot",
                     "build_industry_relative_valuation_snapshot", "build_industry_temperature"):
        assert refresh < names.index(consumer), f"{consumer} 在行业刷新之前"


def test_industry_membership_refresh_receives_the_trading_day():
    from app.pipeline.commands import _data_update_commands

    command = dict(_data_update_commands(trading_day="2026-10-30"))["refresh_industry_membership"]
    assert command[1].endswith("parse_industry_dataset.py")
    assert command[-2:] == ["--trading-day", "2026-10-30"]
