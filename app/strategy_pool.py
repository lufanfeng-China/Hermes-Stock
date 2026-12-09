"""Saved strategy-pool plans and cumulative screening helpers."""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping


PLAN_SCHEMA_VERSION = "strategy-pool-plans-v1"
SCOPE_STEP_ID = "__scope__"
_STORE_LOCKS: dict[str, threading.RLock] = {}
_STORE_LOCKS_GUARD = threading.Lock()


def _condition(
    condition_id: str,
    label: str,
    kind: str = "range",
    *,
    unit: str = "",
    minimum: float | None = None,
    maximum: float | None = None,
    options: list[tuple[str, str]] | None = None,
    requires: list[str] | None = None,
    fixed_params: Mapping[str, str] | None = None,
    params: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": condition_id, "label": label, "kind": kind, "unit": unit,
        "min": minimum, "max": maximum,
        "options": [{"value": value, "label": title} for value, title in (options or [])],
        "requires": list(requires or []), "fixed_params": dict(fixed_params or {}),
        "params": list(params or []), "missing_behavior": "exclude",
    }


def strategy_pool_capabilities() -> dict[str, Any]:
    general = {"financial_model_code": "general"}
    groups = [
        {"id": "rps", "label": "RPS 强度", "conditions": [
            _condition("rps_20", "RPS20", minimum=0, maximum=100),
            _condition("rps_50", "RPS50", minimum=0, maximum=100),
            _condition("rps_120", "RPS120", minimum=0, maximum=100),
            _condition("rps_250", "RPS250", minimum=0, maximum=100),
            _condition("rps_total", "RPS Total", minimum=0, maximum=400),
        ]},
        {"id": "market", "label": "基础行情与估值", "conditions": [
            _condition("price", "现价", unit="元"),
            _condition("return_1d", "当日涨跌", unit="%"),
            _condition("return_n", "N 日涨跌幅", "compound", unit="%", params=["return_n_days", "return_n_pct_min", "return_n_pct_max"]),
            _condition("change_days", "N 日涨跌天数", "compound", params=["change_days_n", "up_days_min", "up_days_max", "down_days_min", "down_days_max"]),
            _condition("limit_up_n_days", "N 日内有过涨停", "integer", minimum=1, maximum=250),
            _condition("price_percentile_3y", "股价三年分位", unit="%", minimum=0, maximum=100),
            _condition("price_percentile_5y", "股价五年分位", unit="%", minimum=0, maximum=100),
            _condition("turnover_percentile_1y", "一年换手率分位", unit="%", minimum=0, maximum=100),
            _condition("turnover_percentile_1y_first_cross", "一年换手率分位首次上穿", "compound",
                       params=["turnover_percentile_1y_cross_n", "turnover_percentile_1y_first_m"]),
            _condition("pe_ttm", "PE-TTM"),
            _condition("pe_percentile_5y", "PE-TTM 五年分位", unit="%", minimum=0, maximum=100),
            _condition("ps_ttm", "PS-TTM"),
            _condition("total_market_cap", "总市值", unit="亿元"),
            _condition("free_float_market_cap", "流通市值", unit="亿元"),
            _condition("volume_ratio_5", "量比", unit="倍", minimum=0),
            _condition("volume_ma50_ratio", "缩量（当日量 / MA50）", unit="倍", minimum=0),
            _condition("up_down_volume_ratio_20", "涨跌量比20", unit="倍", minimum=0),
            _condition("up_down_volume_ratio_50", "涨跌量比50", unit="倍", minimum=0),
            _condition("ma5_distance_pct", "收盘价距 MA5", unit="%"),
            _condition("ma10_distance_pct", "收盘价距 MA10", unit="%"),
            _condition("ma20_distance_pct", "收盘价距 MA20", unit="%"),
            _condition("eps_ratio_5y", "股价收益比", unit="%"),
        ]},
        {"id": "financial", "label": "普通工商财务", "conditions": [
            _condition("niche_leader", "细分龙头", "select", options=[("yes", "是"), ("no", "否")]),
            _condition("composite_total", "综合分（五年+当季）", minimum=0, maximum=100, requires=["annual_period", "quarterly_period"], fixed_params=general),
            _condition("annual_total", "五年健康总分", minimum=0, maximum=100, requires=["annual_period"], fixed_params=general),
            *[_condition(f"annual_{code}", label, minimum=0, maximum=maximum, requires=["annual_period"], fixed_params=general)
              for code, label, maximum in (
                  ("growth_quality", "五年核心增长质量", 20), ("profitability", "五年盈利能力", 20),
                  ("cash_quality", "五年现金含金量", 20), ("working_capital", "五年营运资本", 15),
                  ("reinvestment", "五年再投资效率", 10), ("financial_risk", "五年财务风险", 15))],
            _condition("quarterly_total", "当季健康总分", minimum=0, maximum=100, requires=["quarterly_period"], fixed_params=general),
            *[_condition(f"quarterly_{code}", label, minimum=0, maximum=maximum, requires=["quarterly_period"], fixed_params=general)
              for code, label, maximum in (
                  ("growth", "当季核心增长质量", 20), ("profitability", "当季盈利能力", 20),
                  ("cash", "当季现金含金量", 20), ("working_capital", "当季营运资本", 15),
                  ("reinvestment", "当季再投资效率", 10), ("financial_risk", "当季财务风险", 15))],
        ]},
        {"id": "trend", "label": "趋势", "conditions": [
            _condition("trend_daily", "日线趋势", "multi", options=[(x, y) for x, y in (("strong_bullish", "强多头"), ("bullish", "多头"), ("recovering", "修复中"), ("neutral", "震荡"), ("bearish", "空头"), ("strong_bearish", "强空头"))]),
            _condition("trend_weekly", "周线趋势", "multi", options=[(x, y) for x, y in (("strong_bullish", "强多头"), ("bullish", "多头"), ("neutral", "震荡"), ("bearish", "空头"))]),
            _condition("trend_monthly", "月线趋势", "multi", options=[(x, y) for x, y in (("strong_bullish", "强多头"), ("bullish", "多头"), ("neutral", "震荡"), ("bearish", "空头"))]),
        ]},
        {"id": "technical", "label": "技术信号", "conditions": [
            _condition("macd_cross", "MACD 金叉", "multi", options=[("zero_below", "零轴下金叉"), ("zero_above", "零轴上金叉")]),
            _condition("golden_cross", "均线金叉", "multi", options=[("5/10", "MA5/MA10"), ("10/20", "MA10/MA20"), ("20/60", "MA20/MA60")]),
            _condition("ma_alignment", "均线多头", "multi", options=[("5/10/20", "MA5>MA10>MA20"), ("10/20/30", "MA10>MA20>MA30"), ("10/30/60", "MA10>MA30>MA60"), ("20/60/120", "MA20>MA60>MA120")]),
            _condition("ma_alignment_days", "当前多头持续天数", minimum=1),
        ]},
        {"id": "relative", "label": "相对大盘强弱", "conditions": [
            _condition("mrs_score", "MRS 强弱分", minimum=0, maximum=100),
            _condition("excess_return_5_pp", "ER5", unit="pp"),
            _condition("excess_return_20_pp", "ER20", unit="pp"),
            _condition("down_market_win_rate_20", "抗跌跑赢率", unit="%", minimum=0, maximum=100),
            _condition("down_market_total_excess_pp_20", "抗跌超额总数", unit="pp"),
        ]},
        {"id": "wyckoff", "label": "威科夫量价事件", "conditions": [
            _condition("wyckoff_type", "事件类型", "multi", options=[("Spring", "Spring"), ("SOS", "SOS"), ("LPS", "LPS")]),
            _condition("wyckoff_status", "事件状态", "multi", options=[("candidate", "候选"), ("confirmed", "已确认")]),
            _condition("wyckoff_since", "事件发生日起", "date"),
        ]},
        {"id": "swing", "label": "波峰波谷", "conditions": [
            _condition("swing_state", "结构状态", "multi", options=[(value, value) for value in ("上涨突破", "低点抬升型上行", "收敛／突破上行", "上涨止跌待确认", "较高波谷已确认（待突破）", "原正统下行／突破最近峰（反转候选）", "原高点降低型下行形状／突破最近峰（反转候选）")]),
            _condition("swing_entry", "刚进入结构状态", "compound", params=["swing_state", "swing_entry_days"]),
            _condition("swing_tendency", "结构倾向", "multi", options=[("bull", "偏多")]),
            _condition("swing_star", "星级类别", "multi", options=[("bull:1", "1星"), ("bull:2", "2星"), ("bull:3", "3星")]),
            _condition("swing_observation", "独立结构观察", "multi", options=[("new_low_risk", "未确认新低"), ("pressure_line", "下降压力线")]),
        ]},
    ]
    return {
        "ok": True,
        "schema_version": "strategy-pool-capabilities-v1",
        "required_options": {
            "annual_period": [{"value": "2025A", "label": "2025A"}],
        },
        "groups": groups,
    }


