"""Compact, per-symbol QFQ metrics used by the all-market stock filter."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import struct
from typing import Any, Callable

import pandas as pd
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BASIC_MARKET_FIELDS = (
    "volume_ratio_5", "volume_ma50_ratio", "volume_current", "volume_ma50",
    "volume_ma50_ratio_status", "volume_ma50_ratio_window",
    "volume_ma50_ratio_includes_current", "volume_ma50_ratio_basis",
    "ma5", "ma10", "ma20", "ma5_distance_pct", "ma10_distance_pct", "ma20_distance_pct",
)
UP_DOWN_VOLUME_RATIO_FIELDS = (
    "up_down_volume_ratio_20", "up_volume_sum_22_raw", "down_volume_sum_22_raw",
    "up_volume_max_removed_22", "down_volume_max_removed_22",
    "up_volume_sum_22_trimmed", "down_volume_sum_22_trimmed",
    "up_days_22", "down_days_22", "flat_days_22",
    "up_down_volume_ratio_20_status", "up_down_volume_ratio_20_window",
    "up_down_volume_ratio_20_trim_count_per_side",
    "up_down_volume_ratio_20_price_basis", "up_down_volume_ratio_20_flat_policy",
    "up_down_volume_ratio_50", "up_volume_sum_50", "down_volume_sum_50",
    "up_days_50", "down_days_50", "flat_days_50",
    "up_down_volume_ratio_50_status", "up_down_volume_ratio_50_window",
    "up_down_volume_ratio_50_price_basis", "up_down_volume_ratio_50_flat_policy",
)

MA_ALIGNMENT_GROUPS = ((5, 10, 20), (10, 20, 30), (10, 30, 60), (20, 60, 120))
GOLDEN_CROSS_PAIRS = (("5/10", 5, 10), ("10/20", 10, 20), ("20/60", 20, 60))

def _golden_cross_metrics(closes: list[float]) -> dict[str, str]:
    """Only same-day QFQ crossings; no lookback or stale technical-eval fields."""
    crosses = []
    for code, fast, slow in GOLDEN_CROSS_PAIRS:
        if len(closes) < slow + 1:
            continue
        fast_now = sum(closes[-fast:]) / fast
        slow_now = sum(closes[-slow:]) / slow
        fast_prev = sum(closes[-fast-1:-1]) / fast
        slow_prev = sum(closes[-slow-1:-1]) / slow
        if fast_prev <= slow_prev and fast_now > slow_now:
            crosses.append(code)
    return {"golden_cross": ",".join(crosses)}

def _macd_cross_metrics(closes: list[float]) -> dict[str, Any]:
    """TDX-style EMA(12,26,9) crossing on the last valid QFQ trading bar."""
    result: dict[str, Any] = {"macd_cross": "", "macd_cross_label": "",
                              "macd_cross_dif": None, "macd_cross_dea": None,
                              "macd_cross_prev_dif": None, "macd_cross_prev_dea": None}
    if len(closes) < 35:
        return result
    ema12 = ema26 = float(closes[0])
    dea = 0.0
    dif = 0.0
    prev_dif = prev_dea = 0.0
    for i, close in enumerate(closes[1:], 1):
        if i == len(closes) - 1:
            prev_dif, prev_dea = dif, dea
        ema12 = ema12 * 11 / 13 + float(close) * 2 / 13
        ema26 = ema26 * 25 / 27 + float(close) * 2 / 27
        dif = ema12 - ema26
        dea = dea * 8 / 10 + dif * 2 / 10
    result.update(macd_cross_dif=round(dif, 6), macd_cross_dea=round(dea, 6),
                  macd_cross_prev_dif=round(prev_dif, 6), macd_cross_prev_dea=round(prev_dea, 6))
    if prev_dif <= prev_dea and dif > dea:
        if dif > 0 and dea > 0:
            result.update(macd_cross="zero_above", macd_cross_label="零轴上金叉")
        elif dif < 0 and dea < 0:
            result.update(macd_cross="zero_below", macd_cross_label="零轴下金叉")
    return result


def _ma_alignment_metrics(closes: list[float]) -> dict[str, Any]:
    """Strict MA order plus its current consecutive valid-QFQ trading-day run."""
    averages = {days: sum(closes[-days:]) / days if len(closes) >= days else None
                for days in (5, 10, 20, 30, 60, 120)}
    def ordered(a: int, b: int, c: int) -> bool:
        fast, middle, slow = averages[a], averages[b], averages[c]
        return (fast is not None and middle is not None and slow is not None
                and fast > middle > slow)
    alignments = [f"{a}/{b}/{c}" for a, b, c in MA_ALIGNMENT_GROUPS if ordered(a, b, c)]
    prefix = [0.0]
    for close in closes:
        prefix.append(prefix[-1] + float(close))
    durations: dict[str, int] = {}
    for fast, middle, slow in MA_ALIGNMENT_GROUPS:
        key = f"{fast}/{middle}/{slow}"
        duration = 0
        for end in range(len(closes), slow - 1, -1):
            ma_fast = (prefix[end] - prefix[end-fast]) / fast
            ma_middle = (prefix[end] - prefix[end-middle]) / middle
            ma_slow = (prefix[end] - prefix[end-slow]) / slow
            if not ma_fast > ma_middle > ma_slow:
                break
            duration += 1
        durations[key] = duration
    return {
        "ma_alignment": alignments,
        "ma_alignment_duration": durations,
        "ma_alignment_ma": {str(days): round(value, 4) if value is not None else None
                            for days, value in averages.items()},
    }


def _basic_market_metrics(group: pd.DataFrame) -> dict[str, Any]:
    """Use valid QFQ trading bars; exclude today's volume from its five-bar baseline."""
    bars = group[["open", "close", "volume"]].apply(pd.to_numeric, errors="coerce")
    bars = bars.loc[(bars["open"] > 0) & (bars["close"] > 0) & (bars["volume"] > 0)
                    & np.isfinite(bars).all(axis=1)]
    result: dict[str, Any] = dict.fromkeys(BASIC_MARKET_FIELDS)
    result.update({
        "volume_ma50_ratio_status": "insufficient_history",
        "volume_ma50_ratio_window": 50,
        "volume_ma50_ratio_includes_current": True,
        "volume_ma50_ratio_basis": "tdx_export_qfq_valid_volume",
    })
    closes, volumes = bars["close"].tolist(), bars["volume"].tolist()
    if len(volumes) >= 6:
        baseline = sum(volumes[-6:-1]) / 5
        if baseline > 0:
            result["volume_ratio_5"] = round(volumes[-1] / baseline, 4)
    if len(volumes) >= 50:
        current_volume = float(volumes[-1])
        volume_ma50 = sum(float(value) for value in volumes[-50:]) / 50
        result["volume_current"] = round(current_volume, 4)
        result["volume_ma50"] = round(volume_ma50, 4)
        if volume_ma50 > 0:
            result["volume_ma50_ratio"] = round(current_volume / volume_ma50, 4)
            result["volume_ma50_ratio_status"] = "ok"
    for days in (5, 10, 20):
        if len(closes) >= days:
            ma = sum(closes[-days:]) / days
            if ma > 0:
                result[f"ma{days}"] = round(ma, 4)
                result[f"ma{days}_distance_pct"] = round((closes[-1] / ma - 1) * 100, 4)
    return result


