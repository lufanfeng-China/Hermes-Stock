"""Auditable internal all-A daily equal-weight index and regime states."""
from __future__ import annotations

from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

SCHEMA = "all-a-equal-weight-index-v2"
PRICE_BASIS = "tdx_export_qfq"
METHOD = "all_a_daily_equal_weight_rps_eligible_universe"
FINAL = Path(__file__).resolve().parent.parent / "data" / "derived" / "datasets" / "final"
CURRENT_SNAPSHOT = FINAL / "all_a_equal_weight_index_current.json"
SCOPE_LABELS = {
    "all": "全A",
    "main": "沪深主板",
    "chinext": "创业板",
    "star": "科创板",
    "bse": "北交所",
}
SCOPE_MINIMUMS = {"all": 1000, "main": 500, "chinext": 200, "star": 100, "bse": 30}
SCOPE_COVERAGE_MINIMUMS = {"all": 90.0, "main": 90.0, "chinext": 85.0, "star": 80.0, "bse": 70.0}


def classify_board_scope(market: object, symbol: object) -> str | None:
    """Return one mutually-exclusive A-share board for an exchange/symbol pair."""
    market_text = str(market).strip().lower()
    symbol_text = str(symbol).strip().zfill(6)
    if market_text == "bj" and symbol_text.startswith("92"):
        return "bse"
    if market_text == "sh":
        if symbol_text.startswith(("688", "689")):
            return "star"
        if symbol_text.startswith(("600", "601", "603", "605")):
            return "main"
    if market_text == "sz":
        if symbol_text.startswith("30"):
            return "chinext"
        if symbol_text.startswith(("000", "001", "002", "003")):
            return "main"
    return None


def _finite(value: object) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def classify_trend(index_value: object, ma20: object, ma60: object,
                   ma20_5d_ago: object, ma60_5d_ago: object) -> tuple[str, str]:
    values = [_finite(value) for value in (index_value, ma20, ma60, ma20_5d_ago, ma60_5d_ago)]
    if any(value is None for value in values):
        return "unavailable", "数据不足"
    index, short, long, short_old, long_old = values
    if index > short > long and short > short_old and long > long_old:
        return "strong_bull", "强势多头"
    if index < short < long and short < short_old and long < long_old:
        return "bear", "空头"
    if index > long and short > short_old:
        return "bull_bias", "偏多"
    if index < long and short < short_old:
        return "bear_bias", "偏空"
    return "range", "震荡"


def classify_regime(*, index_value: object, ma20: object, ma60: object,
                    ma60_5d_ago: object, return_60_pct: object,
                    above_ma60_ratio: object) -> dict[str, Any]:
    values = [_finite(value) for value in (index_value, ma20, ma60, ma60_5d_ago,
                                            return_60_pct, above_ma60_ratio)]
    if any(value is None for value in values):
        return {"score": None, "state": "unavailable", "label": "数据不足", "evidence": []}
    index, short, long, long_old, return_60, breadth = values
    checks = [
        ("指数高于MA60", index > long),
        ("MA20高于MA60", short > long),
        ("MA60五日斜率上升", long > long_old),
        ("60日收益为正", return_60 > 0),
        ("站上MA60股票超过50%", breadth > 50),
    ]
    score = sum(1 if passed else -1 for _, passed in checks)
    if score >= 4:
        state, label = "bull", "牛市环境"
    elif score >= 2:
        state, label = "bull_bias", "偏牛环境"
    elif score <= -4:
        state, label = "bear", "熊市环境"
    elif score <= -2:
        state, label = "bear_bias", "偏熊环境"
    else:
        state, label = "range", "震荡环境"
    return {"score": score, "state": state, "label": label,
            "evidence": [{"label": label_text, "passed": passed} for label_text, passed in checks]}


