"""Helpers and data loading for the second-level industry heatmap."""

from __future__ import annotations

import json
import hashlib
import math
import subprocess
from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import DATA_DIR, PROJECT_ROOT, TONGDAXIN_DIR, TONGDAXIN_PYTHON

DEFAULT_DATASET_DIR = DATA_DIR / "derived" / "datasets" / "final"
DEFAULT_INDUSTRY_DATASET = DEFAULT_DATASET_DIR / "dataset_stock_industry_current.json"
DEFAULT_QFQ_DAILY_DATASET = DEFAULT_DATASET_DIR / "stock_filter_qfq_daily.parquet"
DEFAULT_RPS_HISTORY_DATASET = DEFAULT_DATASET_DIR / "dataset_stock_rps_history.parquet"
DEFAULT_HEATMAP_CACHE_DIR = DATA_DIR / "derived" / "cache"
DEFAULT_INDUSTRY_LIMIT: int | None = None
DEFAULT_LOOKBACK_SESSIONS = 40


def _load_json_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"dataset not found: {path}")
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError(f"dataset must be a JSON array: {path}")
    return [row for row in rows if isinstance(row, dict)]


def _build_dataset_signature(
    dataset_path: str | Path = DEFAULT_INDUSTRY_DATASET,
    qfq_dataset_path: str | Path = DEFAULT_QFQ_DAILY_DATASET,
    rps_dataset_path: str | Path = DEFAULT_RPS_HISTORY_DATASET,
) -> str:
    industry_stat = Path(dataset_path).stat()
    qfq_stat = Path(qfq_dataset_path).stat()
    rps_stat = Path(rps_dataset_path).stat()
    raw = (
        f"{industry_stat.st_mtime_ns}:{industry_stat.st_size}|"
        f"{qfq_stat.st_mtime_ns}:{qfq_stat.st_size}|"
        f"{rps_stat.st_mtime_ns}:{rps_stat.st_size}"
    )
    return hashlib.sha256(raw.encode("ascii")).hexdigest()[:20]


def build_heatmap_cache_path(
    *,
    limit: int | None,
    lookback_sessions: int,
    cache_dir: str | Path = DEFAULT_HEATMAP_CACHE_DIR,
    cache_day: str | None = None,
    dataset_signature: str | None = None,
) -> Path:
    resolved_cache_day = str(cache_day or datetime.now().astimezone().date().isoformat())
    resolved_signature = str(dataset_signature or _build_dataset_signature()).strip()
    limit_token = "all" if limit is None else str(max(1, int(limit)))
    return Path(cache_dir) / (
        f"industry_heatmap_{resolved_cache_day}_limit-{limit_token}_"
        f"lookback-{int(lookback_sessions)}_{resolved_signature}.json"
    )


def write_cached_heatmap_payload(cache_path: str | Path, payload: dict[str, Any]) -> None:
    path = Path(cache_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def load_cached_heatmap_payload(cache_path: str | Path) -> dict[str, Any] | None:
    path = Path(cache_path)
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"cached heatmap payload must be a JSON object: {path}")
    return payload


def _display_cache_path(cache_path: str | Path, *, data_dir: str | Path = DATA_DIR) -> str:
    path = Path(cache_path)
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        try:
            return (Path("data") / path.relative_to(Path(data_dir))).as_posix()
        except ValueError:
            return path.name


def load_industry_rows(dataset_path: str | Path = DEFAULT_INDUSTRY_DATASET) -> list[dict[str, Any]]:
    return _load_json_rows(Path(dataset_path))