def _up_down_volume_ratio_50_metrics(group: pd.DataFrame) -> dict[str, Any]:
    """Volume on 50 up sessions divided by volume on 50 down sessions.

    Up/down is close versus the previous valid QFQ close.  Flat-session volume
    is excluded; 51 valid bars are required to classify 50 sessions.
    """
    result: dict[str, Any] = {
        "up_down_volume_ratio_50": None,
        "up_volume_sum_50": None,
        "down_volume_sum_50": None,
        "up_days_50": None,
        "down_days_50": None,
        "flat_days_50": None,
        "up_down_volume_ratio_50_status": "insufficient_history",
        "up_down_volume_ratio_50_window": 50,
        "up_down_volume_ratio_50_price_basis": "tdx_export_qfq",
        "up_down_volume_ratio_50_flat_policy": "excluded",
    }
    bars = group[["close", "volume"]].apply(pd.to_numeric, errors="coerce")
    bars = bars.loc[(bars["close"] > 0) & (bars["volume"] > 0)
                    & np.isfinite(bars).all(axis=1)]
    if len(bars) < 51:
        return result
    window = bars.tail(51)
    previous = window["close"].to_numpy()[:-1]
    current = window["close"].to_numpy()[1:]
    volumes = window["volume"].to_numpy()[1:]
    up_mask, down_mask = current > previous, current < previous
    up_volume = float(volumes[up_mask].sum())
    down_volume = float(volumes[down_mask].sum())
    result.update({
        "up_volume_sum_50": round(up_volume, 4),
        "down_volume_sum_50": round(down_volume, 4),
        "up_days_50": int(up_mask.sum()),
        "down_days_50": int(down_mask.sum()),
        "flat_days_50": int((current == previous).sum()),
    })
    if down_volume <= 0:
        result["up_down_volume_ratio_50_status"] = "no_down_volume"
        return result
    result["up_down_volume_ratio_50"] = round(up_volume / down_volume, 4)
    result["up_down_volume_ratio_50_status"] = "ok"
    return result


