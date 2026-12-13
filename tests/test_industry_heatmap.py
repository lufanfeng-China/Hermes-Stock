import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd


class IndustryHeatmapTests(unittest.TestCase):
    def test_load_industry_rows_reloads_replaced_dataset(self) -> None:
        from app.industry.heatmap import load_industry_rows

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "industry.json"
            path.write_text(json.dumps([{"symbol": "600000", "industry_level_2_name": "旧行业"}]), encoding="utf-8")
            first = load_industry_rows(path)
            path.write_text(json.dumps([{"symbol": "600000", "industry_level_2_name": "新行业"}]), encoding="utf-8")
            second = load_industry_rows(path)

        self.assertEqual("旧行业", first[0]["industry_level_2_name"])
        self.assertEqual("新行业", second[0]["industry_level_2_name"])

    def test_load_latest_rps20_reads_only_latest_trading_day(self) -> None:
        from app.industry.heatmap import load_latest_rps20

        frame = pd.DataFrame([
            {"trading_day": "2026-01-02", "symbol": "600000", "rps_20": 80.0},
            {"trading_day": "2026-01-05", "symbol": "600000", "rps_20": 90.0},
            {"trading_day": "2026-01-05", "symbol": "000001", "rps_20": 70.0},
            {"trading_day": "2026-01-05", "symbol": "000002", "rps_20": float("inf")},
        ])
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "rps.parquet"
            frame.to_parquet(path, index=False)
            latest = load_latest_rps20(path)

        self.assertEqual({"600000": 90.0, "000001": 70.0}, latest)

    def test_build_qfq_heatmap_rows_keeps_actual_prior_bar_across_long_suspension(self) -> None:
        from app.industry.heatmap import build_qfq_heatmap_rows

        rows = pd.DataFrame(
            [
                {"date": "2024-12-30", "market": "sh", "symbol": "600000", "close": 10.0, "volume": 100.0},
                {"date": "2026-01-02", "market": "sh", "symbol": "600000", "close": 11.0, "volume": 110.0},
                {"date": "2026-01-05", "market": "sh", "symbol": "600000", "close": 12.1, "volume": 120.0},
            ]
        )
        rows["date"] = pd.to_datetime(rows["date"])
        industry_rows = [
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sh", "symbol": "600000"},
        ]
        selected = [{"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "member_count": 1}]

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "qfq.parquet"
            rows.to_parquet(path, index=False)
            trading_days, heatmap_rows = build_qfq_heatmap_rows(selected, industry_rows, path)

        self.assertEqual(["2026-01-02", "2026-01-05"], trading_days)
        self.assertEqual([10.0, 10.0], [cell["pct_change"] for cell in heatmap_rows[0]["cells"]])
        self.assertEqual([110.0, 120.0], [cell["daily_volume"] for cell in heatmap_rows[0]["cells"]])

    def test_load_qfq_heatmap_inputs_uses_prior_bar_for_current_year_returns(self) -> None:
        from app.industry.heatmap import load_qfq_heatmap_inputs

        rows = pd.DataFrame(
            [
                {"date": "2025-12-31", "market": "sh", "symbol": "600000", "close": 10.0, "volume": 100.0},
                {"date": "2026-01-02", "market": "sh", "symbol": "600000", "close": 11.0, "volume": 110.0},
                {"date": "2026-01-05", "market": "sh", "symbol": "600000", "close": 12.1, "volume": 120.0},
                {"date": "2025-12-31", "market": "sz", "symbol": "000001", "close": 20.0, "volume": 200.0},
                {"date": "2026-01-02", "market": "sz", "symbol": "000001", "close": 19.0, "volume": 210.0},
                {"date": "2026-01-05", "market": "sz", "symbol": "000001", "close": 19.95, "volume": 220.0},
            ]
        )
        rows["date"] = pd.to_datetime(rows["date"])

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "qfq.parquet"
            rows.to_parquet(path, index=False)
            trading_days, stock_returns, stock_volumes = load_qfq_heatmap_inputs(path)

        self.assertEqual(["2026-01-02", "2026-01-05"], trading_days)
        self.assertAlmostEqual(10.0, stock_returns["sh:600000"]["2026-01-02"])
        self.assertAlmostEqual(10.0, stock_returns["sh:600000"]["2026-01-05"])
        self.assertAlmostEqual(-5.0, stock_returns["sz:000001"]["2026-01-02"])
        self.assertAlmostEqual(5.0, stock_returns["sz:000001"]["2026-01-05"])
        self.assertEqual(120.0, stock_volumes["sh:600000"]["2026-01-05"])

    def test_select_year_to_date_trading_days_filters_from_year_start_and_reverses_order(self) -> None:
        from app.industry.heatmap import select_year_to_date_trading_days

        trading_days = [
            "2025-12-31",
            "2026-01-02",
            "2026-02-05",
            "2026-04-24",
        ]

        selected = select_year_to_date_trading_days(trading_days, anchor_day="2026-04-24")

        self.assertEqual(["2026-04-24", "2026-02-05", "2026-01-02"], selected)

    def test_select_default_industries_prefers_largest_second_level_groups(self) -> None:
        from app.industry.heatmap import select_default_industries

        industry_rows = [
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sh", "symbol": "600000"},
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sh", "symbol": "600001"},
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sz", "symbol": "000001"},
            {"industry_level_2_code": "X2", "industry_level_2_name": "行业B", "market": "sh", "symbol": "600002"},
            {"industry_level_2_code": "X2", "industry_level_2_name": "行业B", "market": "sz", "symbol": "000002"},
            {"industry_level_2_code": "X3", "industry_level_2_name": "行业C", "market": "sz", "symbol": "000003"},
            {"industry_level_2_code": "X4", "industry_level_2_name": "行业D", "market": "sz", "symbol": "000004"},
            {"industry_level_2_code": "X5", "industry_level_2_name": "行业E", "market": "sz", "symbol": "000005"},
            {"industry_level_2_code": "X6", "industry_level_2_name": "行业F", "market": "sz", "symbol": "000006"},
        ]

        selected = select_default_industries(industry_rows, limit=5)

        self.assertEqual(
            ["X1", "X2", "X3", "X4", "X5"],
            [item["industry_level_2_code"] for item in selected],
        )
        self.assertEqual(3, selected[0]["member_count"])
        self.assertEqual(2, selected[1]["member_count"])

    def test_select_default_industries_returns_all_groups_when_limit_is_none(self) -> None:
        from app.industry.heatmap import select_default_industries

        industry_rows = [
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sh", "symbol": "600000"},
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sh", "symbol": "600001"},
            {"industry_level_2_code": "X2", "industry_level_2_name": "行业B", "market": "sz", "symbol": "000001"},
            {"industry_level_2_code": "X3", "industry_level_2_name": "行业C", "market": "sz", "symbol": "000002"},
        ]

        selected = select_default_industries(industry_rows, limit=None)

        self.assertEqual(["X1", "X2", "X3"], [item["industry_level_2_code"] for item in selected])

    def test_heatmap_cache_path_uses_all_for_unlimited_limit(self) -> None:
        from app.industry.heatmap import build_heatmap_cache_path

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = build_heatmap_cache_path(
                limit=None,
                lookback_sessions=40,
                cache_dir=Path(tmpdir),
                cache_day="2026-04-27",
                dataset_signature="sig123",
            )

        self.assertEqual("industry_heatmap_2026-04-27_limit-all_lookback-40_sig123.json", cache_path.name)

    def test_heatmap_dataset_signature_changes_when_qfq_dataset_changes(self) -> None:
        from app.industry.heatmap import _build_dataset_signature

        with tempfile.TemporaryDirectory() as tmpdir:
            industry_path = Path(tmpdir) / "industry.json"
            qfq_path = Path(tmpdir) / "qfq.parquet"
            rps_path = Path(tmpdir) / "rps.parquet"
            industry_path.write_text("industry", encoding="utf-8")
            qfq_path.write_text("qfq-v1", encoding="utf-8")
            rps_path.write_text("rps-v1", encoding="utf-8")
            before = _build_dataset_signature(industry_path, qfq_path, rps_path)
            qfq_path.write_text("qfq-version-2", encoding="utf-8")
            after = _build_dataset_signature(industry_path, qfq_path, rps_path)

        self.assertNotEqual(before, after)

    def test_heatmap_cache_round_trip_reads_written_payload(self) -> None:
        from app.industry.heatmap import load_cached_heatmap_payload, write_cached_heatmap_payload

        payload = {
            "ok": True,
            "selected_industries": [{"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "member_count": 2}],
            "trading_days": ["2026-04-27"],
            "rows": [],
            "meta": {"description": "cached"},
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = Path(tmpdir) / "heatmap.json"
            write_cached_heatmap_payload(cache_path, payload)
            loaded = load_cached_heatmap_payload(cache_path)

        self.assertEqual(payload, loaded)

    def test_display_cache_path_is_logical_when_data_dir_is_outside_project(self) -> None:
        from app.industry.heatmap import _display_cache_path

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir) / "isolated-data"
            cache_path = data_dir / "derived" / "cache" / "heatmap.json"

            displayed = _display_cache_path(cache_path, data_dir=data_dir)

        self.assertEqual("data/derived/cache/heatmap.json", displayed)

    def test_industry_heatmap_response_refresh_cache_bypasses_cached_payload(self) -> None:
        from app.industry import heatmap

        cached_payload = {
            "ok": True,
            "selected_industries": [{"industry_level_2_code": "OLD", "industry_level_2_name": "旧行业", "member_count": 1}],
            "trading_days": ["2026-04-24"],
            "rows": [],
            "meta": {"description": "cached"},
        }
        industry_rows = [
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sh", "symbol": "600000"},
        ]
        stock_returns = {"sh:600000": {"2026-04-24": 1.5}}
        stock_volumes = {"sh:600000": {"2026-04-24": 1000.0}}
        selected = [{"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "member_count": 1}]
        built_rows = heatmap.build_heatmap_rows(
            selected_industries=selected,
            industry_rows=industry_rows,
            stock_returns=stock_returns,
            stock_volumes=stock_volumes,
            trading_days=["2026-04-24"],
        )

        with (
            mock.patch.object(heatmap, "build_heatmap_cache_path", return_value=Path("/tmp/industry_heatmap_cache.json")),
            mock.patch.object(heatmap, "load_cached_heatmap_payload", return_value=cached_payload),
            mock.patch.object(heatmap, "load_industry_rows", return_value=industry_rows),
            mock.patch.object(heatmap, "_build_qfq_heatmap_rows_isolated", return_value=(selected, ["2026-04-24"], built_rows)) as load_qfq,
            mock.patch.object(heatmap, "build_qfq_heatmap_rows", side_effect=AssertionError("in-process build called")),
            mock.patch.object(heatmap, "load_qfq_heatmap_inputs", side_effect=AssertionError("expanded loader called")),
            mock.patch.object(heatmap, "_fetch_stock_returns", side_effect=AssertionError("mootdx returns called")),
            mock.patch.object(heatmap, "_fetch_stock_volumes", side_effect=AssertionError("mootdx volumes called")),
            mock.patch.object(heatmap, "load_latest_rps20", return_value={}),
            mock.patch.object(heatmap, "write_cached_heatmap_payload") as write_cache,
        ):
            payload = heatmap.industry_heatmap_response(limit=1, lookback_sessions=40, refresh_cache=True)

        self.assertEqual("行业A", payload["selected_industries"][0]["industry_level_2_name"])
        self.assertEqual("data/derived/datasets/final/dataset_stock_industry_current.json", payload["meta"]["source_dataset"])
        self.assertEqual("refresh_miss", payload["meta"]["cache"]["status"])
        self.assertEqual("precomputed_qfq_daily_parquet", payload["meta"]["source_data"])
        load_qfq.assert_called_once_with(1)
        write_cache.assert_called_once()

    def test_industry_heatmap_response_rechecks_disk_cache_on_every_request(self) -> None:
        from app.industry import heatmap

        industry_rows = [
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sh", "symbol": "600000"},
        ]
        first_returns = {"sh:600000": {"2026-04-24": 1.0}}
        second_returns = {"sh:600000": {"2026-04-24": 2.0}}
        volumes = {"sh:600000": {"2026-04-24": 1000.0}}
        selected = [{"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "member_count": 1}]
        first_rows = heatmap.build_heatmap_rows(
            selected_industries=selected,
            industry_rows=industry_rows,
            stock_returns=first_returns,
            stock_volumes=volumes,
            trading_days=["2026-04-24"],
        )
        second_rows = heatmap.build_heatmap_rows(
            selected_industries=selected,
            industry_rows=industry_rows,
            stock_returns=second_returns,
            stock_volumes=volumes,
            trading_days=["2026-04-24"],
        )

        with (
            mock.patch.object(heatmap, "build_heatmap_cache_path", return_value=Path("/tmp/heatmap.json")),
            mock.patch.object(heatmap, "load_cached_heatmap_payload", return_value=None),
            mock.patch.object(heatmap, "load_industry_rows", return_value=industry_rows),
            mock.patch.object(
                heatmap,
                "_build_qfq_heatmap_rows_isolated",
                side_effect=[
                    (selected, ["2026-04-24"], first_rows),
                    (selected, ["2026-04-24"], second_rows),
                ],
            ) as load_qfq,
            mock.patch.object(heatmap, "build_qfq_heatmap_rows", side_effect=AssertionError("in-process build called")),
            mock.patch.object(heatmap, "load_qfq_heatmap_inputs", side_effect=AssertionError("expanded loader called")),
            mock.patch.object(heatmap, "write_cached_heatmap_payload"),
            mock.patch.object(heatmap, "load_latest_rps20", return_value={}),
        ):
            first = heatmap.industry_heatmap_response(limit=1)
            second = heatmap.industry_heatmap_response(limit=1)

        self.assertEqual(1.0, first["rows"][0]["cells"][0]["pct_change"])
        self.assertEqual(2.0, second["rows"][0]["cells"][0]["pct_change"])
        self.assertEqual(2, load_qfq.call_count)

    def test_build_heatmap_rows_aggregates_equal_weight_daily_returns(self) -> None:
        from app.industry.heatmap import build_heatmap_rows

        selected_industries = [
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "member_count": 2},
            {"industry_level_2_code": "X2", "industry_level_2_name": "行业B", "member_count": 1},
        ]
        industry_rows = [
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sh", "symbol": "600000"},
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sz", "symbol": "000001"},
            {"industry_level_2_code": "X2", "industry_level_2_name": "行业B", "market": "sz", "symbol": "000002"},
        ]
        stock_returns = {
            "sh:600000": {"2026-03-03": 1.0, "2026-03-04": 3.0},
            "sz:000001": {"2026-03-03": 3.0, "2026-03-04": 5.0},
            "sz:000002": {"2026-03-03": -2.0, "2026-03-04": 0.0},
        }
        trading_days = ["2026-03-03", "2026-03-04"]

        rows = build_heatmap_rows(
            selected_industries=selected_industries,
            industry_rows=industry_rows,
            stock_returns=stock_returns,
            trading_days=trading_days,
        )

        self.assertEqual(2, len(rows))
        self.assertEqual("X1", rows[0]["industry_level_2_code"])
        self.assertEqual([2.0, 4.0], [cell["pct_change"] for cell in rows[0]["cells"]])
        self.assertEqual([2, 2], [cell["stock_count"] for cell in rows[0]["cells"]])
        self.assertEqual("X2", rows[1]["industry_level_2_code"])
        self.assertEqual([-2.0, 0.0], [cell["pct_change"] for cell in rows[1]["cells"]])

    def test_build_heatmap_rows_aggregates_daily_volume(self) -> None:
        from app.industry.heatmap import build_heatmap_rows

        selected_industries = [
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "member_count": 2},
        ]
        industry_rows = [
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sh", "symbol": "600000"},
            {"industry_level_2_code": "X1", "industry_level_2_name": "行业A", "market": "sz", "symbol": "000001"},
        ]
        stock_returns = {
            "sh:600000": {"2026-03-03": 1.0, "2026-03-04": 3.0},
            "sz:000001": {"2026-03-03": 3.0, "2026-03-04": 5.0},
        }
        stock_volumes = {
            "sh:600000": {"2026-03-03": 1000.0, "2026-03-04": 1200.0},
            "sz:000001": {"2026-03-03": 4000.0, "2026-03-04": 3500.0},
        }
        trading_days = ["2026-03-03", "2026-03-04"]

        rows = build_heatmap_rows(
            selected_industries=selected_industries,
            industry_rows=industry_rows,
            stock_returns=stock_returns,
            stock_volumes=stock_volumes,
            trading_days=trading_days,
        )

        self.assertEqual([5000.0, 4700.0], [cell["daily_volume"] for cell in rows[0]["cells"]])


if __name__ == "__main__":
    unittest.main()