def select_default_industries(
    industry_rows: list[dict[str, Any]],
    *,
    limit: int | None = DEFAULT_INDUSTRY_LIMIT,
) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in industry_rows:
        code = str(row.get("industry_level_2_code", "")).strip()
        name = str(row.get("industry_level_2_name", "")).strip()
        market = str(row.get("market", "")).strip()
        symbol = str(row.get("symbol", "")).strip()
        if not code or not name or not market or not symbol:
            continue
        item = grouped.setdefault(
            code,
            {
                "industry_level_2_code": code,
                "industry_level_2_name": name,
                "members": set(),
            },
        )
        if not item["industry_level_2_name"]:
            item["industry_level_2_name"] = name
        item["members"].add((market, symbol))

    selected: list[dict[str, Any]] = []
    for item in grouped.values():
        members = item.pop("members")
        selected.append(
            {
                "industry_level_2_code": item["industry_level_2_code"],
                "industry_level_2_name": item["industry_level_2_name"],
                "member_count": len(members),
            }
        )
    selected.sort(
        key=lambda item: (
            -int(item["member_count"]),
            str(item["industry_level_2_code"]),
            str(item["industry_level_2_name"]),
        )
    )
    if limit is None:
        return selected
    return selected[: max(1, limit)]


def _build_industry_member_keys(
    selected_industries: list[dict[str, Any]],
    industry_rows: list[dict[str, Any]],
) -> dict[str, list[str]]:
    selected_codes = {str(item.get("industry_level_2_code", "")).strip() for item in selected_industries}
    members: dict[str, set[str]] = defaultdict(set)
    for row in industry_rows:
        code = str(row.get("industry_level_2_code", "")).strip()
        market = str(row.get("market", "")).strip()
        symbol = str(row.get("symbol", "")).strip()
        if code not in selected_codes or not market or not symbol:
            continue
        members[code].add(f"{market}:{symbol}")
    return {code: sorted(keys) for code, keys in members.items()}


def select_year_to_date_trading_days(
    trading_days: list[str],
    *,
    anchor_day: str | None = None,
) -> list[str]:
    if not trading_days:
        return []

    latest_day = str(anchor_day or max(trading_days)).strip()
    latest_date = datetime.strptime(latest_day, "%Y-%m-%d").date()
    year_start = latest_date.replace(month=1, day=1)

    selected = []
    for trading_day in trading_days:
        current_day = str(trading_day).strip()
        if not current_day:
            continue
        current_date = datetime.strptime(current_day, "%Y-%m-%d").date()
        if year_start <= current_date <= latest_date:
            selected.append(current_day)
    return sorted(set(selected), reverse=True)


def build_heatmap_rows(
    *,
    selected_industries: list[dict[str, Any]],
    industry_rows: list[dict[str, Any]],
    stock_returns: dict[str, dict[str, float]],
    trading_days: list[str],
    stock_volumes: dict[str, dict[str, float]] | None = None,
) -> list[dict[str, Any]]:
    member_keys = _build_industry_member_keys(selected_industries, industry_rows)
    rows: list[dict[str, Any]] = []
    volume_lookup = stock_volumes or {}
    for industry in selected_industries:
        code = str(industry.get("industry_level_2_code", "")).strip()
        name = str(industry.get("industry_level_2_name", "")).strip()
        symbols = member_keys.get(code, [])
        cells: list[dict[str, Any]] = []
        for trading_day in trading_days:
            values = []
            volume_values = []
            for symbol_key in symbols:
                pct_change = stock_returns.get(symbol_key, {}).get(trading_day)
                if pct_change is not None:
                    values.append(float(pct_change))
                daily_volume = volume_lookup.get(symbol_key, {}).get(trading_day)
                if daily_volume is not None:
                    volume_values.append(float(daily_volume))
            avg_pct = round(sum(values) / len(values), 4) if values else None
            total_volume = round(sum(volume_values), 4) if volume_values else None
            cells.append(
                {
                    "trading_day": trading_day,
                    "pct_change": avg_pct,
                    "stock_count": len(values),
                    "daily_volume": total_volume,
                }
            )
        rows.append(
            {
                "industry_level_2_code": code,
                "industry_level_2_name": name,
                "member_count": int(industry.get("member_count", len(symbols)) or 0),
                "cells": cells,
            }
        )
    return rows