def _trimmed_up_down_volume_ratio_20_metrics(group: pd.DataFrame) -> dict[str, Any]:
    """Compute a 22-session up/down volume ratio after trimming one max each.

    Twenty-two classified sessions require 23 valid QFQ close/volume bars.
    Flat-session volume is excluded.  Exactly one largest up-session volume and
    one largest down-session volume are subtracted, including when maxima tie.
    """
    result: dict[str, Any] = {
        "up_down_volume_ratio_20": None,
        "up_volume_sum_22_raw": None,
        "down_volume_sum_22_raw": None,
        "up_volume_max_removed_22": None,
        "down_volume_max_removed_22": None,
        "up_volume_sum_22_trimmed": None,
        "down_volume_sum_22_trimmed": None,
        "up_days_22": None,
        "down_days_22": None,
        "flat_days_22": None,
        "up_down_volume_ratio_20_status": "insufficient_history",
        "up_down_volume_ratio_20_window": 22,
        "up_down_volume_ratio_20_trim_count_per_side": 1,
        "up_down_volume_ratio_20_price_basis": "tdx_export_qfq",
        "up_down_volume_ratio_20_flat_policy": "excluded",
    }
    bars = group[["close", "volume"]].apply(pd.to_numeric, errors="coerce")
    bars = bars.loc[(bars["close"] > 0) & (bars["volume"] > 0)
                    & np.isfinite(bars).all(axis=1)]
    if len(bars) < 23:
        return result
    window = bars.tail(23)
    previous = window["close"].to_numpy()[:-1]
    current = window["close"].to_numpy()[1:]
    volumes = window["volume"].to_numpy()[1:]
    up_volumes = volumes[current > previous]
    down_volumes = volumes[current < previous]
    result.update({
        "up_volume_sum_22_raw": round(float(up_volumes.sum()), 4),
        "down_volume_sum_22_raw": round(float(down_volumes.sum()), 4),
        "up_days_22": int(len(up_volumes)),
        "down_days_22": int(len(down_volumes)),
        "flat_days_22": int((current == previous).sum()),
    })
    if len(up_volumes) < 2:
        result["up_down_volume_ratio_20_status"] = "insufficient_up_days"
        return result
    if len(down_volumes) < 2:
        result["up_down_volume_ratio_20_status"] = "insufficient_down_days"
        return result
    up_max = float(up_volumes.max())
    down_max = float(down_volumes.max())
    up_trimmed = float(up_volumes.sum()) - up_max
    down_trimmed = float(down_volumes.sum()) - down_max
    result.update({
        "up_volume_max_removed_22": round(up_max, 4),
        "down_volume_max_removed_22": round(down_max, 4),
        "up_volume_sum_22_trimmed": round(up_trimmed, 4),
        "down_volume_sum_22_trimmed": round(down_trimmed, 4),
    })
    if down_trimmed <= 0:
        result["up_down_volume_ratio_20_status"] = "zero_trimmed_down_volume"
        return result
    result["up_down_volume_ratio_20"] = round(up_trimmed / down_trimmed, 4)
    result["up_down_volume_ratio_20_status"] = "ok"
    return result


def _num(value: Any) -> float | None:
    try:
        value = float(value)
        return value if value == value else None
    except (TypeError, ValueError):
        return None


def classify_timeframe_trend(closes: list[float]) -> str | None:
    values = [float(value) for value in closes if _num(value) is not None]
    if len(values) < 20:
        return None
    series = pd.Series(values, dtype=float)
    fast, middle, slow = (series.rolling(window).mean().iloc[-1] for window in (5, 10, 20))
    latest = values[-1]
    if latest > fast > middle > slow:
        return "strong_bullish"
    if latest > fast > middle:
        return "bullish"
    if latest < fast < middle:
        return "bearish"
    return "neutral"


def _trend_label(value: str | None) -> str | None:
    return {"strong_bullish": "强多头", "bullish": "多头", "recovering": "修复中", "neutral": "震荡", "bearish": "空头", "strong_bearish": "强空头"}.get(value or "")


def _daily_trend(closes: list[float]) -> str | None:
    """Match the technical-evaluation daily MA20/50/120/250 trend gate."""
    values = pd.Series([float(value) for value in closes if _num(value) is not None], dtype=float)
    if len(values) < 60:
        return None
    ma20, ma50 = values.rolling(20).mean(), values.rolling(50).mean()
    ma120 = values.rolling(120).mean() if len(values) >= 120 else None
    ma250 = values.rolling(250).mean() if len(values) >= 250 else None
    last20, last50, close = float(ma20.iloc[-1]), float(ma50.iloc[-1]), float(values.iloc[-1])
    slope20 = (last20 / float(ma20.iloc[-6]) - 1.0) if float(ma20.iloc[-6]) else 0.0
    slope50 = (last50 / float(ma50.iloc[-11]) - 1.0) if float(ma50.iloc[-11]) else 0.0
    last120 = float(ma120.iloc[-1]) if ma120 is not None else None
    last250 = float(ma250.iloc[-1]) if ma250 is not None else None
    if last250 is not None and last120 is not None and last20 > last50 > last120 > last250 and close > last20 and slope20 > 0 and slope50 > 0:
        return "strong_bullish"
    if last120 is not None and last20 > last50 > last120 and close > last20 and slope20 > 0:
        return "bullish"
    if last20 > last50 and close > last20:
        threshold = 0.01 if last20 < 5 else (0.005 if last20 <= 20 else 0.003)
        if slope20 >= threshold:
            return "recovering"
    if last250 is not None and last120 is not None and last20 < last50 < last120 < last250 and close < last20 and slope20 < 0:
        return "strong_bearish"
    if last120 is not None and last20 < last50 < last120 and close < last50:
        return "bearish"
    return "neutral"


