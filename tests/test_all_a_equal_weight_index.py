import pandas as pd


def test_board_scope_classification_is_mutually_exclusive() -> None:
    from app.all_a_equal_weight_index import classify_board_scope

    assert classify_board_scope("sh", "600000") == "main"
    assert classify_board_scope("sz", "002594") == "main"
    assert classify_board_scope("sz", "300750") == "chinext"
    assert classify_board_scope("sz", "301308") == "chinext"
    assert classify_board_scope("sh", "688981") == "star"
    assert classify_board_scope("sh", "689009") == "star"
    assert classify_board_scope("bj", "920001") == "bse"
    assert classify_board_scope("sh", "000001") is None


def test_builder_publishes_five_scope_snapshots_and_selected_scope_response(tmp_path, monkeypatch) -> None:
    import app.all_a_equal_weight_index as module

    dates = pd.bdate_range("2018-12-03", periods=550)
    securities = (
        ("sh", "600000", 0.001),
        ("sz", "300750", 0.002),
        ("sh", "688981", -0.001),
        ("bj", "920001", 0.003),
    )
    prices = {symbol: 10.0 for _, symbol, _ in securities}
    rows = []
    for day_index, day in enumerate(dates):
        for market, symbol, daily_return in securities:
            if day_index:
                prices[symbol] *= 1 + daily_return
            rows.append({"date": day, "market": market, "symbol": symbol, "close": prices[symbol]})

    payload = module.build_all_a_equal_weight_index(
        pd.DataFrame(rows), base_year=2020, minimum_history=250,
        min_eligible_universe=1,
    )

    assert payload["schema_version"] == "all-a-equal-weight-index-v2"
    assert list(payload["scopes"]) == ["all", "main", "chinext", "star", "bse"]
    assert payload["summary"] == payload["scopes"]["all"]["summary"]
    assert payload["scopes"]["main"]["summary"]["eligible_stock_count"] == 1
    assert payload["scopes"]["chinext"]["summary"]["eligible_stock_count"] == 1
    assert payload["scopes"]["star"]["summary"]["eligible_stock_count"] == 1
    assert payload["scopes"]["bse"]["summary"]["eligible_stock_count"] == 1
    assert "return_20_pct" in payload["scopes"]["all"]["summary"]
    assert "return_60_pct" in payload["scopes"]["all"]["summary"]
    assert payload["scopes"]["all"]["summary"]["history_excluded_stock_count"] == 0

    snapshot = tmp_path / "all_a_equal_weight_index_current.json"
    snapshot.write_text(__import__("json").dumps(payload), encoding="utf-8")
    monkeypatch.setattr(module, "CURRENT_SNAPSHOT", snapshot)
    module._load_for_fingerprint.cache_clear()
    response = module.index_response("20", "star")
    assert response["ok"] is True
    assert response["scope"] == "star"
    assert response["scope_label"] == "科创板"
    assert len(response["history"]) == 20
    assert set(response["scope_summaries"]) == {"all", "main", "chinext", "star", "bse"}

    target_date = payload["scopes"]["all"]["history"][-10]["date"]
    historical = module.index_response("20", "star", target_date)
    assert historical["summary"]["as_of_date"] == target_date
    assert all(
        item["as_of_date"] == target_date
        for item in historical["scope_summaries"].values()
        if item["available"]
    )


def test_index_response_rejects_unknown_scope() -> None:
    from app.all_a_equal_weight_index import index_response

    result = index_response("20", "unknown")
    assert result["ok"] is False
    assert result["error"]["code"] == "invalid_scope"


