from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.stock_filter import (_multi_group_matches, _swing_group_matches,
                              filter_response)
from app.strategy_pool import (StrategyPoolError, StrategyPoolStore,
                               evaluate_strategy_pool,
                               strategy_pool_capabilities)


def sample_plan(name: str = "低估成长") -> dict:
    return {
        "name": name,
        "scope": {"stock_scope": "all", "industry_l2_codes": [], "concept_codes": []},
        "steps": [
            {
                "id": "step-1",
                "name": "步骤 1",
                "conditions": [
                    {"field": "mrs_score", "operator": "range", "min": 70, "max": None}
                ],
            }
        ],
    }


def test_plan_store_creates_and_lists_named_plan(tmp_path: Path) -> None:
    store = StrategyPoolStore(tmp_path / "strategy_pool_plans.json")

    created = store.save(sample_plan())
    payload = store.list_plans()

    assert created["id"]
    assert created["name"] == "低估成长"
    assert created["created_at"] == created["updated_at"]
    assert payload["schema_version"] == "strategy-pool-plans-v1"
    assert payload["plans"] == [created]
    on_disk = json.loads((tmp_path / "strategy_pool_plans.json").read_text(encoding="utf-8"))
    assert on_disk == payload


def test_plan_store_rejects_duplicate_name_for_new_plan(tmp_path: Path) -> None:
    store = StrategyPoolStore(tmp_path / "strategy_pool_plans.json")
    store.save(sample_plan())

    with pytest.raises(StrategyPoolError) as error:
        store.save(sample_plan())

    assert error.value.code == "plan_name_conflict"
    assert error.value.status == 409
    assert len(store.list_plans()["plans"]) == 1


def test_plan_store_updates_existing_id_without_changing_created_at(tmp_path: Path) -> None:
    store = StrategyPoolStore(tmp_path / "strategy_pool_plans.json")
    created = store.save(sample_plan())
    updated_definition = sample_plan("低估成长修订")
    updated_definition["id"] = created["id"]
    updated_definition["steps"][0]["conditions"][0]["min"] = 80

    updated = store.save(updated_definition)

    assert updated["id"] == created["id"]
    assert updated["created_at"] == created["created_at"]
    assert updated["name"] == "低估成长修订"
    assert updated["steps"][0]["conditions"][0]["min"] == 80
    assert store.list_plans()["plans"] == [updated]


def test_saved_plans_keep_independent_stock_scopes(tmp_path: Path) -> None:
    store = StrategyPoolStore(tmp_path / "strategy_pool_plans.json")
    main_plan = sample_plan("主板方案")
    main_plan["scope"] = {"stock_scope": "main_board", "industry_l2_codes": ["I1"], "concept_codes": []}
    growth_plan = sample_plan("创业板方案")
    growth_plan["scope"] = {"stock_scope": "chinext", "industry_l2_codes": [], "concept_codes": ["C1"]}

    saved_main = store.save(main_plan)
    saved_growth = store.save(growth_plan)
    saved_main["scope"] = {"stock_scope": "star", "industry_l2_codes": ["I2"], "concept_codes": []}
    updated_main = store.save(saved_main)

    plans = {plan["name"]: plan for plan in store.list_plans()["plans"]}
    assert updated_main["scope"]["stock_scope"] == "star"
    assert plans["主板方案"]["scope"] == {"stock_scope": "star", "industry_l2_codes": ["I2"], "concept_codes": []}
    assert plans["创业板方案"]["id"] == saved_growth["id"]
    assert plans["创业板方案"]["scope"] == {"stock_scope": "chinext", "industry_l2_codes": [], "concept_codes": ["C1"]}


def test_plan_store_deletes_existing_and_rejects_unknown_id(tmp_path: Path) -> None:
    store = StrategyPoolStore(tmp_path / "strategy_pool_plans.json")
    created = store.save(sample_plan())

    deleted = store.delete(created["id"])

    assert deleted["id"] == created["id"]
    assert store.list_plans()["plans"] == []
    with pytest.raises(StrategyPoolError) as error:
        store.delete(created["id"])
    assert error.value.code == "plan_not_found"
    assert error.value.status == 404