def _short_trend(closes: list[float]) -> str | None:
    """Match the technical-evaluation short MA10/20/30/60 trend gate."""
    values = pd.Series([float(value) for value in closes if _num(value) is not None], dtype=float)
    if len(values) < 30:
        return None
    ma10, ma20, ma30 = values.rolling(10).mean(), values.rolling(20).mean(), values.rolling(30).mean()
    ma60 = values.rolling(60).mean() if len(values) >= 60 else None
    last10, last20, last30, close = float(ma10.iloc[-1]), float(ma20.iloc[-1]), float(ma30.iloc[-1]), float(values.iloc[-1])
    slope10 = (last10 / float(ma10.iloc[-4]) - 1.0) if float(ma10.iloc[-4]) else 0.0
    slope20 = (last20 / float(ma20.iloc[-6]) - 1.0) if float(ma20.iloc[-6]) else 0.0
    last60 = float(ma60.iloc[-1]) if ma60 is not None else None
    if last60 is not None and last10 > last20 > last30 > last60 and close > last10 and slope10 > 0 and slope20 > 0:
        return "strong_bullish"
    if last10 > last20 > last30 and close > last10 and slope10 > 0:
        return "bullish"
    if last10 > last20 and close > last10:
        threshold = 0.01 if last10 < 5 else (0.005 if last10 <= 20 else 0.003)
        if slope10 >= threshold:
            return "recovering"
    if last60 is not None and last10 < last20 < last30 < last60 and close < last10 and slope10 < 0:
        return "strong_bearish"
    if last10 < last20 < last30 and close < last20:
        return "bearish"
    return "neutral"


# 趋势模版（Trend Template）口径。第 8 条「相对强度评级 ≥70」本次不纳入。
TREND_TEMPLATE_MA_FAST = 50          # 50 日线
TREND_TEMPLATE_MA_MID = 150          # 150 日线
TREND_TEMPLATE_MA_SLOW = 200         # 200 日线
TREND_TEMPLATE_RISE_LOOKBACK = 20    # 「至少上升 1 个月」按 20 个交易日计
TREND_TEMPLATE_RANGE_BARS = 250      # 52 周按 250 个交易日计
TREND_TEMPLATE_MIN_BARS = 250        # 同时需要 MA200 与 52 周区间
TREND_TEMPLATE_OFF_LOW_PCT = 30.0    # 比 52 周低点高至少 30%
TREND_TEMPLATE_NEAR_HIGH_PCT = 25.0  # 距 52 周高点 25% 以内


TREND_TEMPLATE_FIELDS = (
    "trend_template_ok",
    "trend_template_status",
    "trend_template_bars",
    "trend_template_price_basis",
    "trend_template_ma50",
    "trend_template_ma150",
    "trend_template_ma200",
    "trend_template_ma200_20d_ago",
    "trend_template_high_52w",
    "trend_template_low_52w",
    "trend_template_off_low_pct",
    "trend_template_from_high_pct",
    "trend_template_legs",
)


