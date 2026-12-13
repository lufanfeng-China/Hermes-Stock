import unittest
from contextlib import ExitStack
import io
import json
import sys
from types import SimpleNamespace
from unittest import mock


class DataUpdateSequenceRegistryTests(unittest.TestCase):
    def test_every_registered_task_belongs_to_exactly_one_of_three_sequences(self) -> None:
        from app.pipeline.commands import DATA_UPDATE_SEQUENCES, data_update_task_specs

        self.assertEqual(
            ["independent", "financial_sector", "dependent"],
            [row["id"] for row in DATA_UPDATE_SEQUENCES],
        )
        specs = data_update_task_specs()
        task_ids = [task["id"] for sequence in DATA_UPDATE_SEQUENCES for task in specs[sequence["id"]]]

        expected = 25 if sys.platform == "win32" else 26
        self.assertEqual(expected, len(task_ids))
        self.assertEqual(expected, len(set(task_ids)))

    def test_sequence_members_match_the_approved_partition(self) -> None:
        from app.pipeline.commands import data_update_task_specs

        specs = data_update_task_specs()
        expected = [
            "rebuild_macd_signals",
            "build_concept_temperature",
            "build_industry_temperature",
        ]
        if sys.platform != "win32":
            expected.append("build_wyckoff_snapshot")
        self.assertEqual(expected, [task["id"] for task in specs["independent"]])
        self.assertEqual(
            ["update_financial_sector_external", "build_financial_sector_health_snapshot"],
            [task["id"] for task in specs["financial_sector"]],
        )
        self.assertEqual(20, len(specs["dependent"]))

    def test_dependent_sequence_declares_hard_dependencies(self) -> None:
        from app.pipeline.commands import data_update_task_spec_map

        specs = data_update_task_spec_map()
        self.assertEqual(["sync_tdx_qfq_exports"], specs["build_stock_filter_qfq_daily"]["depends_on"])
        self.assertEqual(["build_swing_snapshot"], specs["build_swing_state_runs"]["depends_on"])
        self.assertEqual(
            ["build_good_stock_financial_snapshot", "build_industry_relative_valuation_snapshot", "build_stock_filter_market_snapshot"],
            specs["build_good_stock_undervaluation_current"]["depends_on"],
        )
        self.assertEqual(
            ["build_stock_filter_qfq_daily", "refresh_rps_daily", "update_financial_ts"],
            specs["build_stock_filter_turnover_percentile_snapshot"]["depends_on"],
        )

    def test_commands_can_be_selected_by_sequence_without_duplicates(self) -> None:
        from app.pipeline.commands import _data_update_commands_for_sequence

        sequences = {
            sequence_id: [task_id for task_id, _ in _data_update_commands_for_sequence(sequence_id, None)]
            for sequence_id in ("independent", "financial_sector", "dependent")
        }
        independent_count = 3 if sys.platform == "win32" else 4
        total_count = 25 if sys.platform == "win32" else 26
        self.assertEqual(independent_count, len(sequences["independent"]))
        self.assertEqual(2, len(sequences["financial_sector"]))
        self.assertEqual(20, len(sequences["dependent"]))
        self.assertEqual(total_count, len(set().union(*map(set, sequences.values()))))
    def test_start_sequence_records_sequence_identity_and_uses_one_global_lock(self) -> None:
        from app.pipeline import runner

        with (
            mock.patch.object(runner.threading, "Thread") as thread,
            mock.patch.object(runner, "_data_update_job_snapshot", return_value={"status": "running"}),
        ):
            try:
                payload = runner.start_data_update_sequence("dependent")
            finally:
                if runner.DATA_UPDATE_LOCK.locked():
                    runner.DATA_UPDATE_LOCK.release()

        self.assertTrue(payload["ok"])
        kwargs = thread.call_args.kwargs["kwargs"]
        self.assertEqual("dependent", kwargs["sequence_id"])
        self.assertEqual("sequence", runner.DATA_UPDATE_JOB_STATE["mode"])
        self.assertEqual("dependent", runner.DATA_UPDATE_JOB_STATE["sequence_id"])

    def test_data_update_plan_returns_three_sequence_sections(self) -> None:
        from app import handler as app_handler

        request = mock.Mock()
        with mock.patch.object(app_handler, "_data_update_job_snapshot", return_value={"task_states": {}, "sequence_states": {}}):
            app_handler.StockDashboardHandler.handle_data_update_plan(request)
        _, payload = request.respond_json.call_args.args

        self.assertEqual(
            ["independent", "financial_sector", "dependent"],
            [sequence["id"] for sequence in payload["sequences"]],
        )
        independent_count = 3 if sys.platform == "win32" else 4
        self.assertEqual([independent_count, 2, 20], [len(sequence["tasks"]) for sequence in payload["sequences"]])

    def test_sequence_api_starts_only_requested_sequence(self) -> None:
        from app import handler as app_handler

        body = json.dumps({"sequence_id": "independent"}).encode()
        request = mock.Mock()
        request.headers = {
            "Origin": "http://127.0.0.1:8765",
            "Content-Length": str(len(body)),
        }
        request.rfile = io.BytesIO(body)
        with (
            mock.patch.object(app_handler, "_is_allowed_local_origin", return_value=True),
            mock.patch.object(app_handler, "start_data_update_sequence", return_value={
                "ok": True, "started": True, "data_update_job": {"sequence_id": "independent"},
            }) as start,
        ):
            app_handler.StockDashboardHandler.handle_data_update_sequence(request)

        start.assert_called_once_with("independent")
        status, payload = request.respond_json.call_args.args
        self.assertEqual(app_handler.HTTPStatus.OK, status)
        self.assertTrue(payload["started"])

    def test_handler_registers_sequence_post_route(self) -> None:
        from pathlib import Path
        from app import handler as app_handler

        source = Path(app_handler.__file__).read_text(encoding="utf-8")
        self.assertIn('parsed.path == "/api/data-update-sequence"', source)

    def test_page_renders_three_sequence_sections_and_sequence_buttons(self) -> None:
        from pathlib import Path

        page = (Path(__file__).parents[1] / "web/data-update.html").read_text(encoding="utf-8")
        self.assertIn('id="sequence-list"', page)
        self.assertIn("data.sequences", page)
        self.assertIn("data-sequence-id", page)
        self.assertIn("/api/data-update-sequence", page)
        self.assertIn("skipped_dependency", page)
        self.assertIn("因前置任务失败跳过", page)