def summarize_history(history: list[dict[str, Any]]) -> dict[str, Any]:
    if not history:
        return {}
    frame = pd.DataFrame(history).copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame["index_value"] = pd.to_numeric(frame["index_value"], errors="coerce")
    frame = frame.dropna(subset=["date", "index_value"]).sort_values("date")
    if frame.empty:
        return {}
    latest = frame.iloc[-1]
    year = int(latest["date"].year)
    ytd = frame[frame["date"].dt.year == year].copy()
    previous = frame[frame["date"].dt.year < year]
    previous_close = float(previous.iloc[-1]["index_value"]) if len(previous) else None
    ytd_return = ((float(latest["index_value"]) / previous_close - 1) * 100
                  if previous_close and previous_close > 0 else None)
    ytd_path = pd.concat([previous.tail(1), ytd]) if len(previous) else ytd
    running_peak = ytd_path["index_value"].cummax()
    drawdowns = ytd_path["index_value"] / running_peak - 1
    trough_position = drawdowns.idxmin()
    peak_position = ytd_path.loc[:trough_position, "index_value"].idxmax()
    current_peak = float(running_peak.iloc[-1])

    def trailing_return(days: int) -> float | None:
        if len(frame) <= days:
            return None
        start = float(frame.iloc[-days - 1]["index_value"])
        return round((float(latest["index_value"]) / start - 1) * 100, 4) if start > 0 else None

    eligible_count = int(latest.get("eligible_stock_count") or 0)
    candidate_count = int(latest.get("candidate_stock_count") or 0)
    return {
        "as_of_date": latest["date"].strftime("%Y-%m-%d"),
        "index_value": round(float(latest["index_value"]), 4),
        "daily_return_pct": _finite(latest.get("daily_return_pct")),
        "return_20_pct": trailing_return(20),
        "return_60_pct": trailing_return(60),
        "ytd_return_pct": round(ytd_return, 4) if ytd_return is not None else None,
        "ytd_max_drawdown_pct": round(float(drawdowns.loc[trough_position]) * 100, 4),
        "ytd_drawdown_peak_date": frame.loc[peak_position, "date"].strftime("%Y-%m-%d"),
        "ytd_drawdown_trough_date": frame.loc[trough_position, "date"].strftime("%Y-%m-%d"),
        "current_drawdown_pct": round((float(latest["index_value"]) / current_peak - 1) * 100, 4),
        "trend_state": latest.get("trend_state"), "trend_label": latest.get("trend_label"),
        "regime_score": _finite(latest.get("regime_score")),
        "regime_state": latest.get("regime_state"), "regime_label": latest.get("regime_label"),
        "eligible_stock_count": eligible_count,
        "candidate_stock_count": candidate_count,
        "history_excluded_stock_count": max(0, candidate_count - eligible_count),
        "coverage_ratio": _finite(latest.get("coverage_ratio")),
        "above_ma20_ratio": _finite(latest.get("above_ma20_ratio")),
        "above_ma60_ratio": _finite(latest.get("above_ma60_ratio")),
    }