def _trend_template_metrics(group: pd.DataFrame) -> dict[str, Any]:
    """Trend Template 的 7 条腿（不含第 8 条相对强度）。

    本地筛选库里只有收盘价，没有最高/最低价，因此「52 周高低点」按收盘价的
    最高/最低计，与用最高/最低价的严格口径可能有细微差异。
    """
    closes = pd.to_numeric(group["close"], errors="coerce").dropna().tolist()
    bars = len(closes)
    base = {
        "trend_template_ok": False,
        "trend_template_status": "insufficient_history" if bars < TREND_TEMPLATE_MIN_BARS else "evaluated",
        "trend_template_bars": bars,
        "trend_template_price_basis": "close_only",
        "trend_template_ma50": None,
        "trend_template_ma150": None,
        "trend_template_ma200": None,
        "trend_template_ma200_20d_ago": None,
        "trend_template_high_52w": None,
        "trend_template_low_52w": None,
        "trend_template_off_low_pct": None,
        "trend_template_from_high_pct": None,
        "trend_template_legs": {},
    }
    if bars < TREND_TEMPLATE_MIN_BARS:
        return base

    close = closes[-1]
    ma_fast = sum(closes[-TREND_TEMPLATE_MA_FAST:]) / TREND_TEMPLATE_MA_FAST
    ma_mid = sum(closes[-TREND_TEMPLATE_MA_MID:]) / TREND_TEMPLATE_MA_MID
    ma_slow = sum(closes[-TREND_TEMPLATE_MA_SLOW:]) / TREND_TEMPLATE_MA_SLOW
    slow_series = [sum(closes[index - TREND_TEMPLATE_MA_SLOW + 1:index + 1]) / TREND_TEMPLATE_MA_SLOW
                   for index in range(TREND_TEMPLATE_MA_SLOW - 1, bars)]
    slow_prev = slow_series[-1 - TREND_TEMPLATE_RISE_LOOKBACK] if len(slow_series) > TREND_TEMPLATE_RISE_LOOKBACK else None
    window = closes[-TREND_TEMPLATE_RANGE_BARS:]
    high_52w, low_52w = max(window), min(window)

    legs = {
        "above_ma150": close > ma_mid,                     # 1 股价在 150 日线之上
        "ma150_above_ma200": ma_mid > ma_slow,              # 2 150 日线在 200 日线之上
        "ma200_rising_1m": slow_prev is not None and ma_slow > slow_prev,  # 3 200 日线至少上升 1 个月
        "ma50_above_150_200": ma_fast > ma_mid and ma_fast > ma_slow,      # 4 50 日线在 150、200 日线之上
        "above_ma50": close > ma_fast,                     # 5 股价在 50 日线之上
        "off_52w_low_30pct": low_52w > 0 and (close / low_52w - 1) * 100 >= TREND_TEMPLATE_OFF_LOW_PCT,  # 6
        "within_25pct_of_52w_high": high_52w > 0 and (high_52w - close) / high_52w * 100 <= TREND_TEMPLATE_NEAR_HIGH_PCT,  # 7
    }
    base.update({
        "trend_template_ok": all(legs.values()),
        "trend_template_ma50": round(ma_fast, 4),
        "trend_template_ma150": round(ma_mid, 4),
        "trend_template_ma200": round(ma_slow, 4),
        "trend_template_ma200_20d_ago": round(slow_prev, 4) if slow_prev is not None else None,
        "trend_template_high_52w": round(high_52w, 4),
        "trend_template_low_52w": round(low_52w, 4),
        "trend_template_off_low_pct": round((close / low_52w - 1) * 100, 2) if low_52w > 0 else None,
        "trend_template_from_high_pct": round((close / high_52w - 1) * 100, 2) if high_52w > 0 else None,
        "trend_template_legs": legs,
    })
    return base


def _blowup_break_metrics(group: pd.DataFrame) -> dict[str, Any]:
    """Compute the historical ``爆量突破`` volume/price legs from QFQ OHLCV.

    V1 is the latest bar. VA is V6--V10 average volume; every V1--V5
    bar must exceed 3x VA when bullish and 2x VA otherwise. Trend legs are
    deliberately evaluated by the filter from the technical-evaluation data.
    """
    bars = group[["open", "close", "volume"]].apply(pd.to_numeric, errors="coerce").dropna()
    if len(bars) < 11:
        return {"blowup_break_volume_price_ok": False, "blowup_break_va": None,
                "blowup_break_vol_ratios": [], "blowup_break_return_5d": None}
    opens = bars["open"].tolist()
    closes = bars["close"].tolist()
    volumes = bars["volume"].tolist()
    va = sum(volumes[-10:-5]) / 5.0
    ret_5d = (closes[-1] / closes[-6] - 1.0) * 100.0 if closes[-6] else None
    ratios = [round(float(volumes[idx] / va), 2) for idx in range(len(volumes) - 1, len(volumes) - 6, -1)] if va > 0 else []
    volume_ok = va > 0 and all(
        volumes[idx] > va * (3.0 if closes[idx] > opens[idx] else 2.0)
        for idx in range(len(volumes) - 5, len(volumes))
    )
    return {
        "blowup_break_volume_price_ok": bool(volume_ok and ret_5d is not None and 5.0 < ret_5d < 20.0),
        "blowup_break_va": round(float(va), 4) if va > 0 else None,
        "blowup_break_vol_ratios": ratios,
        "blowup_break_return_5d": round(float(ret_5d), 4) if ret_5d is not None else None,
    }


