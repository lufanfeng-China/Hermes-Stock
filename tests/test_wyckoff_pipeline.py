"""Wyckoff stays available but is not a native-Windows daily task."""
from pathlib import Path
from unittest.mock import patch

from app.handler import DATA_UPDATE_TASK_PLAN
from app.pipeline import commands as pipeline_commands
from app.pipeline import runner as pipeline_runner
from app.pipeline.runner import _task_timeout


def test_native_windows_daily_pipeline_excludes_wyckoff_but_keeps_feature_files():
    with patch.object(pipeline_commands.sys, 'platform', 'win32'):
        full_ids = [name for name, _ in pipeline_commands._data_update_commands('2026-10-30')]
        retry_ids = [name for name, _ in pipeline_commands._data_update_commands('2026-10-30', retry_failed=True)]
        manual_ids = [
            name for name, _ in pipeline_commands._data_update_commands('2026-10-30', include_daily_disabled=True)
        ]
        specs = pipeline_commands.data_update_task_specs()

    assert 'build_wyckoff_snapshot' not in full_ids
    assert 'build_wyckoff_snapshot' not in retry_ids
    assert 'build_wyckoff_snapshot' in manual_ids
    assert all(task['id'] != 'build_wyckoff_snapshot' for tasks in specs.values() for task in tasks)
    assert (Path(__file__).parents[1] / 'scripts/build_wyckoff_snapshot.py').is_file()


def test_native_windows_manual_task_api_accepts_wyckoff():
    with (
        patch.object(pipeline_commands.sys, 'platform', 'win32'),
        patch.object(pipeline_runner, 'DATA_UPDATE_LOCK'),
        patch.object(pipeline_runner, '_update_data_update_job_state'),
        patch.object(pipeline_runner, '_data_update_job_snapshot', return_value={'status': 'running'}),
        patch.object(pipeline_runner.threading, 'Thread') as thread,
    ):
        result = pipeline_runner.start_data_update_task('build_wyckoff_snapshot')

    assert result['ok'] is True
    assert result['started'] is True
    thread.assert_called_once()


def test_non_windows_daily_pipeline_keeps_wyckoff_retryable_and_last():
    with patch.object(pipeline_commands.sys, 'platform', 'linux'):
        commands = pipeline_commands._data_update_commands(trading_day='2026-10-30')
        retry = pipeline_commands._data_update_commands(trading_day='2026-10-30', retry_failed=True)
    ids = [name for name, _ in commands]
    retry_ids = [name for name, _ in retry]
    assert ids[-1] == 'build_wyckoff_snapshot'
    assert 'build_wyckoff_snapshot' in retry_ids
    assert dict(commands)['build_wyckoff_snapshot'] == dict(retry)['build_wyckoff_snapshot']
    assert '--trading-day' not in dict(commands)['build_wyckoff_snapshot']


def test_wyckoff_plan_matches_commands_and_slow_builder_timeout():
    planned = [task['id'] for task in DATA_UPDATE_TASK_PLAN]
    commands = [name for name, _ in pipeline_commands._data_update_commands(trading_day='2026-10-30')]
    assert planned == commands
    assert _task_timeout('build_wyckoff_snapshot') >= 3600