def load_latest_rps20(
    dataset_path: str | Path = DEFAULT_RPS_HISTORY_DATASET,
) -> dict[str, float]:
    """Read only the latest RPS day instead of materializing full history."""
    import pandas as pd
    import pyarrow.parquet as pq

    path = Path(dataset_path)
    if not path.exists():
        return {}
    parquet = pq.ParquetFile(path)
    day_index = parquet.schema_arrow.names.index("trading_day")
    latest_candidates = []
    for index in range(parquet.metadata.num_row_groups):
        statistics = parquet.metadata.row_group(index).column(day_index).statistics
        if statistics is not None and statistics.has_min_max:
            latest_candidates.append(str(statistics.max))
    if not latest_candidates:
        return {}
    latest_day = max(latest_candidates)
    frame = pd.read_parquet(
        path,
        columns=["trading_day", "symbol", "rps_20"],
        filters=[("trading_day", "==", latest_day)],
    )
    if frame.empty:
        return {}
    frame["symbol"] = frame["symbol"].astype(str).str.strip().str.zfill(6)
    frame["rps_20"] = pd.to_numeric(frame["rps_20"], errors="coerce")
    frame = frame.dropna(subset=["symbol", "rps_20"])
    frame = frame[frame["rps_20"].map(math.isfinite)]
    return {str(row.symbol): float(row.rps_20) for row in frame[["symbol", "rps_20"]].itertuples(index=False)}