PRICE_PERCENTILE_5Y_FIELDS = (
    "price_percentile_5y", "price_basis", "price_percentile_5y_as_of",
    "price_percentile_5y_window_start", "price_percentile_5y_window_end",
    "price_percentile_5y_sample_count", "price_percentile_5y_first_valid_date",
    # five_year = 完整五年窗口；since_listing = 上市不足五年，按上市以来全部历史
    "price_percentile_5y_basis",
)
PRICE_PERCENTILE_3Y_FIELDS = (
    "price_percentile_3y", "price_percentile_3y_as_of",
    "price_percentile_3y_window_start", "price_percentile_3y_window_end",
    "price_percentile_3y_sample_count", "price_percentile_3y_first_valid_date",
    # three_year = 完整三年窗口；since_listing = 上市不足三年，按上市以来全部历史
    "price_percentile_3y_basis",
)
PRICE_PERCENTILE_FIELDS = PRICE_PERCENTILE_5Y_FIELDS + PRICE_PERCENTILE_3Y_FIELDS

# 分位至少要有 60 个交易日样本，否则样本太小、分位没有意义。
PRICE_PERCENTILE_MIN_SAMPLES = 60

# 股价收益比 = 最近 5 个完整年度「基本每股收益」加总 ÷ 当前股价（%）。
# 上市不足五年的公司按已有完整年度年化到五年口径，系数见 EPS_ANNUALISATION：
#   4 年 ×1.25、3 年 ×5/3、2 年 ×2.5、1 年 ×5
EPS_YEARS = ("2021A", "2022A", "2023A", "2024A", "2025A")
EPS_ANNUALISATION = {5: 1.0, 4: 1.25, 3: 5 / 3, 2: 2.5, 1: 5.0}
FINANCIAL_TS_DIR = PROJECT_ROOT / "data" / "derived" / "financial_ts" / "by_quarter"
EPS_RATIO_FIELDS = ("eps_ratio_5y", "eps_ratio_5y_years", "eps_ratio_5y_factor",
                    "eps_ratio_5y_eps_sum", "eps_ratio_5y_price")


@lru_cache(maxsize=2)
def load_annual_eps(years: tuple[str, ...] = EPS_YEARS,
                    directory: Path | None = None) -> dict[str, dict[str, Any]]:
    """Sum basic EPS over the last five complete fiscal years, per symbol.

    Returns {symbol: {"sum": float, "years": int}}; symbols missing every year are
    omitted. Missing year files are skipped rather than failing the whole build.
    """
    base = Path(directory) if directory is not None else FINANCIAL_TS_DIR
    totals: dict[str, float] = {}
    counts: dict[str, int] = {}
    for year in years:
        path = base / f"{year}.parquet"
        if not path.is_file():
            continue
        frame = pd.read_parquet(path, columns=["基本每股收益"])
        series = pd.to_numeric(frame["基本每股收益"], errors="coerce").dropna()
        for code, value in series.items():
            key = str(code).zfill(6)
            totals[key] = totals.get(key, 0.0) + float(value)
            counts[key] = counts.get(key, 0) + 1
    return {code: {"sum": round(totals[code], 6), "years": counts[code]} for code in totals}


def _eps_ratio_fields(eps_info: dict[str, Any] | None, price: float | None) -> dict[str, Any]:
    """Annualise the EPS sum to five years and divide by the current price (in %)."""
    result = dict.fromkeys(EPS_RATIO_FIELDS)
    if not eps_info or price is None or price <= 0:
        return result
    years = int(eps_info.get("years") or 0)
    factor = EPS_ANNUALISATION.get(min(years, 5))
    if not factor:
        return result
    eps_sum = float(eps_info.get("sum") or 0.0)
    result.update({
        "eps_ratio_5y": round(eps_sum * factor / price * 100, 2),
        "eps_ratio_5y_years": years,
        "eps_ratio_5y_factor": round(factor, 4),
        "eps_ratio_5y_eps_sum": round(eps_sum, 4),
        "eps_ratio_5y_price": round(price, 2),
    })
    return result


def _price_percentile(group: pd.DataFrame, *, years: int) -> dict[str, Any]:
    """Empirical QFQ price rank over N years, or all listing history when shorter."""
    import numpy as np

    prefix = f"price_percentile_{years}y"
    fields = PRICE_PERCENTILE_5Y_FIELDS if years == 5 else PRICE_PERCENTILE_3Y_FIELDS
    full_basis = "five_year" if years == 5 else "three_year"
    closes = pd.to_numeric(group["close"], errors="coerce")
    valid = closes[(closes > 0) & np.isfinite(closes) & closes.index.notna()]
    result: dict[str, Any] = dict.fromkeys(fields)
    result.update(price_basis="tdx_export_qfq")
    result[f"{prefix}_sample_count"] = 0
    if valid.empty:
        return result
    as_of = valid.index[-1]
    cutoff = as_of - pd.DateOffset(years=years)
    full_window = valid.loc[(valid.index >= cutoff) & (valid.index <= as_of)]
    has_full_history = bool(valid.index[0] <= cutoff)

    if has_full_history and len(full_window) >= PRICE_PERCENTILE_MIN_SAMPLES:
        window, basis, window_start = full_window, full_basis, str(cutoff.date())
    else:
        # 上市不足指定年数：使用上市以来全部历史，并明确披露口径。
        window, basis, window_start = valid, "since_listing", str(valid.index[0].date())

    result.update({
        f"{prefix}_as_of": str(as_of.date()),
        f"{prefix}_window_start": window_start,
        f"{prefix}_window_end": str(as_of.date()),
        f"{prefix}_first_valid_date": str(valid.index[0].date()),
        f"{prefix}_sample_count": int(len(window)),
        f"{prefix}_basis": basis,
    })
    if len(window) >= PRICE_PERCENTILE_MIN_SAMPLES:
        result[prefix] = round(float((window <= valid.iloc[-1]).sum()) / len(window) * 100, 1)
    return result