def test_equal_weight_index_uses_2020_base_and_daily_equal_returns() -> None:
    from app.all_a_equal_weight_index import build_all_a_equal_weight_index

    dates = pd.bdate_range("2018-12-03", periods=550)
    rows = []
    prices = {"000001": 10.0, "600000": 20.0}
    for day_index, day in enumerate(dates):
        for market, symbol, daily_return in (("sz", "000001", 0.01), ("sh", "600000", -0.01)):
            if day_index:
                prices[symbol] *= 1 + daily_return
            rows.append({"date": day, "market": market, "symbol": symbol, "close": prices[symbol]})

    payload = build_all_a_equal_weight_index(
        pd.DataFrame(rows), base_year=2020, minimum_history=250,
        min_eligible_universe=1,
    )
    history = payload["history"]

    assert payload["schema_version"] == "all-a-equal-weight-index-v2"
    assert payload["base_value"] == 1000.0
    assert payload["base_date"].startswith("2020-")
    assert history[0]["index_value"] == 1000.0
    assert all(abs(row["daily_return_pct"]) < 1e-9 for row in history)
    assert history[-1]["index_value"] == 1000.0
    assert history[-1]["ma20"] == 1000.0
    assert history[-1]["ma60"] == 1000.0
    assert history[-1]["eligible_stock_count"] == 2
    assert history[-1]["coverage_ratio"] == 100.0
    assert history[-1]["above_ma60_ratio"] == 50.0


def test_trend_and_regime_rules_are_explicit_and_missing_safe() -> None:
    from app.all_a_equal_weight_index import classify_regime, classify_trend

    assert classify_trend(120, 115, 110, 112, 108) == ("strong_bull", "强势多头")
    assert classify_trend(90, 95, 100, 97, 101) == ("bear", "空头")
    assert classify_trend(None, 95, 100, 97, 101) == ("unavailable", "数据不足")

    bull = classify_regime(index_value=120, ma20=115, ma60=110, ma60_5d_ago=108,
                           return_60_pct=8, above_ma60_ratio=60)
    bear = classify_regime(index_value=90, ma20=95, ma60=100, ma60_5d_ago=102,
                           return_60_pct=-8, above_ma60_ratio=40)
    missing = classify_regime(index_value=90, ma20=95, ma60=100, ma60_5d_ago=102,
                              return_60_pct=-8, above_ma60_ratio=None)
    assert bull["score"] == 5 and bull["state"] == "bull" and bull["label"] == "牛市环境"
    assert bear["score"] == -5 and bear["state"] == "bear" and bear["label"] == "熊市环境"
    assert missing["state"] == "unavailable" and missing["score"] is None


def test_ytd_summary_uses_previous_year_last_close_and_ytd_drawdown() -> None:
    from app.all_a_equal_weight_index import summarize_history

    history = [
        {"date": "2025-12-31", "index_value": 1000.0},
        {"date": "2026-01-02", "index_value": 1100.0},
        {"date": "2026-01-05", "index_value": 880.0},
        {"date": "2026-01-06", "index_value": 990.0},
    ]
    summary = summarize_history(history)
    assert summary["ytd_return_pct"] == -1.0
    assert summary["ytd_max_drawdown_pct"] == -20.0
    assert summary["ytd_drawdown_peak_date"] == "2026-01-02"
    assert summary["ytd_drawdown_trough_date"] == "2026-01-05"
    assert summary["current_drawdown_pct"] == -10.0


def test_ytd_drawdown_includes_previous_year_close_as_starting_peak() -> None:
    from app.all_a_equal_weight_index import summarize_history

    summary = summarize_history([
        {"date": "2025-12-31", "index_value": 1200.0},
        {"date": "2026-01-02", "index_value": 1000.0},
        {"date": "2026-01-05", "index_value": 900.0},
    ])

    assert summary["ytd_return_pct"] == -25.0
    assert summary["ytd_max_drawdown_pct"] == -25.0
    assert summary["ytd_drawdown_peak_date"] == "2025-12-31"
    assert summary["ytd_drawdown_trough_date"] == "2026-01-05"
    assert summary["current_drawdown_pct"] == -25.0