class DataUpdateSequenceRunnerTests(unittest.TestCase):
    def _patch_caches(self, runner):
        return (
            mock.patch.object(runner, "clear_runtime_data_caches"),
            mock.patch.object(runner._load_rps_history_dataset, "cache_clear"),
            mock.patch.object(runner._load_rps_trading_days, "cache_clear"),
            mock.patch.object(runner._load_stock_rps_history_dataset, "cache_clear"),
            mock.patch.object(runner, "record_success_duration"),
        )

    def test_independent_sequence_continues_after_a_failure(self) -> None:
        from app.pipeline import runner

        calls = []

        def run_command(step_name, _command, progress_callback=None):
            calls.append(step_name)
            return SimpleNamespace(
                returncode=1 if step_name == "rebuild_macd_signals" else 0,
                stdout="",
                stderr="macd failed" if step_name == "rebuild_macd_signals" else "",
            )

        patches = self._patch_caches(runner)
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(runner, "_latest_trading_day_for_refresh", return_value=None))
            stack.enter_context(mock.patch.object(runner, "_data_update_commands_for_sequence", return_value=[
                ("rebuild_macd_signals", ["macd"]),
                ("build_concept_temperature", ["concept"]),
            ]))
            stack.enter_context(mock.patch.object(runner, "_run_data_update_command", side_effect=run_command))
            for item in patches:
                stack.enter_context(item)
            result = runner.run_data_update_sequence("independent")

        self.assertEqual(["rebuild_macd_signals", "build_concept_temperature"], calls)
        self.assertFalse(result["steps"][0]["ok"])
        self.assertTrue(result["steps"][1]["ok"])
        self.assertEqual("partial_failed", result["status"])

    def test_dependent_sequence_skips_only_failed_descendants(self) -> None:
        from app.pipeline import runner

        calls = []

        def run_command(step_name, _command, progress_callback=None):
            calls.append(step_name)
            return SimpleNamespace(
                returncode=1 if step_name == "sync_tdx_qfq_exports" else 0,
                stdout="",
                stderr="qfq sync failed" if step_name == "sync_tdx_qfq_exports" else "",
            )

        patches = self._patch_caches(runner)
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(runner, "_latest_trading_day_for_refresh", return_value=None))
            stack.enter_context(mock.patch.object(runner, "_data_update_commands_for_sequence", return_value=[
                ("sync_tdx_qfq_exports", ["sync"]),
                ("refresh_industry_membership", ["industry"]),
                ("build_stock_filter_qfq_daily", ["qfq"]),
                ("update_financial_ts", ["financial"]),
            ]))
            stack.enter_context(mock.patch.object(runner, "_run_data_update_command", side_effect=run_command))
            for item in patches:
                stack.enter_context(item)
            result = runner.run_data_update_sequence("dependent")

        self.assertEqual(["sync_tdx_qfq_exports", "refresh_industry_membership", "update_financial_ts"], calls)
        skipped = next(step for step in result["steps"] if step["name"] == "build_stock_filter_qfq_daily")
        self.assertTrue(skipped["skipped"])
        self.assertEqual("skipped_dependency", skipped["status"])
        self.assertEqual(["sync_tdx_qfq_exports"], skipped["blocked_by"])
        self.assertEqual("partial_failed", result["status"])

    def test_financial_sector_process_failure_skips_health_snapshot(self) -> None:
        from app.pipeline import runner

        calls = []

        def run_command(step_name, _command, progress_callback=None):
            calls.append(step_name)
            return SimpleNamespace(returncode=1, stdout="", stderr="external process failed")

        patches = self._patch_caches(runner)
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(runner, "_latest_trading_day_for_refresh", return_value=None))
            stack.enter_context(mock.patch.object(runner, "_data_update_commands_for_sequence", return_value=[
                ("update_financial_sector_external", ["external"]),
                ("build_financial_sector_health_snapshot", ["health"]),
            ]))
            stack.enter_context(mock.patch.object(runner, "_run_data_update_command", side_effect=run_command))
            for item in patches:
                stack.enter_context(item)
            result = runner.run_data_update_sequence("financial_sector")

        self.assertEqual(["update_financial_sector_external"], calls)
        self.assertEqual("skipped_dependency", result["steps"][1]["status"])


if __name__ == "__main__":
    unittest.main()