def _price_percentile_5y(group: pd.DataFrame) -> dict[str, Any]:
    """Five-year empirical price rank; listing history when shorter."""
    return _price_percentile(group, years=5)


def _price_percentile_3y(group: pd.DataFrame) -> dict[str, Any]:
    """Three-year empirical price rank; listing history when shorter."""
    return _price_percentile(group, years=3)


_RAW_DAY_RECORD = struct.Struct('<IIIIIfII')
_LIMIT_UP_BANDS = (5, 10, 20, 30)
_LIMIT_UP_DEFINITION = 'close_equals_exact_board_specific_limit_price'
LIMIT_UP_FIELDS = (
    'limit_up_raw_as_of', 'limit_up_status', 'limit_up_recent_days_ago',
    'limit_up_recent_date', 'limit_up_recent_band_pct', 'limit_up_price_basis',
    'limit_up_definition', 'limit_up_history_bars', 'limit_up_error',
)


def _day_int(value: Any) -> int:
    text = str(value).strip()[:10].replace('-', '')
    if len(text) != 8 or not text.isascii() or not text.isdecimal():
        raise ValueError(f'invalid trading day: {value}')
    return int(text)


def _iso_day(value: int) -> str:
    text = f'{int(value):08d}'
    return f'{text[:4]}-{text[4:6]}-{text[6:8]}'


def _limit_up_empty(status: str) -> dict[str, Any]:
    return {
        'limit_up_raw_as_of': None,
        'limit_up_status': status,
        'limit_up_recent_days_ago': None,
        'limit_up_recent_date': None,
        'limit_up_recent_band_pct': None,
        'limit_up_price_basis': 'raw_unadjusted',
        'limit_up_definition': _LIMIT_UP_DEFINITION,
        'limit_up_history_bars': 0,
        'limit_up_error': None,
    }


