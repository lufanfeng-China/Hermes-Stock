#!/usr/bin/env python3
"""Build the long-history internal all-A daily equal-weight index."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from app.all_a_equal_weight_index import build_all_a_equal_weight_index
from app.config import DERIVED_FINAL_DIR

SOURCE = DERIVED_FINAL_DIR / "stock_filter_qfq_daily.parquet"
OUTPUT = DERIVED_FINAL_DIR / "all_a_equal_weight_index_current.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--base-year", type=int, default=2020)
    parser.add_argument("--minimum-history", type=int, default=250)
    parser.add_argument("--min-eligible-universe", type=int, default=1000)
    parser.add_argument("--min-latest-coverage-pct", type=float, default=90.0)
    parser.add_argument("--min-latest-relative-universe", type=float, default=0.8)
    args = parser.parse_args()
    frame = pd.read_parquet(args.source, columns=["date", "market", "symbol", "close"])
    payload = build_all_a_equal_weight_index(
        frame, base_year=args.base_year, minimum_history=args.minimum_history,
        min_eligible_universe=args.min_eligible_universe,
        min_latest_coverage_pct=args.min_latest_coverage_pct,
        min_latest_relative_universe=args.min_latest_relative_universe,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=args.output.parent,
                               prefix=".all-a-equal-weight-", suffix=".json", delete=False) as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            temporary = Path(handle.name)
        os.replace(temporary, args.output)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
    print(json.dumps({"ok": True, "output": str(args.output),
                      "as_of_date": payload["as_of_date"],
                      "history_days": len(payload["history"]),
                      "index_value": payload["summary"]["index_value"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
