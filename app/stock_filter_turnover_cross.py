"""Point-in-time, whole-universe first crossing of one-year turnover percentile."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path

import pandas as pd

SCHEMA = 'stock-filter-turnover-percentile-v2'


def crossing_keys(day: str, final_dir: Path, *, threshold: float = 75,
                  lookback: int = 30) -> dict[str, dict] | None:
    """Require today's percentile > N and all previous M trading days <= N.

    None means the dated audit cannot substantiate the request; {} is an
    available audit with no qualifying securities. Never fill missing days.
    """
    final = Path(final_dir)
    try:
        manifest = json.loads((final / 'stock_filter_turnover_percentile_current.json').read_text(encoding='utf-8'))
        published = manifest.get('as_of_date')
        filename = f'stock_filter_turnover_daily_{published}.parquet'
        if (manifest.get('schema_version') != SCHEMA or
                manifest.get('daily_audit_file') != filename or day > published):
            return None
        path = final / filename
        stat = path.stat()
        threshold_value = float(threshold)
        lookback_value = int(lookback)
        if not 0 <= threshold_value <= 100 or lookback_value != lookback or not 1 <= lookback_value <= 250:
            return None
        return _crossings(str(path), day, stat.st_size, stat.st_mtime_ns,
                          threshold_value, lookback_value)
    except (OSError, ValueError, TypeError, OverflowError):
        return None


@lru_cache(maxsize=8)
def _crossings(path: str, day: str, size: int, mtime_ns: int, threshold: float,
               lookback: int) -> dict[str, dict] | None:
    try:
        frame = pd.read_parquet(path, columns=['market', 'symbol', 'date', 'rolling_percentile'],
                                filters=[('date', '<=', day)])
        dates = sorted(set(frame['date']))
        if day not in dates:
            return None
        end = dates.index(day)
        if end < lookback:
            return None
        needed = dates[end - lookback:end + 1]
        frame = frame[frame['date'].isin(needed)]
        matches = {}
        for (market, symbol), group in frame.groupby(['market', 'symbol'], sort=False):
            values = group.set_index('date')['rolling_percentile']
            if values.index.has_duplicates or not set(needed).issubset(values.index):
                continue
            values = values.loc[needed]
            if values.isna().any():
                continue
            if float(values.iloc[-1]) > threshold and (values.iloc[:-1] <= threshold).all():
                matches[f'{market}:{symbol}'] = {'cross_date': day,
                    f'previous_{lookback}_start': needed[0], 'percentile': float(values.iloc[-1])}
        return matches
    except (OSError, ValueError, KeyError, ImportError):
        return None