def test_evaluate_strategy_pool_is_a_cumulative_funnel() -> None:
    source = [
        {"market": "sh", "symbol": "600001", "mrs_score": 80, "pe_ttm": 10},
        {"market": "sh", "symbol": "600002", "mrs_score": 70, "pe_ttm": 30},
        {"market": "sz", "symbol": "000001", "mrs_score": 60, "pe_ttm": 15},
        {"market": "sz", "symbol": "000002", "mrs_score": 20, "pe_ttm": 8},
    ]

    def fake_filter(params, *, candidate_keys=None, include_all_keys=False, strategy_semantics=False):
        rows = source
        if candidate_keys is not None:
            rows = [row for row in rows if (row["market"], row["symbol"]) in candidate_keys]
        if params.get("mrs_score_min"):
            rows = [row for row in rows if row["mrs_score"] >= float(params["mrs_score_min"][0])]
        if params.get("pe_ttm_max"):
            rows = [row for row in rows if row["pe_ttm"] <= float(params["pe_ttm_max"][0])]
        rows = sorted(rows, key=lambda row: (row["market"], row["symbol"]))
        return {
            "ok": True,
            "data_as_of": "2026-11-19",
            "total_universe": len(source),
            "total_matched": len(rows),
            "rows": rows,
            "_matched_keys": [(row["market"], row["symbol"]) for row in rows] if include_all_keys else [],
        }

    result = evaluate_strategy_pool(
        {
            "scope": {"stock_scope": "all", "industry_l2_codes": [], "concept_codes": []},
            "steps": [
                {"id": "s1", "name": "强度", "conditions": [
                    {"field": "mrs_score", "operator": "range", "min": 50, "max": None}
                ]},
                {"id": "s2", "name": "估值", "conditions": [
                    {"field": "pe_ttm", "operator": "range", "min": None, "max": 20}
                ]},
            ],
            "selected_step_id": "s2",
            "page": 1,
            "sort": "symbol",
            "direction": "asc",
        },
        filterer=fake_filter,
    )

    assert result["initial_scope"]["matched_count"] == 4
    assert result["steps"][0]["input_count"] == 4
    assert result["steps"][0]["matched_count"] == 3
    assert result["steps"][1]["input_count"] == 3
    assert result["steps"][1]["matched_count"] == 2
    assert [(row["market"], row["symbol"]) for row in result["rows"]] == [
        ("sh", "600001"), ("sz", "000001")
    ]


def test_stock_filter_internal_candidate_keys_are_applied_before_pagination() -> None:
    result = filter_response(
        {"page": ["1"], "page_size": ["50"], "sort": ["symbol"], "order": ["asc"]},
        candidate_keys={("sh", "600036"), ("sz", "300059")},
        include_all_keys=True,
    )

    assert result["ok"] is True
    assert result["total_matched"] == 2
    assert result["_matched_keys"] == [("sz", "300059"), ("sh", "600036")]
    assert [(row["market"], row["symbol"]) for row in result["rows"]] == result["_matched_keys"]


def test_capability_catalog_exposes_manual_current_filters_only() -> None:
    payload = strategy_pool_capabilities()
    fields = {item["id"]: item for group in payload["groups"] for item in group["conditions"]}

    assert payload["schema_version"] == "strategy-pool-capabilities-v1"
    assert payload["required_options"]["annual_period"] == [
        {"value": "2025A", "label": "2025A"},
    ]
    assert {
        "rps_total", "price", "turnover_percentile_1y", "pe_ttm", "annual_total",
        "quarterly_total", "trend_daily", "macd_cross", "mrs_score", "wyckoff_type",
        "swing_state",
    } <= set(fields)
    assert "preset" not in fields
    assert "as_of_date" not in fields
    assert fields["annual_total"]["fixed_params"] == {"financial_model_code": "general"}
    assert fields["annual_total"]["requires"] == ["annual_period"]
    assert fields["quarterly_total"]["fixed_params"] == {"financial_model_code": "general"}
    assert fields["quarterly_total"]["requires"] == ["quarterly_period"]
    assert fields["turnover_percentile_1y_first_cross"]["kind"] == "compound"
    assert fields["turnover_percentile_1y_first_cross"]["params"] == [
        "turnover_percentile_1y_cross_n", "turnover_percentile_1y_first_m",
    ]
    assert fields["up_down_volume_ratio_50"]["label"] == "涨跌量比50"
    assert fields["up_down_volume_ratio_50"]["unit"] == "倍"
    assert fields["up_down_volume_ratio_20"]["label"] == "涨跌量比20"
    assert fields["up_down_volume_ratio_20"]["unit"] == "倍"
    assert fields["volume_ma50_ratio"]["label"] == "缩量（当日量 / MA50）"
    assert fields["volume_ma50_ratio"]["unit"] == "倍"
    assert fields["volume_ma50_ratio"]["min"] == 0