def build_qfq_heatmap_rows(
    selected_industries: list[dict[str, Any]],
    industry_rows: list[dict[str, Any]],
    dataset_path: str | Path = DEFAULT_QFQ_DAILY_DATASET,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Stream QFQ bars into industry/day aggregates without all-market expansion."""
    import gc

    import pandas as pd
    import pyarrow.parquet as pq

    path = Path(dataset_path)
    if not path.exists():
        raise FileNotFoundError(f"QFQ daily dataset not found: {path}")
    parquet = pq.ParquetFile(path)
    date_index = parquet.schema_arrow.names.index("date")
    latest_candidates = []
    for index in range(parquet.metadata.num_row_groups):
        statistics = parquet.metadata.row_group(index).column(date_index).statistics
        if statistics is not None and statistics.has_min_max:
            latest_candidates.append(pd.Timestamp(statistics.max))
    if not latest_candidates:
        latest_candidates = [pd.to_datetime(parquet.read(columns=["date"])["date"].to_pandas()).max()]
    latest_day = max(latest_candidates)
    if pd.isna(latest_day):
        raise RuntimeError("QFQ daily dataset has no valid trading day")
    year_start = pd.Timestamp(year=int(latest_day.year), month=1, day=1)

    member_keys = _build_industry_member_keys(selected_industries, industry_rows)
    industry_by_symbol = {
        symbol_key: code
        for code, symbol_keys in member_keys.items()
        for symbol_key in symbol_keys
    }
    history_start = year_start - pd.Timedelta(days=366)
    history = pd.read_parquet(
        path,
        columns=["date", "close", "market", "symbol"],
        filters=[("date", ">=", history_start), ("date", "<", year_start)],
    )
    history["date"] = pd.to_datetime(history["date"], errors="coerce")
    history["close"] = pd.to_numeric(history["close"], errors="coerce")
    history = history.dropna(subset=["date", "market", "symbol", "close"])
    history = history[history["close"] > 0].copy()
    history["market"] = history["market"].astype(str).str.strip()
    history["symbol"] = history["symbol"].astype(str).str.strip().str.zfill(6)
    history["symbol_key"] = history["market"] + ":" + history["symbol"]
    history = history[history["symbol_key"].isin(industry_by_symbol)]
    previous_close: dict[str, float] = {}
    if not history.empty:
        latest_history = history.sort_values(["symbol_key", "date"]).groupby("symbol_key", sort=False).tail(1)
        previous_close.update(
            (str(row.symbol_key), float(row.close))
            for row in latest_history[["symbol_key", "close"]].itertuples(index=False)
        )
    del history
    gc.collect()

    current = pd.read_parquet(
        path,
        columns=["date", "close", "volume", "market", "symbol"],
        filters=[("date", ">=", year_start)],
    )
    current["date"] = pd.to_datetime(current["date"], errors="coerce")
    current["close"] = pd.to_numeric(current["close"], errors="coerce")
    current["volume"] = pd.to_numeric(current["volume"], errors="coerce")
    current = current.dropna(subset=["date", "market", "symbol", "close"])
    current = current[current["close"] > 0].copy()
    current["market"] = current["market"].astype(str).str.strip()
    current["symbol"] = current["symbol"].astype(str).str.strip().str.zfill(6)
    current["symbol_key"] = current["market"] + ":" + current["symbol"]
    current["industry_code"] = current["symbol_key"].map(industry_by_symbol)
    current = current.dropna(subset=["industry_code"]).sort_values(["symbol_key", "date"])
    missing_previous = sorted(set(current["symbol_key"]) - previous_close.keys())
    for offset in range(0, len(missing_previous), 500):
        missing_chunk = missing_previous[offset:offset + 500]
        symbols = sorted({key.split(":", 1)[1] for key in missing_chunk})
        older = pd.read_parquet(
            path,
            columns=["date", "close", "market", "symbol"],
            filters=[("symbol", "in", symbols), ("date", "<", history_start)],
        )
        older["date"] = pd.to_datetime(older["date"], errors="coerce")
        older["close"] = pd.to_numeric(older["close"], errors="coerce")
        older = older.dropna(subset=["date", "market", "symbol", "close"])
        older = older[older["close"] > 0].copy()
        if older.empty:
            continue
        older["market"] = older["market"].astype(str).str.strip()
        older["symbol"] = older["symbol"].astype(str).str.strip().str.zfill(6)
        older["symbol_key"] = older["market"] + ":" + older["symbol"]
        older = older[older["symbol_key"].isin(missing_chunk)]
        latest_older = older.sort_values(["symbol_key", "date"]).groupby("symbol_key", sort=False).tail(1)
        previous_close.update(
            (str(row.symbol_key), float(row.close))
            for row in latest_older[["symbol_key", "close"]].itertuples(index=False)
        )
    current["previous_close"] = current.groupby("symbol_key", sort=False)["close"].shift()
    first_indices = current.groupby("symbol_key", sort=False).head(1).index
    current.loc[first_indices, "previous_close"] = current.loc[first_indices, "symbol_key"].map(previous_close)
    current["pct_change"] = (current["close"] / current["previous_close"] - 1.0) * 100.0
    current.loc[current["previous_close"].isna(), "pct_change"] = float("nan")
    current["trading_day"] = current["date"].dt.strftime("%Y-%m-%d")
    grouped = current.groupby(["industry_code", "trading_day"], sort=False).agg(
        pct_sum=("pct_change", "sum"),
        pct_count=("pct_change", "count"),
        volume_sum=("volume", "sum"),
        volume_count=("volume", "count"),
    )
    aggregates: dict[str, dict[str, list[float]]] = defaultdict(dict)
    trading_days: set[str] = set()
    for (industry_code, trading_day), values in grouped.iterrows():
        aggregates[str(industry_code)][str(trading_day)] = [
            float(values["pct_sum"]),
            float(values["pct_count"]),
            float(values["volume_sum"]),
            float(values["volume_count"]),
        ]
        if values["pct_count"]:
            trading_days.add(str(trading_day))

    ordered_days = sorted(trading_days)
    rows = []
    for industry in selected_industries:
        code = str(industry.get("industry_level_2_code", "")).strip()
        cells = []
        for trading_day in ordered_days:
            values = aggregates.get(code, {}).get(trading_day, [0.0, 0.0, 0.0, 0.0])
            cells.append({
                "trading_day": trading_day,
                "pct_change": round(values[0] / values[1], 4) if values[1] else None,
                "stock_count": int(values[1]),
                "daily_volume": round(values[2], 4) if values[3] else None,
            })
        rows.append({
            "industry_level_2_code": code,
            "industry_level_2_name": str(industry.get("industry_level_2_name", "")).strip(),
            "member_count": int(industry.get("member_count", 0) or 0),
            "cells": cells,
        })
    return ordered_days, rows


def attach_industry_rps20(
    rows: list[dict[str, Any]],
    selected_industries: list[dict[str, Any]],
    industry_rows: list[dict[str, Any]],
    rps_by_symbol: dict[str, float],
) -> None:
    member_keys = _build_industry_member_keys(selected_industries, industry_rows)
    for row in rows:
        code = str(row.get("industry_level_2_code", ""))
        values = []
        for symbol_key in member_keys.get(code, []):
            symbol = symbol_key.split(":", 1)[-1]
            value = rps_by_symbol.get(symbol)
            if value is not None and math.isfinite(value):
                values.append(value)
        row["rps20"] = round(sum(values) / len(values), 1) if values else None


def _build_qfq_heatmap_rows_isolated(
    limit: int | None,
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    """Run the Parquet aggregation in a bounded child so HTTP RSS is released."""
    script = """
import json
import sys

from app.industry.heatmap import (
    attach_industry_rps20,
    build_qfq_heatmap_rows,
    load_industry_rows,
    load_latest_rps20,
    select_default_industries,
)

request = json.load(sys.stdin)
industry_rows = load_industry_rows()
selected = select_default_industries(industry_rows, limit=request.get("limit"))
trading_days, rows = build_qfq_heatmap_rows(selected, industry_rows)
attach_industry_rps20(rows, selected, industry_rows, load_latest_rps20())
print(json.dumps({"selected": selected, "trading_days": trading_days, "rows": rows}, ensure_ascii=False, allow_nan=False))
""".strip()
    result = subprocess.run(
        [TONGDAXIN_PYTHON, "-c", script],
        input=json.dumps({"limit": limit}, ensure_ascii=False),
        text=True,
        capture_output=True,
        cwd=PROJECT_ROOT,
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or "QFQ heatmap subprocess failed").strip())
    payload = json.loads(result.stdout or "{}")
    selected = payload.get("selected")
    trading_days = payload.get("trading_days")
    rows = payload.get("rows")
    if not isinstance(selected, list) or not isinstance(trading_days, list) or not isinstance(rows, list):
        raise RuntimeError("invalid QFQ heatmap subprocess response")
    return (
        [item for item in selected if isinstance(item, dict)],
        [str(day) for day in trading_days],
        [row for row in rows if isinstance(row, dict)],
    )


def load_qfq_heatmap_inputs(
    dataset_path: str | Path = DEFAULT_QFQ_DAILY_DATASET,
) -> tuple[list[str], dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """Load current-year returns and volumes from the precomputed QFQ dataset."""
    import pandas as pd

    path = Path(dataset_path)
    if not path.exists():
        raise FileNotFoundError(f"QFQ daily dataset not found: {path}")

    dates = pd.read_parquet(path, columns=["date"])["date"]
    latest_day = pd.to_datetime(dates, errors="coerce").max()
    if pd.isna(latest_day):
        raise RuntimeError("QFQ daily dataset has no valid trading day")
    year_start = pd.Timestamp(year=int(latest_day.year), month=1, day=1)
    history_start = year_start - pd.Timedelta(days=366)
    frame = pd.read_parquet(
        path,
        columns=["date", "close", "volume", "market", "symbol"],
        filters=[("date", ">=", history_start)],
    )
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    frame["volume"] = pd.to_numeric(frame["volume"], errors="coerce")
    frame = frame.dropna(subset=["date", "market", "symbol", "close"])
    frame = frame[frame["close"] > 0].copy()
    frame["market"] = frame["market"].astype(str).str.strip()
    frame["symbol"] = frame["symbol"].astype(str).str.strip().str.zfill(6)
    frame = frame[(frame["market"] != "") & (frame["symbol"] != "")]
    frame = frame.sort_values(["market", "symbol", "date"])
    frame["pct_change"] = frame.groupby(["market", "symbol"], sort=False)["close"].pct_change() * 100.0
    current = frame[frame["date"] >= year_start].copy()
    current["trading_day"] = current["date"].dt.strftime("%Y-%m-%d")

    trading_days = sorted(current.loc[current["pct_change"].notna(), "trading_day"].unique().tolist())
    stock_returns: dict[str, dict[str, float]] = {}
    stock_volumes: dict[str, dict[str, float]] = {}
    for (market, symbol), rows in current.groupby(["market", "symbol"], sort=False):
        symbol_key = f"{market}:{symbol}"
        return_rows = rows.dropna(subset=["pct_change"])
        if not return_rows.empty:
            stock_returns[symbol_key] = {
                str(day): round(float(value), 4)
                for day, value in zip(return_rows["trading_day"], return_rows["pct_change"], strict=True)
            }
        volume_rows = rows.dropna(subset=["volume"])
        if not volume_rows.empty:
            stock_volumes[symbol_key] = {
                str(day): float(value)
                for day, value in zip(volume_rows["trading_day"], volume_rows["volume"], strict=True)
            }
    return trading_days, stock_returns, stock_volumes


def _fetch_stock_returns(
    stock_refs: list[dict[str, str]],
    *,
    lookback_sessions: int = DEFAULT_LOOKBACK_SESSIONS,
) -> tuple[list[str], dict[str, dict[str, float]]]:
    if not stock_refs:
        return [], {}

    request_payload = {
        "tdxdir": TONGDAXIN_DIR,
        "lookback_sessions": lookback_sessions,
        "stocks": stock_refs,
    }
    script = r"""
import json
import sys

from mootdx.reader import Reader

payload = json.load(sys.stdin)
reader = Reader.factory(market="std", tdxdir=payload["tdxdir"])
all_days = set()
stock_returns = {}

for stock in payload["stocks"]:
    market = str(stock.get("market", "")).strip()
    symbol = str(stock.get("symbol", "")).strip()
    if not market or not symbol:
        continue
    daily = reader.daily(symbol=symbol)
    if daily is None or daily.empty:
        continue
    closes = daily.sort_index()["close"].astype(float)
    pct = closes.pct_change() * 100.0
    daily_returns = {}
    for index, value in pct.dropna().items():
        trading_day = index.strftime("%Y-%m-%d")
        daily_returns[trading_day] = round(float(value), 4)
        all_days.add(trading_day)
    if daily_returns:
        stock_returns[f"{market}:{symbol}"] = daily_returns

response = {
    "trading_days": sorted(all_days),
    "stock_returns": stock_returns,
}
print(json.dumps(response, ensure_ascii=False))
""".strip()
    result = subprocess.run(
        [TONGDAXIN_PYTHON, "-c", script],
        input=json.dumps(request_payload, ensure_ascii=False),
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        stderr = (result.stderr or "unknown subprocess error").strip()
        raise RuntimeError(stderr)
    payload = json.loads(result.stdout or "{}")
    trading_days = payload.get("trading_days", [])
    stock_returns = payload.get("stock_returns", {})
    if not isinstance(trading_days, list) or not isinstance(stock_returns, dict):
        raise RuntimeError("invalid Tongdaxin heatmap response")
    _ = lookback_sessions
    return [str(day) for day in trading_days], {
        str(symbol_key): {str(day): float(value) for day, value in values.items()}
        for symbol_key, values in stock_returns.items()
        if isinstance(values, dict)
    }


def _fetch_stock_volumes(
    stock_refs: list[dict[str, str]],
    *,
    lookback_sessions: int = DEFAULT_LOOKBACK_SESSIONS,
) -> dict[str, dict[str, float]]:
    if not stock_refs:
        return {}

    request_payload = {
        "tdxdir": TONGDAXIN_DIR,
        "lookback_sessions": lookback_sessions,
        "stocks": stock_refs,
    }
    script = r"""
import json
import sys

from mootdx.reader import Reader

payload = json.load(sys.stdin)
reader = Reader.factory(market="std", tdxdir=payload["tdxdir"])
stock_volumes = {}

for stock in payload["stocks"]:
    market = str(stock.get("market", "")).strip()
    symbol = str(stock.get("symbol", "")).strip()
    if not market or not symbol:
        continue
    daily = reader.daily(symbol=symbol)
    if daily is None or daily.empty:
        continue
    volume_map = {}
    for index, row in daily.sort_index().iterrows():
        trading_day = index.strftime("%Y-%m-%d")
        raw_volume = row.get("volume")
        if raw_volume != raw_volume:
            continue
        volume_map[trading_day] = float(raw_volume)
    if volume_map:
        stock_volumes[f"{market}:{symbol}"] = volume_map

print(json.dumps({"stock_volumes": stock_volumes}, ensure_ascii=False))
""".strip()
    result = subprocess.run(
        [TONGDAXIN_PYTHON, "-c", script],
        input=json.dumps(request_payload, ensure_ascii=False),
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        stderr = (result.stderr or "unknown subprocess error").strip()
        raise RuntimeError(stderr)
    payload = json.loads(result.stdout or "{}")
    stock_volumes = payload.get("stock_volumes", {})
    if not isinstance(stock_volumes, dict):
        raise RuntimeError("invalid Tongdaxin heatmap volume response")
    _ = lookback_sessions
    return {
        str(symbol_key): {str(day): float(value) for day, value in values.items()}
        for symbol_key, values in stock_volumes.items()
        if isinstance(values, dict)
    }


def industry_heatmap_response(
    limit: int | None = DEFAULT_INDUSTRY_LIMIT,
    lookback_sessions: int = DEFAULT_LOOKBACK_SESSIONS,
    refresh_cache: bool = False,
) -> dict[str, Any]:
    cache_path = build_heatmap_cache_path(
        limit=limit,
        lookback_sessions=lookback_sessions,
    )
    if not refresh_cache:
        cached_payload = load_cached_heatmap_payload(cache_path)
        if cached_payload is not None:
            meta = cached_payload.get("meta")
            if isinstance(meta, dict):
                meta["cache"] = {
                    "status": "hit",
                    "path": _display_cache_path(cache_path),
                }
            return cached_payload

    selected, source_days, rows = _build_qfq_heatmap_rows_isolated(limit)
    trading_days = select_year_to_date_trading_days(source_days)
    for row in rows:
        cells_by_day = {str(cell.get("trading_day")): cell for cell in row.get("cells", [])}
        row["cells"] = [cells_by_day[day] for day in trading_days if day in cells_by_day]
    if not trading_days:
        raise RuntimeError("no trading-day returns available for selected industries")


    payload = {
        "ok": True,
        "selected_industries": selected,
        "trading_days": trading_days,
        "rows": rows,
        "meta": {
            "methodology": "equal_weight_average_of_constituent_stock_daily_pct_changes",
            "description": "Each cell is the equal-weight average of constituent stock daily percentage changes for that second-level industry, shown newest-to-oldest for the current year to date.",
            "lookback_sessions": len(trading_days),
            "color_scale_pct": {"min": -5.0, "mid": 0.0, "max": 5.0},
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "source_dataset": (
                Path("data") / DEFAULT_INDUSTRY_DATASET.relative_to(DATA_DIR)
            ).as_posix(),
            "source_data": "precomputed_qfq_daily_parquet",
            "cache": {
                "status": "refresh_miss" if refresh_cache else "miss",
                "path": _display_cache_path(cache_path),
            },
        },
    }
    write_cached_heatmap_payload(cache_path, payload)
    return payload