def _build_scope_index(frame: pd.DataFrame, *, base_year: int,
                       minimum_history: int, min_eligible_universe: int,
                       min_latest_coverage_pct: float,
                       min_latest_relative_universe: float) -> dict[str, Any]:
    required = {"date", "market", "symbol", "close"}
    if missing := required.difference(frame.columns):
        raise ValueError(f"missing columns: {sorted(missing)}")
    bars = frame.loc[:, ["date", "market", "symbol", "close"]].copy()
    bars["date"] = pd.to_datetime(bars["date"], errors="coerce")
    bars["market"] = bars["market"].astype(str).str.lower()
    bars["symbol"] = bars["symbol"].astype(str).str.zfill(6)
    bars["close"] = pd.to_numeric(bars["close"], errors="coerce")
    bars = bars.dropna(subset=["date", "close"])
    bars = bars[bars["close"] > 0].sort_values(["market", "symbol", "date"], kind="stable")
    if bars.empty:
        raise ValueError("no valid QFQ daily bars")
    bars["key"] = bars["market"] + ":" + bars["symbol"]
    grouped = bars.groupby("key", sort=False)["close"]
    bars["position"] = grouped.cumcount()
    bars["prior_n"] = grouped.shift(minimum_history)
    bars["daily_return"] = grouped.pct_change(fill_method=None)
    bars["stock_ma20"] = grouped.rolling(20, min_periods=20).mean().reset_index(level=0, drop=True)
    bars["stock_ma60"] = grouped.rolling(60, min_periods=60).mean().reset_index(level=0, drop=True)
    bars["eligible"] = (bars["position"] >= minimum_history) & bars["prior_n"].gt(0) & bars["daily_return"].notna()
    candidate_counts = bars[bars["daily_return"].notna()].groupby("date")["key"].nunique()
    eligible = bars[bars["eligible"]].copy()
    counts = eligible.groupby("date")["key"].nunique()
    eligible = eligible[eligible["date"].map(counts).ge(1)]
    daily = eligible.groupby("date", sort=True).agg(
        daily_return=("daily_return", "mean"),
        eligible_stock_count=("key", "nunique"),
        above_ma20_count=("close", lambda values: 0),
    )
    # Boolean breadth is aggregated separately to avoid mixing source columns in agg.
    eligible["above_ma20"] = eligible["close"] > eligible["stock_ma20"]
    eligible["above_ma60"] = eligible["close"] > eligible["stock_ma60"]
    breadth = eligible.groupby("date").agg(above_ma20_count=("above_ma20", "sum"),
                                            above_ma60_count=("above_ma60", "sum"))
    daily[["above_ma20_count", "above_ma60_count"]] = breadth
    daily["above_ma20_ratio"] = daily["above_ma20_count"] / daily["eligible_stock_count"] * 100
    daily["above_ma60_ratio"] = daily["above_ma60_count"] / daily["eligible_stock_count"] * 100
    daily["candidate_stock_count"] = daily.index.map(candidate_counts).astype(int)
    daily["coverage_ratio"] = daily["eligible_stock_count"] / daily["candidate_stock_count"] * 100
    latest = daily.iloc[-1]
    prior_counts = daily["eligible_stock_count"].iloc[-21:-1]
    prior_median = float(prior_counts.median()) if len(prior_counts) else float(latest["eligible_stock_count"])
    latest_count = int(latest["eligible_stock_count"])
    latest_coverage = float(latest["coverage_ratio"])
    relative_count = latest_count / prior_median if prior_median > 0 else 0.0
    if (latest_count < min_eligible_universe or
            latest_coverage < min_latest_coverage_pct or
            relative_count < min_latest_relative_universe):
        raise ValueError(
            "latest trading day coverage is incomplete: "
            f"eligible={latest_count}, coverage={latest_coverage:.2f}%, "
            f"relative_to_prior20_median={relative_count:.3f}"
        )
    daily = daily[daily.index >= pd.Timestamp(f"{base_year}-01-01")].copy()
    if daily.empty:
        raise ValueError(f"no eligible benchmark date in {base_year} or later")
    base_date = daily.index[0]
    growth = (1 + daily["daily_return"]).cumprod()
    daily["index_value"] = 1000.0 * growth / float(growth.iloc[0])
    daily["ma20"] = daily["index_value"].rolling(20, min_periods=20).mean()
    daily["ma60"] = daily["index_value"].rolling(60, min_periods=60).mean()
    daily["return_60_pct"] = (daily["index_value"] / daily["index_value"].shift(60) - 1) * 100
    daily["drawdown_pct"] = (daily["index_value"] / daily["index_value"].cummax() - 1) * 100
    history = []
    for position, (day, row) in enumerate(daily.iterrows()):
        ma20_old = daily["ma20"].iloc[position - 5] if position >= 5 else None
        ma60_old = daily["ma60"].iloc[position - 5] if position >= 5 else None
        trend_state, trend_label = classify_trend(row["index_value"], row["ma20"], row["ma60"], ma20_old, ma60_old)
        regime = classify_regime(index_value=row["index_value"], ma20=row["ma20"], ma60=row["ma60"],
                                 ma60_5d_ago=ma60_old, return_60_pct=row["return_60_pct"],
                                 above_ma60_ratio=row["above_ma60_ratio"])
        history.append({
            "date": day.strftime("%Y-%m-%d"), "index_value": round(float(row["index_value"]), 4),
            "daily_return_pct": round(float(row["daily_return"]) * 100, 6),
            "ma20": round(float(row["ma20"]), 4) if pd.notna(row["ma20"]) else None,
            "ma60": round(float(row["ma60"]), 4) if pd.notna(row["ma60"]) else None,
            "return_60_pct": round(float(row["return_60_pct"]), 4) if pd.notna(row["return_60_pct"]) else None,
            "drawdown_pct": round(float(row["drawdown_pct"]), 4),
            "eligible_stock_count": int(row["eligible_stock_count"]),
            "candidate_stock_count": int(row["candidate_stock_count"]),
            "coverage_ratio": round(float(row["coverage_ratio"]), 2),
            "above_ma20_count": int(row["above_ma20_count"]), "above_ma20_ratio": round(float(row["above_ma20_ratio"]), 2),
            "above_ma60_count": int(row["above_ma60_count"]), "above_ma60_ratio": round(float(row["above_ma60_ratio"]), 2),
            "trend_state": trend_state, "trend_label": trend_label,
            "regime_score": regime["score"], "regime_state": regime["state"],
            "regime_label": regime["label"], "regime_evidence": regime["evidence"],
        })
    summary = summarize_history(history)
    return {"as_of_date": history[-1]["date"],
            "price_basis": PRICE_BASIS, "benchmark_method": METHOD,
            "base_date": base_date.strftime("%Y-%m-%d"), "base_value": 1000.0,
            "summary": summary, "history": history}