def test_volume_ma50_ratio_condition_compiles_and_supports_result_sort():
    captured = []

    def fake_filter(params, *, candidate_keys=None, include_all_keys=False, strategy_semantics=False):
        captured.append(params)
        return {"ok": True, "data_as_of": "2026-11-19", "total_universe": 1,
                "total_matched": 1, "total_pages": 1,
                "rows": [{"market": "sz", "symbol": "000001", "volume_ma50_ratio": 0.65}],
                "_matched_keys": [("sz", "000001")]}

    result = evaluate_strategy_pool({
        "scope": {"stock_scope": "all"},
        "steps": [{"id": "s1", "name": "缩量", "conditions": [{
            "field": "volume_ma50_ratio", "operator": "range", "min": None, "max": 0.7,
        }]}],
        "selected_step_id": "s1",
        "sort": "volume_ma50_ratio",
        "direction": "asc",
    }, filterer=fake_filter)

    assert captured[1]["volume_ma50_ratio_max"] == ["0.7"]
    assert captured[1]["sort"] == ["volume_ma50_ratio"]
    assert result["rows"][0]["volume_ma50_ratio"] == 0.65


def test_up_down_volume_ratio_condition_compiles_and_supports_result_sort():
    captured = []

    def fake_filter(params, *, candidate_keys=None, include_all_keys=False, strategy_semantics=False):
        captured.append(params)
        return {"ok": True, "data_as_of": "2026-11-19", "total_universe": 1,
                "total_matched": 1, "total_pages": 1,
                "rows": [{"market": "sz", "symbol": "000001", "up_down_volume_ratio_50": 2.5}],
                "_matched_keys": [("sz", "000001")]}

    result = evaluate_strategy_pool({
        "scope": {"stock_scope": "all"},
        "steps": [{"id": "s1", "name": "量价", "conditions": [{
            "field": "up_down_volume_ratio_50", "operator": "range", "min": 1.2, "max": None,
        }]}],
        "selected_step_id": "s1",
        "sort": "up_down_volume_ratio_50",
        "direction": "desc",
    }, filterer=fake_filter)

    assert captured[1]["up_down_volume_ratio_50_min"] == ["1.2"]
    assert captured[1]["sort"] == ["up_down_volume_ratio_50"]
    assert result["rows"][0]["up_down_volume_ratio_50"] == 2.5


def test_trimmed_up_down_volume_ratio_20_condition_compiles_and_supports_result_sort():
    captured = []

    def fake_filter(params, *, candidate_keys=None, include_all_keys=False, strategy_semantics=False):
        captured.append(params)
        return {"ok": True, "data_as_of": "2026-11-19", "total_universe": 1,
                "total_matched": 1, "total_pages": 1,
                "rows": [{"market": "sz", "symbol": "000001", "up_down_volume_ratio_20": 2.5}],
                "_matched_keys": [("sz", "000001")]}

    result = evaluate_strategy_pool({
        "scope": {"stock_scope": "all"},
        "steps": [{"id": "s1", "name": "量价", "conditions": [{
            "field": "up_down_volume_ratio_20", "operator": "range", "min": 1.2, "max": None,
        }]}],
        "selected_step_id": "s1",
        "sort": "up_down_volume_ratio_20",
        "direction": "desc",
    }, filterer=fake_filter)

    assert captured[1]["up_down_volume_ratio_20_min"] == ["1.2"]
    assert captured[1]["sort"] == ["up_down_volume_ratio_20"]
    assert result["rows"][0]["up_down_volume_ratio_20"] == 2.5