def _limit_up_metrics_from_raw_bars(raw_bars: list[tuple[int, int]], as_of: Any,
                                    *, max_days: int = 250,
                                    listing_guard_bars: int = 20,
                                    bands: tuple[int, ...] = _LIMIT_UP_BANDS) -> dict[str, Any]:
    """Find the latest exact close-limit event in raw, unadjusted daily bars."""
    cutoff = _day_int(as_of)
    bars = sorted((int(day), int(close)) for day, close in raw_bars
                  if int(day) <= cutoff and int(close) > 0)
    if not bars:
        return _limit_up_empty('missing_bars')
    result = _limit_up_empty('ok')
    result['limit_up_raw_as_of'] = _iso_day(bars[-1][0])
    result['limit_up_history_bars'] = min(len(bars), max_days)
    earliest = max(listing_guard_bars, len(bars) - max_days)
    for index in range(len(bars) - 1, earliest - 1, -1):
        previous = bars[index - 1][1]
        close = bars[index][1]
        if previous <= 0:
            continue
        # Prices are integer cents.  Adding 50 before integer division gives
        # exchange-style half-up cent rounding without float/QFQ approximation.
        matched = next((pct for pct in bands
                        if close == (previous * (100 + pct) + 50) // 100), None)
        if matched is None:
            continue
        result.update({
            'limit_up_recent_days_ago': len(bars) - 1 - index,
            'limit_up_recent_date': _iso_day(bars[index][0]),
            'limit_up_recent_band_pct': matched,
        })
        break
    return result


def _limit_up_bands_for_symbol(market: str, symbol: str) -> tuple[int, ...]:
    market, symbol = str(market).lower(), str(symbol).zfill(6)
    if market == 'bj':
        return (30,)
    if (market == 'sh' and symbol.startswith(('688', '689'))) or (
            market == 'sz' and symbol.startswith(('300', '301', '302'))):
        return (20,)
    # The production stock-filter universe excludes ST/*ST/S names, so its
    # Shanghai/Shenzhen main-board members use the ordinary 10% band.
    return (10,)


def load_raw_limit_up_metrics(tdx_dir: Path, as_of_by_key: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Read raw ``vipdoc/<market>/lday`` files once during snapshot build."""
    root = Path(tdx_dir)
    metrics: dict[str, dict[str, Any]] = {}
    for key, as_of in as_of_by_key.items():
        try:
            market, symbol = str(key).split(':', 1)
            path = root / 'vipdoc' / market / 'lday' / f'{market}{symbol}.day'
            data = path.read_bytes()
            if len(data) % _RAW_DAY_RECORD.size:
                raise ValueError('raw .day record size is not divisible by 32')
            bars = [(record[0], record[4]) for record in _RAW_DAY_RECORD.iter_unpack(data)]
            metrics[key] = _limit_up_metrics_from_raw_bars(
                bars, as_of, bands=_limit_up_bands_for_symbol(market, symbol))
        except (OSError, ValueError, IndexError) as exc:
            metrics[key] = _limit_up_empty('missing_file')
            metrics[key]['limit_up_error'] = str(exc)
    return metrics


def build_market_metrics(frame: pd.DataFrame, *, on_progress: Callable[[int, int], Any] | None = None,
                         annual_eps: dict[str, dict[str, Any]] | None = None,
                         raw_limit_up: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Convert QFQ daily bars to a small current-per-symbol snapshot."""
    required = {"date", "market", "symbol", "open", "close", "volume", "free_float_shares"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"missing columns: {sorted(missing)}")
    eps_map = annual_eps if annual_eps is not None else load_annual_eps()
    rows = frame.copy()
    rows["date"] = pd.to_datetime(rows["date"])
    rows["market"] = rows["market"].astype(str).str.lower()
    rows["symbol"] = rows["symbol"].astype(str).str.zfill(6)
    rows = rows.sort_values(["market", "symbol", "date"], kind="stable")
    labels = {"strong_bullish": "强多头", "bullish": "多头", "bearish": "空头", "neutral": "震荡"}
    metrics: dict[str, dict[str, Any]] = {}
    grouped = rows.groupby(["market", "symbol"], sort=False)
    total_groups = int(rows[["market", "symbol"]].drop_duplicates().shape[0])
    for completed, ((market, symbol), group) in enumerate(grouped, 1):
        group = group.set_index("date")
        valid = group[["open", "close", "volume"]].apply(pd.to_numeric, errors="coerce")
        group = group.loc[(valid["open"] > 0) & (valid["close"] > 0) & (valid["volume"] > 0)
                          & np.isfinite(valid).all(axis=1)]
        closes = pd.to_numeric(group["close"], errors="coerce").dropna()
        close = closes.tolist()
        daily_trend, short_trend = _daily_trend(close), _short_trend(close)
        item: dict[str, Any] = {"qfq_as_of": str(closes.index[-1].date()) if len(closes) else None,
                                "trend_daily": daily_trend, "trend_daily_label": _trend_label(daily_trend),
                                "short_trend": short_trend, "short_trend_label": _trend_label(short_trend),
                                "return_close_history": [round(float(value), 4) for value in close[-251:]]}
        item.update((raw_limit_up or {}).get(f'{market}:{symbol}') or _limit_up_empty('not_built'))
        item.update(_basic_market_metrics(group))
        item.update(_trimmed_up_down_volume_ratio_20_metrics(group))
        item.update(_up_down_volume_ratio_50_metrics(group))
        item.update(_golden_cross_metrics(close))
        item.update(_macd_cross_metrics(close))
        item.update(_ma_alignment_metrics(close))
        item.update(_blowup_break_metrics(group))
        item.update(_trend_template_metrics(group))
        item.update(_price_percentile_5y(group))
        item.update(_price_percentile_3y(group))
        item.update(_eps_ratio_fields(eps_map.get(symbol), close[-1] if close else None))
        for days in (1, 5, 20):
            item[f"return_{days}d"] = round((close[-1] / close[-1-days] - 1) * 100, 4) if len(close) > days and close[-1-days] else None
        shares = _num(group["free_float_shares"].iloc[-1]) if len(group) else None
        volumes = pd.to_numeric(group["volume"], errors="coerce")
        if shares and shares > 0 and len(volumes) >= 5 and volumes.tail(5).notna().all():
            total = float(volumes.tail(5).sum()) / shares * 100
            item["turnover_5_sum"] = round(total, 4)
            item["turnover_5_avg"] = round(total / 5, 4)
        else:
            item["turnover_5_sum"] = item["turnover_5_avg"] = None
        for name, rule in (("weekly", "W-FRI"), ("monthly", "ME")):
            sampled = closes.resample(rule).last().dropna().tolist()
            trend = classify_timeframe_trend(sampled)
            item[f"trend_{name}"] = trend
            item[f"trend_{name}_label"] = labels.get(trend or "")
        metrics[f"{market}:{symbol}"] = item
        if on_progress is not None and (completed == total_groups or completed % 50 == 0):
            on_progress(completed, total_groups)
    return {"schema_version": "stock-filter-market-metrics-v11", "stocks": len(metrics), "metrics": metrics}