def build_all_a_equal_weight_index(frame: pd.DataFrame, *, base_year: int = 2020,
                                   minimum_history: int = 250,
                                   min_eligible_universe: int = 1000,
                                   min_latest_coverage_pct: float = 90.0,
                                   min_latest_relative_universe: float = 0.8) -> dict[str, Any]:
    """Build the preserved all-A series plus four independently audited board series."""
    required = {"date", "market", "symbol", "close"}
    if missing := required.difference(frame.columns):
        raise ValueError(f"missing columns: {sorted(missing)}")
    source = frame.copy()
    source["market"] = source["market"].astype(str).str.lower()
    source["symbol"] = source["symbol"].astype(str).str.zfill(6)
    source["board_scope"] = [
        classify_board_scope(market, symbol)
        for market, symbol in zip(source["market"], source["symbol"])
    ]
    source = source[source["board_scope"].notna()].copy()
    if source.empty:
        raise ValueError("no valid A-share board rows")

    scopes: dict[str, dict[str, Any]] = {}
    for scope, label in SCOPE_LABELS.items():
        scope_frame = source if scope == "all" else source[source["board_scope"] == scope]
        if scope_frame.empty:
            scopes[scope] = {
                "scope": scope, "scope_label": label, "available": False,
                "error": {"code": "scope_unavailable", "message": f"{label}没有可用日线"},
            }
            continue
        minimum = min(min_eligible_universe, SCOPE_MINIMUMS[scope])
        coverage_minimum = min(min_latest_coverage_pct, SCOPE_COVERAGE_MINIMUMS[scope])
        built = _build_scope_index(
            scope_frame, base_year=base_year, minimum_history=minimum_history,
            min_eligible_universe=minimum,
            min_latest_coverage_pct=coverage_minimum,
            min_latest_relative_universe=min_latest_relative_universe,
        )
        built.update({"scope": scope, "scope_label": label, "available": True})
        scopes[scope] = built

    all_scope = scopes["all"]
    if not all_scope.get("available"):
        raise ValueError("all-A scope is unavailable")
    return {
        "schema_version": SCHEMA,
        **{key: value for key, value in all_scope.items() if key not in {"scope", "scope_label", "available"}},
        "scope_order": list(SCOPE_LABELS),
        "scopes": scopes,
    }


def _fingerprint() -> tuple[Any, ...]:
    try:
        stat = CURRENT_SNAPSHOT.stat()
        return stat.st_ino, stat.st_mtime_ns, stat.st_size
    except OSError:
        return None, None, None