@pytest.mark.parametrize("sort_field", ["price_percentile_5y", "total_market_cap"])
def test_strategy_pool_supports_price_percentile_and_market_cap_result_sort(sort_field):
    captured = []

    def fake_filter(params, *, candidate_keys=None, include_all_keys=False, strategy_semantics=False):
        captured.append(params)
        return {"ok": True, "data_as_of": "2026-11-19", "total_universe": 1,
                "total_matched": 1, "total_pages": 1,
                "rows": [{"market": "sh", "symbol": "600690", sort_field: 88.0}],
                "_matched_keys": [("sh", "600690")]}

    result = evaluate_strategy_pool({
        "scope": {"stock_scope": "all"},
        "steps": [{"id": "s1", "name": "量化", "conditions": [{
            "field": "price", "operator": "range", "min": 0, "max": None,
        }]}],
        "selected_step_id": "s1", "sort": sort_field, "direction": "desc",
    }, filterer=fake_filter)

    assert captured[1]["sort"] == [sort_field]
    assert result["rows"][0][sort_field] == 88.0


def test_scope_can_be_selected_as_fixed_first_step():
    calls = []

    def fake_filter(params, *, candidate_keys=None, include_all_keys=False, strategy_semantics=False):
        calls.append((params, candidate_keys))
        if candidate_keys is None:
            return {"ok": True, "data_as_of": "2026-11-19", "universe_total": 3,
                    "total_universe": 3, "total_matched": 2, "total_pages": 1,
                    "rows": [{"market": "sh", "symbol": "600000"},
                             {"market": "sh", "symbol": "600001"}],
                    "_matched_keys": [("sh", "600000"), ("sh", "600001")]}
        return {"ok": True, "data_as_of": "2026-11-19", "total_universe": 2,
                "total_matched": 1, "total_pages": 1,
                "rows": [{"market": "sh", "symbol": "600001"}],
                "_matched_keys": [("sh", "600001")]}

    result = evaluate_strategy_pool({
        "scope": {"stock_scope": "main_board", "industry_l2_codes": [], "concept_codes": []},
        "steps": [{"id": "s1", "name": "价格", "conditions": [{
            "field": "price", "operator": "range", "min": 10, "max": None,
        }]}],
        "selected_step_id": "__scope__", "sort": "symbol", "direction": "asc",
    }, filterer=fake_filter)

    assert result["selected_step_id"] == "__scope__"
    assert result["total_matched"] == 2
    assert [row["symbol"] for row in result["rows"]] == ["600000", "600001"]
    assert result["initial_scope"] == {"input_count": 3, "matched_count": 2}
    assert len(calls) == 2


def test_capabilities_include_three_year_price_percentile_range():
    payload = strategy_pool_capabilities()
    conditions = {condition['id']: condition
                  for group in payload['groups'] for condition in group['conditions']}
    condition = conditions['price_percentile_3y']
    assert condition['label'] == '股价三年分位'
    assert condition['unit'] == '%'
    assert condition['min'] == 0
    assert condition['max'] == 100


def test_turnover_first_cross_condition_compiles_custom_n_and_m() -> None:
    captured = []

    def fake_filter(params, *, candidate_keys=None, include_all_keys=False, strategy_semantics=False):
        captured.append(params)
        return {"ok": True, "data_as_of": "2026-11-19", "total_universe": 1,
                "total_matched": 1, "total_pages": 1, "rows": [],
                "_matched_keys": [("sz", "000001")]}

    evaluate_strategy_pool({
        "scope": {"stock_scope": "all"},
        "steps": [{"id": "s1", "name": "换手首次", "conditions": [{
            "field": "turnover_percentile_1y_first_cross", "operator": "compound",
            "values": {"turnover_percentile_1y_cross_n": 75.5,
                       "turnover_percentile_1y_first_m": 30},
        }]}],
        "selected_step_id": "s1",
    }, filterer=fake_filter)

    assert captured[1]["turnover_percentile_1y_cross_n"] == ["75.5"]
    assert captured[1]["turnover_percentile_1y_first_m"] == ["30"]