class StrategyPoolError(ValueError):
    def __init__(self, code: str, message: str, *, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


class StrategyPoolStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def _empty(self) -> dict[str, Any]:
        return {"schema_version": PLAN_SCHEMA_VERSION, "updated_at": None, "plans": []}

    @contextmanager
    def _locked(self):
        key = str(self.path.resolve())
        with _STORE_LOCKS_GUARD:
            thread_lock = _STORE_LOCKS.setdefault(key, threading.RLock())
        with thread_lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            lock_path = self.path.with_suffix(self.path.suffix + ".lock")
            with lock_path.open("a+b") as handle:
                if os.name == "nt":
                    import msvcrt
                    if handle.tell() == 0:
                        handle.write(b"\0")
                        handle.flush()
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    if os.name == "nt":
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _read_unlocked(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._empty()
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StrategyPoolError("invalid_plan_store", "策略池方案文件无法读取或JSON损坏", status=500) from exc
        if payload.get("schema_version") != PLAN_SCHEMA_VERSION or not isinstance(payload.get("plans"), list):
            raise StrategyPoolError("invalid_plan_store", "策略池方案文件结构无效", status=500)
        return payload

    def list_plans(self) -> dict[str, Any]:
        with self._locked():
            return self._read_unlocked()

    def _write(self, payload: Mapping[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2, allow_nan=False)
                handle.flush()
                os.fsync(handle.fileno())
            json.loads(Path(name).read_text(encoding="utf-8"))
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def save(self, definition: Mapping[str, Any]) -> dict[str, Any]:
        validate_strategy_definition(definition, require_steps=True)
        name = str(definition.get("name") or "").strip()
        plan_id = str(definition.get("id") or "").strip()
        if not 1 <= len(name) <= 40:
            raise StrategyPoolError("invalid_plan_name", "方案名称长度必须为 1—40 个字符")
        with self._locked():
            payload = self._read_unlocked()
            if any(str(item.get("name") or "").strip() == name and str(item.get("id")) != plan_id
                   for item in payload["plans"]):
                raise StrategyPoolError("plan_name_conflict", "方案名称已存在", status=409)
            previous = next((item for item in payload["plans"] if str(item.get("id")) == plan_id), None) if plan_id else None
            if plan_id and previous is None:
                raise StrategyPoolError("plan_not_found", "未找到要更新的方案", status=404)
            now = _now()
            plan = {
                "id": plan_id or str(uuid.uuid4()),
                "name": name,
                "scope": dict(definition.get("scope") or {}),
                "steps": list(definition.get("steps") or []),
                "created_at": previous["created_at"] if previous else now,
                "updated_at": now,
            }
            if previous:
                payload["plans"] = [plan if str(item.get("id")) == plan_id else item for item in payload["plans"]]
            else:
                payload["plans"].append(plan)
            payload["updated_at"] = now
            self._write(payload)
            return plan

    def delete(self, plan_id: str) -> dict[str, Any]:
        with self._locked():
            payload = self._read_unlocked()
            target = next((item for item in payload["plans"] if str(item.get("id")) == str(plan_id)), None)
            if target is None:
                raise StrategyPoolError("plan_not_found", "未找到要删除的方案", status=404)
            payload["plans"] = [item for item in payload["plans"] if str(item.get("id")) != str(plan_id)]
            payload["updated_at"] = _now()
            self._write(payload)
            return target


def _list_param(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return [str(value)] if value is not None and str(value).strip() else []


def _scope_params(scope: Mapping[str, Any], *, page: int = 1,
                  sort: str = "symbol", order: str = "asc") -> dict[str, list[str]]:
    return {
        "stock_scope": [str(scope.get("stock_scope") or "all")],
        "industry_l2_codes": [",".join(_list_param(scope.get("industry_l2_codes")))],
        "concept_codes": [",".join(_list_param(scope.get("concept_codes")))],
        "page": [str(page)],
        "page_size": ["50"],
        "sort": [sort],
        "order": [order],
    }


def _capability_index() -> dict[str, dict[str, Any]]:
    return {
        item["id"]: item
        for group in strategy_pool_capabilities()["groups"]
        for item in group["conditions"]
    }


def _finite_number(value: object, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise StrategyPoolError("invalid_strategy_pool", f"{label}必须是有限数值") from exc
    if not math.isfinite(number):
        raise StrategyPoolError("invalid_strategy_pool", f"{label}必须是有限数值")
    return number


def _step_params(step: Mapping[str, Any], *, page: int, sort: str, order: str = "asc") -> dict[str, list[str]]:
    params: dict[str, list[str]] = {
        "page": [str(page)], "page_size": ["50"], "sort": [sort], "order": [order],
    }
    conditions = step.get("conditions")
    if not isinstance(conditions, list) or not conditions:
        raise StrategyPoolError("invalid_strategy_pool", "每个步骤至少需要一个条件")
    if len(conditions) > 30:
        raise StrategyPoolError("invalid_strategy_pool", "每个步骤最多允许 30 个条件")
    catalog = _capability_index()
    seen: set[str] = set()
    for raw in conditions:
        if not isinstance(raw, Mapping):
            raise StrategyPoolError("invalid_strategy_pool", "当前步骤条件结构无效")
        field = str(raw.get("field") or "").strip()
        spec = catalog.get(field)
        if spec is None:
            raise StrategyPoolError("invalid_strategy_pool", f"不支持的筛选条件：{field or '空字段'}")
        if field in seen:
            raise StrategyPoolError("invalid_strategy_pool", f"同一步骤不能重复添加条件：{field}")
        seen.add(field)
        kind = str(spec["kind"])
        operator = str(raw.get("operator") or "").strip()
        if operator != kind:
            raise StrategyPoolError("invalid_strategy_pool", f"{field} 的操作符必须为 {kind}")
        for key, value in spec["fixed_params"].items():
            params[key] = [str(value)]
        for required in spec["requires"]:
            value = str(raw.get(required) or "").strip().upper()
            valid = (re.fullmatch(r"20\d{2}A", value) if required == "annual_period"
                     else re.fullmatch(r"20\d{2}(?:Q[1-4]|H1)", value))
            if not valid:
                raise StrategyPoolError("invalid_strategy_pool", f"{field} 必须指定有效的 {required}")
            params[required] = [value]
        if kind == "range":
            low_raw, high_raw = raw.get("min"), raw.get("max")
            if low_raw is None and high_raw is None:
                raise StrategyPoolError("invalid_strategy_pool", f"{field} 至少填写一个边界")
            low = _finite_number(low_raw, f"{field}下限") if low_raw is not None else None
            high = _finite_number(high_raw, f"{field}上限") if high_raw is not None else None
            if low is not None and high is not None and low > high:
                raise StrategyPoolError("invalid_strategy_pool", f"{field}下限不能大于上限")
            if low is not None and spec["min"] is not None and low < spec["min"]:
                raise StrategyPoolError("invalid_strategy_pool", f"{field}下限超出允许范围")
            if high is not None and spec["max"] is not None and high > spec["max"]:
                raise StrategyPoolError("invalid_strategy_pool", f"{field}上限超出允许范围")
            if low is not None:
                params[f"{field}_min"] = [str(raw["min"])]
            if high is not None:
                params[f"{field}_max"] = [str(raw["max"])]
        elif kind == "integer":
            value = _finite_number(raw.get("value"), field)
            if not value.is_integer() or (spec["min"] is not None and value < spec["min"]) or (spec["max"] is not None and value > spec["max"]):
                raise StrategyPoolError("invalid_strategy_pool", f"{field}整数值超出允许范围")
            params[field] = [str(int(value))]
        elif kind in {"select", "multi"}:
            values = [str(raw.get("value") or "")] if kind == "select" else _list_param(raw.get("values"))
            allowed = {str(item["value"]) for item in spec["options"]}
            if not values or any(not value or value not in allowed for value in values):
                raise StrategyPoolError("invalid_strategy_pool", f"{field}包含不支持的选项")
            params[field] = [",".join(values)] if kind == "multi" else values
        elif kind == "date":
            value = str(raw.get("value") or "").strip()
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError as exc:
                raise StrategyPoolError("invalid_strategy_pool", f"{field}必须是 YYYY-MM-DD") from exc
            params[field] = [value]
        elif kind == "compound":
            values = raw.get("values")
            if not isinstance(values, Mapping):
                raise StrategyPoolError("invalid_strategy_pool", f"{field}缺少复合参数")
            if field == "turnover_percentile_1y_first_cross":
                threshold = _finite_number(values.get("turnover_percentile_1y_cross_n"), "分位上穿N")
                lookback = _finite_number(values.get("turnover_percentile_1y_first_m"), "首次周期M")
                if not 0 <= threshold <= 100:
                    raise StrategyPoolError("invalid_strategy_pool", "分位上穿N必须在0到100之间")
                if not lookback.is_integer() or not 1 <= lookback <= 250:
                    raise StrategyPoolError("invalid_strategy_pool", "首次周期M必须是1到250的交易日整数")
            used = False
            for name in spec["params"]:
                value = values.get(name)
                if value is None or value == "" or value == []:
                    continue
                params[name] = [",".join(_list_param(value))]
                used = True
            if not used:
                raise StrategyPoolError("invalid_strategy_pool", f"{field}至少填写一个参数")
        else:
            raise StrategyPoolError("invalid_strategy_pool", f"{field}类型不受支持")
    return params


def validate_strategy_definition(definition: Mapping[str, Any], *, require_steps: bool) -> None:
    scope = definition.get("scope")
    if not isinstance(scope, Mapping):
        raise StrategyPoolError("invalid_strategy_pool", "初始股票范围结构无效")
    stock_scope = str(scope.get("stock_scope") or "all")
    if stock_scope not in {"all", "csi300", "main_board", "chinext", "star", "dual_creative"}:
        raise StrategyPoolError("invalid_strategy_pool", "初始大板块范围无效")
    for key in ("industry_l2_codes", "concept_codes"):
        values = scope.get(key, [])
        if not isinstance(values, list) or len(values) > 200 or any(not isinstance(value, str) or not value.strip() for value in values):
            raise StrategyPoolError("invalid_strategy_pool", f"{key}必须是有效字符串列表")
    steps = definition.get("steps")
    if not isinstance(steps, list):
        raise StrategyPoolError("invalid_strategy_pool", "步骤列表结构无效")
    if require_steps and not steps:
        raise StrategyPoolError("invalid_strategy_pool", "方案至少需要一个步骤")
    if len(steps) > 20:
        raise StrategyPoolError("invalid_strategy_pool", "策略池最多允许 20 个步骤")
    seen_ids: set[str] = set()
    for step in steps:
        if not isinstance(step, Mapping):
            raise StrategyPoolError("invalid_strategy_pool", "步骤结构无效")
        step_id = str(step.get("id") or "").strip()
        name = str(step.get("name") or "").strip()
        if not step_id or len(step_id) > 80 or step_id in seen_ids:
            raise StrategyPoolError("invalid_strategy_pool", "步骤ID为空、重复或过长")
        if not 1 <= len(name) <= 40:
            raise StrategyPoolError("invalid_strategy_pool", "步骤名称长度必须为 1—40 个字符")
        seen_ids.add(step_id)
        _step_params(step, page=1, sort="symbol")


def evaluate_strategy_pool(
    request: Mapping[str, Any],
    *,
    filterer: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if filterer is None:
        from app.stock_filter import filter_response
        filterer = filter_response
    validate_strategy_definition(request, require_steps=False)
    scope = request.get("scope")
    steps = request.get("steps")
    assert isinstance(scope, Mapping) and isinstance(steps, list)
    selected_step_id = str(request.get("selected_step_id") or "")
    try:
        page = int(request.get("page") or 1)
    except (TypeError, ValueError) as exc:
        raise StrategyPoolError("invalid_strategy_pool", "页码必须是正整数") from exc
    if page < 1:
        raise StrategyPoolError("invalid_strategy_pool", "页码必须是正整数")
    sort = str(request.get("sort") or "symbol")
    if sort not in {"symbol", "price", "mrs_score", "annual_total", "quarterly_total",
                    "price_percentile_5y", "total_market_cap", "turnover_percentile_1y", "up_down_volume_ratio_20",
                    "volume_ma50_ratio", "up_down_volume_ratio_50", "pe_ttm"}:
        raise StrategyPoolError("invalid_strategy_pool", "不支持的清单排序字段")
    order = str(request.get("direction") or "asc").lower()
    if order not in {"asc", "desc"}:
        raise StrategyPoolError("invalid_strategy_pool", "排序方向必须为 asc 或 desc")
    step_ids = {str(step.get("id") or "") for step in steps}
    if selected_step_id and selected_step_id != SCOPE_STEP_ID and selected_step_id not in step_ids:
        raise StrategyPoolError("invalid_strategy_pool", "选中的步骤不存在")

    scope_is_selected = selected_step_id == SCOPE_STEP_ID
    initial = filterer(
        _scope_params(scope, page=page if scope_is_selected else 1,
                      sort=sort if scope_is_selected else "symbol",
                      order=order if scope_is_selected else "asc"),
        candidate_keys=None, include_all_keys=True,
        strategy_semantics=True,
    )
    if not initial.get("ok"):
        return initial
    candidate_keys = {tuple(item) for item in initial.get("_matched_keys") or []}
    step_results: list[dict[str, Any]] = []
    selected_result: dict[str, Any] | None = initial if scope_is_selected else None
    for step in steps:
        input_count = len(candidate_keys)
        is_selected = str(step.get("id") or "") == selected_step_id
        result = filterer(
            _step_params(step, page=page if is_selected else 1, sort=sort, order=order),
            candidate_keys=candidate_keys,
            include_all_keys=True,
            strategy_semantics=True,
        )
        if not result.get("ok"):
            return result
        candidate_keys = {tuple(item) for item in result.get("_matched_keys") or []}
        step_results.append({
            "id": str(step.get("id") or ""),
            "input_count": input_count,
            "matched_count": len(candidate_keys),
            "excluded_count": input_count - len(candidate_keys),
            "excluded_missing_count": int(result.get("excluded_missing") or 0),
        })
        if is_selected:
            selected_result = result
    selected_result = selected_result or initial
    if sort in {"annual_total", "quarterly_total"} and int(selected_result.get("total_matched") or 0) > 0:
        models = selected_result.get("financial_model_distribution") or {}
        period_key = "annual_period_distribution" if sort == "annual_total" else "quarterly_period_distribution"
        periods = selected_result.get(period_key) or {}
        if len(models) != 1 or len(periods) != 1 or "pending" in periods:
            raise StrategyPoolError(
                "incomparable_financial_sort",
                "财务分仅允许在同一模型、同一报告期的候选池内排序",
            )
    data_as_of = selected_result.get("data_as_of") or initial.get("data_as_of")
    rows = [
        {**row, "price_date": data_as_of, "price_basis": "raw_unadjusted_close"}
        for row in (selected_result.get("rows") or [])
    ]
    return {
        "ok": True,
        "schema_version": "strategy-pool-evaluate-v1",
        "data_as_of": data_as_of,
        "source_dates": {"screening": data_as_of, "price": data_as_of},
        "initial_scope": {
            "input_count": initial.get("universe_total", initial.get("total_universe", len(candidate_keys))),
            "matched_count": len({tuple(item) for item in initial.get("_matched_keys") or []}),
        },
        "steps": step_results,
        "selected_step_id": selected_step_id,
        "page": page,
        "page_size": 50,
        "total_pages": selected_result.get("total_pages", 1),
        "total_matched": selected_result.get("total_matched", len(candidate_keys)),
        "sort": sort,
        "direction": order,
        "list_meta": {
            "financial_model_distribution": selected_result.get("financial_model_distribution") or {},
            "annual_period_distribution": selected_result.get("annual_period_distribution") or {},
            "quarterly_period_distribution": selected_result.get("quarterly_period_distribution") or {},
        },
        "rows": rows,
    }
