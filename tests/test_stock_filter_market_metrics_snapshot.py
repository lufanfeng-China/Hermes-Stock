import unittest

import pandas as pd


class StockFilterMarketMetricsSnapshotTest(unittest.TestCase):
    def test_up_down_volume_ratio_20_uses_22_sessions_and_trims_one_max_on_each_side(self):
        from app.stock_filter_market_snapshot import _trimmed_up_down_volume_ratio_20_metrics

        changes = [1.0] * 12 + [-1.0] * 8 + [0.0] * 2
        closes = [100.0]
        for change in changes:
            closes.append(closes[-1] + change)
        volumes = [999.0] + list(range(1, 13)) + list(range(1, 9)) + [100.0, 200.0]

        result = _trimmed_up_down_volume_ratio_20_metrics(
            pd.DataFrame({"close": closes, "volume": volumes})
        )

        self.assertEqual(result["up_down_volume_ratio_20"], 2.3571)
        self.assertEqual(result["up_volume_sum_22_raw"], 78.0)
        self.assertEqual(result["down_volume_sum_22_raw"], 36.0)
        self.assertEqual(result["up_volume_max_removed_22"], 12.0)
        self.assertEqual(result["down_volume_max_removed_22"], 8.0)
        self.assertEqual(result["up_volume_sum_22_trimmed"], 66.0)
        self.assertEqual(result["down_volume_sum_22_trimmed"], 28.0)
        self.assertEqual(result["up_days_22"], 12)
        self.assertEqual(result["down_days_22"], 8)
        self.assertEqual(result["flat_days_22"], 2)
        self.assertEqual(result["up_down_volume_ratio_20_status"], "ok")

    def test_up_down_volume_ratio_20_requires_23_bars_and_two_days_per_side(self):
        from app.stock_filter_market_snapshot import _trimmed_up_down_volume_ratio_20_metrics

        short = _trimmed_up_down_volume_ratio_20_metrics(pd.DataFrame({
            "close": list(range(1, 23)), "volume": [1.0] * 22,
        }))
        one_down_closes = [100.0]
        for change in [1.0] * 21 + [-1.0]:
            one_down_closes.append(one_down_closes[-1] + change)
        one_down = _trimmed_up_down_volume_ratio_20_metrics(pd.DataFrame({
            "close": one_down_closes, "volume": [1.0] * 23,
        }))

        self.assertIsNone(short["up_down_volume_ratio_20"])
        self.assertEqual(short["up_down_volume_ratio_20_status"], "insufficient_history")
        self.assertIsNone(one_down["up_down_volume_ratio_20"])
        self.assertEqual(one_down["up_down_volume_ratio_20_status"], "insufficient_down_days")

    def test_up_down_volume_ratio_20_removes_only_one_when_maximum_volumes_tie(self):
        from app.stock_filter_market_snapshot import _trimmed_up_down_volume_ratio_20_metrics

        changes = [1.0, 1.0] + [-1.0, -1.0] + [0.0] * 18
        closes = [100.0]
        for change in changes:
            closes.append(closes[-1] + change)
        result = _trimmed_up_down_volume_ratio_20_metrics(pd.DataFrame({
            "close": closes,
            "volume": [1.0] + [10.0, 10.0, 5.0, 5.0] + [100.0] * 18,
        }))

        self.assertEqual(result["up_volume_sum_22_trimmed"], 10.0)
        self.assertEqual(result["down_volume_sum_22_trimmed"], 5.0)
        self.assertEqual(result["up_down_volume_ratio_20"], 2.0)

    def test_up_down_volume_ratio_50_uses_close_to_previous_close_and_excludes_flat_days(self):
        from app.stock_filter_market_snapshot import _up_down_volume_ratio_50_metrics

        changes = [1.0] * 25 + [-1.0] * 20 + [0.0] * 5
        closes = [100.0]
        for change in changes:
            closes.append(closes[-1] + change)
        volumes = [999.0] + [2.0] * 25 + [1.0] * 20 + [100.0] * 5
        frame = pd.DataFrame({"close": closes, "volume": volumes})

        result = _up_down_volume_ratio_50_metrics(frame)

        self.assertEqual(result["up_down_volume_ratio_50"], 2.5)
        self.assertEqual(result["up_volume_sum_50"], 50.0)
        self.assertEqual(result["down_volume_sum_50"], 20.0)
        self.assertEqual(result["up_days_50"], 25)
        self.assertEqual(result["down_days_50"], 20)
        self.assertEqual(result["flat_days_50"], 5)
        self.assertEqual(result["up_down_volume_ratio_50_status"], "ok")

    def test_up_down_volume_ratio_50_is_unknown_for_short_history_or_zero_down_volume(self):
        from app.stock_filter_market_snapshot import _up_down_volume_ratio_50_metrics

        short = _up_down_volume_ratio_50_metrics(pd.DataFrame({
            "close": list(range(1, 51)), "volume": [1.0] * 50,
        }))
        no_down = _up_down_volume_ratio_50_metrics(pd.DataFrame({
            "close": list(range(1, 52)), "volume": [1.0] * 51,
        }))

        self.assertIsNone(short["up_down_volume_ratio_50"])
        self.assertEqual(short["up_down_volume_ratio_50_status"], "insufficient_history")
        self.assertIsNone(no_down["up_down_volume_ratio_50"])
        self.assertEqual(no_down["up_down_volume_ratio_50_status"], "no_down_volume")

    def test_build_market_metrics_emits_one_record_per_stock_with_qfq_metrics(self):
        from app.stock_filter_market_snapshot import build_market_metrics

        dates = pd.bdate_range("2026-01-01", periods=25)
        frame = pd.DataFrame({
            "date": list(dates) * 2,
            "market": ["sh"] * 25 + ["sz"] * 25,
            "symbol": ["600001"] * 25 + ["000001"] * 25,
            "open": list(range(9, 34)) + list(range(19, 44)),
            "close": list(range(10, 35)) + list(range(20, 45)),
            "volume": [100.0] * 50,
            "free_float_shares": [10_000.0] * 50,
        })

        payload = build_market_metrics(frame)

        # v2股价收益比；v3趋势模版；v4均线多头；v5持续天数；v6任意N日涨跌幅；v7原始价涨停事件；v8涨跌量比50；v9去极值涨跌量比20；v10三年股价分位
        self.assertEqual(payload["schema_version"], "stock-filter-market-metrics-v11")
        self.assertIn("eps_ratio_5y", payload["metrics"]["sh:600001"])
        self.assertIn("price_percentile_3y", payload["metrics"]["sh:600001"])
        self.assertIn("trend_template_ok", payload["metrics"]["sh:600001"])
        self.assertIn("ma_alignment_duration", payload["metrics"]["sh:600001"])
        self.assertIn("return_close_history", payload["metrics"]["sh:600001"])
        self.assertIn("up_down_volume_ratio_50", payload["metrics"]["sh:600001"])
        self.assertIn("up_down_volume_ratio_20", payload["metrics"]["sh:600001"])
        self.assertEqual(payload["stocks"], 2)
        self.assertEqual(payload["metrics"]["sh:600001"]["return_1d"], round((34 / 33 - 1) * 100, 4))
        self.assertEqual(payload["metrics"]["sh:600001"]["turnover_5_sum"], 5.0)
        self.assertIsNone(payload["metrics"]["sh:600001"]["trend_weekly"])
        self.assertEqual(payload["metrics"]["sz:000001"]["qfq_as_of"], "2026-02-04")

    def test_build_market_metrics_records_auditable_blowup_break_evidence(self):
        from app.stock_filter_market_snapshot import build_market_metrics

        dates = pd.bdate_range("2026-01-01", periods=11)
        # V6-V10 establish VA=100; V1-V5 are 阳线且每一天放量超过3xVA.
        frame = pd.DataFrame({
            "date": dates,
            "market": ["sz"] * 11,
            "symbol": ["000001"] * 11,
            "open": [9.0] * 6 + [9.9, 10.0, 10.1, 10.2, 10.3],
            "close": [9.0] * 5 + [10.0, 10.1, 10.2, 10.3, 10.4, 11.0],
            "volume": [100.0] * 6 + [301.0] * 5,
            "free_float_shares": [10_000.0] * 11,
        })

        item = build_market_metrics(frame)["metrics"]["sz:000001"]

        self.assertTrue(item["blowup_break_volume_price_ok"])
        self.assertEqual(item["blowup_break_va"], 100.0)
        self.assertEqual(item["blowup_break_vol_ratios"], [3.01] * 5)
        self.assertEqual(item["blowup_break_return_5d"], 10.0)

    def test_build_market_metrics_emits_daily_and_short_trends_for_historical_blowup_validation(self):
        from app.stock_filter_market_snapshot import build_market_metrics

        dates = pd.bdate_range("2025-01-01", periods=260)
        closes = [10.0 + index * 0.1 for index in range(260)]
        frame = pd.DataFrame({
            "date": dates, "market": ["sz"] * 260, "symbol": ["000001"] * 260,
            "open": [value - 0.05 for value in closes], "close": closes,
            "volume": [100.0] * 260, "free_float_shares": [10_000.0] * 260,
        })

        item = build_market_metrics(frame)["metrics"]["sz:000001"]

        self.assertIn(item["trend_daily"], {"strong_bullish", "bullish", "recovering"})
        self.assertIn(item["short_trend"], {"strong_bullish", "bullish", "recovering"})


if __name__ == "__main__":
    unittest.main()