def test_evaluate_rejects_unknown_condition_before_filtering() -> None:
    with pytest.raises(StrategyPoolError) as error:
        evaluate_strategy_pool({
            "scope": {"stock_scope": "all"},
            "steps": [{"id": "s1", "name": "错误", "conditions": [
                {"field": "made_up_score", "operator": "range", "min": 1, "max": 2}
            ]}],
            "selected_step_id": "s1",
        }, filterer=lambda *args, **kwargs: {"ok": True})

    assert error.value.code == "invalid_strategy_pool"
    assert "made_up_score" in error.value.message


def test_financial_and_multi_conditions_compile_to_existing_filter_params() -> None:
    captured = []

    def fake_filter(params, *, candidate_keys=None, include_all_keys=False, strategy_semantics=False):
        captured.append(params)
        keys = [("sh", "600001")]
        return {
            "ok": True, "data_as_of": "2026-11-19", "total_universe": 1,
            "total_matched": 1, "total_pages": 1, "rows": [], "_matched_keys": keys,
        }

    evaluate_strategy_pool({
        "scope": {"stock_scope": "all"},
        "steps": [{"id": "s1", "name": "质量趋势", "conditions": [
            {"field": "annual_total", "operator": "range", "min": 70, "max": None,
             "annual_period": "2025A"},
            {"field": "trend_daily", "operator": "multi", "values": ["strong_bullish", "bullish"]},
        ]}],
        "selected_step_id": "s1",
    }, filterer=fake_filter)

    step_params = captured[1]
    assert step_params["annual_total_min"] == ["70"]
    assert step_params["annual_period"] == ["2025A"]
    assert step_params["financial_model_code"] == ["general"]
    assert step_params["trend_daily"] == ["strong_bullish,bullish"]


def test_plan_store_rejects_invalid_definition_before_writing(tmp_path: Path) -> None:
    store = StrategyPoolStore(tmp_path / "strategy_pool_plans.json")
    plan = sample_plan()
    plan["steps"][0]["conditions"][0]["field"] = "unknown_metric"

    with pytest.raises(StrategyPoolError) as error:
        store.save(plan)

    assert error.value.code == "invalid_strategy_pool"
    assert not (tmp_path / "strategy_pool_plans.json").exists()


def test_plan_store_serializes_concurrent_saves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = StrategyPoolStore(tmp_path / "strategy_pool_plans.json")
    original_write = StrategyPoolStore._write

    def slow_write(self, payload):
        time.sleep(0.02)
        return original_write(self, payload)

    monkeypatch.setattr(StrategyPoolStore, "_write", slow_write)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda index: store.save(sample_plan(f"方案{index}")), range(8)))

    assert {plan["name"] for plan in store.list_plans()["plans"]} == {f"方案{index}" for index in range(8)}


def test_strategy_multiselect_is_or_while_legacy_mode_remains_all_selected() -> None:
    selected = {"zero_below", "zero_above"}
    actual = {"zero_below"}

    assert _multi_group_matches(selected, actual, strategy_semantics=True) is True
    assert _multi_group_matches(selected, actual, strategy_semantics=False) is False


def test_strategy_swing_fields_are_and_but_values_inside_each_field_are_or() -> None:
    assert _swing_group_matches(
        state="上涨突破", status="ok", tendency="bull", star="bull:2",
        selected_states={"上涨突破", "低点抬升型上行"},
        selected_tendencies={"bull"}, selected_stars={"bull:1", "bull:2"},
        strategy_semantics=True,
    ) is True
    assert _swing_group_matches(
        state="上涨突破", status="ok", tendency="bear", star="bear:2",
        selected_states={"上涨突破"}, selected_tendencies={"bull"}, selected_stars=set(),
        strategy_semantics=True,
    ) is False
    assert _swing_group_matches(
        state="上涨突破", status="ok", tendency="bear", star="bear:2",
        selected_states={"上涨突破"}, selected_tendencies={"bull"}, selected_stars=set(),
        strategy_semantics=False,
    ) is True