def test_builder_rejects_a_partial_latest_trading_day() -> None:
    import pytest
    from app.all_a_equal_weight_index import build_all_a_equal_weight_index

    dates = pd.bdate_range("2019-01-02", periods=270)
    rows = []
    for day_index, day in enumerate(dates):
        symbols = ("000001", "000002") if day_index < len(dates) - 1 else ("000001",)
        for symbol in symbols:
            rows.append({"date": day, "market": "sz", "symbol": symbol, "close": 10 + day_index * 0.01})

    with pytest.raises(ValueError, match="latest trading day coverage is incomplete"):
        build_all_a_equal_weight_index(
            pd.DataFrame(rows), base_year=2020, minimum_history=20,
            min_eligible_universe=1, min_latest_relative_universe=0.8,
        )


def test_board_scope_uses_its_own_history_coverage_floor() -> None:
    from app.all_a_equal_weight_index import build_all_a_equal_weight_index

    dates = pd.bdate_range("2019-01-02", periods=300)
    rows = []
    old_securities = (
        [("sh", f"6000{index:02d}") for index in range(10)]
        + [("bj", f"92000{index}") for index in range(1, 4)]
    )
    for day_index, day in enumerate(dates):
        for market, symbol in old_securities:
            rows.append({"date": day, "market": market, "symbol": symbol, "close": 10 + day_index * 0.01})
        if day_index >= len(dates) - 50:
            rows.append({"date": day, "market": "bj", "symbol": "920004", "close": 12 + day_index * 0.01})

    payload = build_all_a_equal_weight_index(
        pd.DataFrame(rows), base_year=2020, minimum_history=100,
        min_eligible_universe=1,
    )

    assert payload["scopes"]["all"]["summary"]["coverage_ratio"] > 90
    assert payload["scopes"]["bse"]["summary"]["coverage_ratio"] == 75.0
    assert payload["scopes"]["bse"]["summary"]["history_excluded_stock_count"] == 1


def test_snapshot_loader_rejects_non_object_json(tmp_path, monkeypatch) -> None:
    import app.all_a_equal_weight_index as module

    malformed = tmp_path / "all_a_equal_weight_index_current.json"
    malformed.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(module, "CURRENT_SNAPSHOT", malformed)
    module._load_for_fingerprint.cache_clear()

    assert module.load_current_snapshot() == {}
    assert module.index_response("250")["error"]["code"] == "all_a_equal_weight_unavailable"


def test_snapshot_loader_rejects_malformed_history_shapes(tmp_path, monkeypatch) -> None:
    import json
    import app.all_a_equal_weight_index as module

    malformed = tmp_path / "all_a_equal_weight_index_current.json"
    monkeypatch.setattr(module, "CURRENT_SNAPSHOT", malformed)
    invalid_histories = [3, "x", {}, [], [{"date": "2026-11-19"}]]
    for history in invalid_histories:
        malformed.write_text(json.dumps({
            "schema_version": module.SCHEMA,
            "as_of_date": "2026-11-19",
            "summary": {},
            "history": history,
        }), encoding="utf-8")
        module._load_for_fingerprint.cache_clear()
        assert module.load_current_snapshot() == {}
        assert module.index_response("250")["error"]["code"] == "all_a_equal_weight_unavailable"


def test_snapshot_fingerprint_detects_same_size_same_mtime_atomic_replacement(tmp_path, monkeypatch) -> None:
    import os
    import app.all_a_equal_weight_index as module

    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    first.write_text('{"x":1}', encoding="utf-8")
    second.write_text('{"x":2}', encoding="utf-8")
    fixed_ns = 1_800_000_000_000_000_000
    os.utime(first, ns=(fixed_ns, fixed_ns))
    os.utime(second, ns=(fixed_ns, fixed_ns))

    monkeypatch.setattr(module, "CURRENT_SNAPSHOT", first)
    first_fingerprint = module._fingerprint()
    monkeypatch.setattr(module, "CURRENT_SNAPSHOT", second)
    second_fingerprint = module._fingerprint()

    assert first.stat().st_size == second.stat().st_size
    assert first.stat().st_mtime_ns == second.stat().st_mtime_ns
    assert first_fingerprint != second_fingerprint