@lru_cache(maxsize=1)
def _load_for_fingerprint(fingerprint: tuple[Any, ...]) -> dict[str, Any]:
    try:
        payload = json.loads(CURRENT_SNAPSHOT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA:
        return {}
    history = payload.get("history")
    summary = payload.get("summary")
    scopes = payload.get("scopes")
    required_row = {"date", "index_value", "daily_return_pct", "eligible_stock_count",
                    "trend_state", "regime_state"}
    if (not isinstance(history, list) or not history or
            not isinstance(summary, dict) or
            not isinstance(scopes, dict) or list(scopes) != list(SCOPE_LABELS) or
            not all(isinstance(row, dict) and required_row.issubset(row) for row in history)):
        return {}
    for scope, label in SCOPE_LABELS.items():
        item = scopes.get(scope)
        if not isinstance(item, dict) or item.get("scope") != scope or item.get("scope_label") != label:
            return {}
        if item.get("available"):
            scope_history = item.get("history")
            scope_summary = item.get("summary")
            if (not isinstance(scope_history, list) or not scope_history or
                    not isinstance(scope_summary, dict) or
                    not all(isinstance(row, dict) and required_row.issubset(row) for row in scope_history) or
                    item.get("as_of_date") != scope_history[-1].get("date") or
                    scope_summary.get("as_of_date") != item.get("as_of_date")):
                return {}
    as_of_date = payload.get("as_of_date")
    if (not isinstance(as_of_date, str) or history[-1].get("date") != as_of_date or
            summary.get("as_of_date") != as_of_date or _finite(summary.get("index_value")) is None):
        return {}
    return payload


def load_current_snapshot() -> dict[str, Any]:
    return _load_for_fingerprint(_fingerprint())


def index_response(window: str = "250", scope: str = "all", as_of_date: str = "") -> dict[str, Any]:
    if scope not in SCOPE_LABELS:
        return {"ok": False, "error": {"code": "invalid_scope", "message": "scope必须是all、main、chinext、star或bse"}}
    payload = load_current_snapshot()
    if not payload:
        return {"ok": False, "error": {"code": "all_a_equal_weight_unavailable", "message": "全A等权指数快照尚未生成"}}
    selected = (payload.get("scopes") or {}).get(scope) or {}
    if not selected.get("available"):
        return {"ok": False, "error": selected.get("error") or {"code": "scope_unavailable", "message": f"{SCOPE_LABELS[scope]}指数不可用"}}
    history = list(selected.get("history") or [])
    if as_of_date:
        history = [row for row in history if str(row.get("date") or "") <= as_of_date]
        if not history:
            return {"ok": False, "error": {"code": "invalid_as_of_date", "message": "as_of_date早于该范围首个可用交易日"}}
    selected_summary = summarize_history(history)
    if window != "all":
        try:
            days = int(window)
        except (TypeError, ValueError):
            return {"ok": False, "error": {"code": "invalid_window", "message": "window必须是20、60、120、250或all"}}
        if days not in {20, 60, 120, 250}:
            return {"ok": False, "error": {"code": "invalid_window", "message": "window必须是20、60、120、250或all"}}
        history = history[-days:]
    scope_summaries = {}
    for key, item in payload["scopes"].items():
        summary = item.get("summary") or {}
        if item.get("available") and as_of_date:
            scope_history = [
                row for row in (item.get("history") or [])
                if str(row.get("date") or "") <= as_of_date
            ]
            summary = summarize_history(scope_history) if scope_history else {}
        scope_summaries[key] = {
            "scope": key,
            "scope_label": item.get("scope_label"),
            "available": bool(item.get("available") and summary),
            **summary,
        }
    return {
        "ok": True,
        "schema_version": payload["schema_version"],
        **{key: value for key, value in selected.items() if key not in {"history", "available", "summary", "as_of_date"}},
        "as_of_date": selected_summary["as_of_date"],
        "summary": selected_summary,
        "scope_order": payload["scope_order"],
        "scope_summaries": scope_summaries,
        "history": history,
    }
