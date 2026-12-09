"""Project-wide constants and paths."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from app.platform_paths import PlatformPaths, resolve_platform_paths

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Centralized project and external paths. Filesystem existence is validated only
# by the feature that consumes each path, never during module import.
PLATFORM_PATHS: PlatformPaths = resolve_platform_paths(project_root=PROJECT_ROOT)
DATA_DIR = PLATFORM_PATHS.data_dir
TDX_INSTALL_DIR = PLATFORM_PATHS.tdx_install_dir
TDX_DAILY_DIR = PLATFORM_PATHS.tdx_daily_dir
TDX_QFQ_EXPORT_DIR = PLATFORM_PATHS.tdx_qfq_export_dir
TDX_CW_DIR = PLATFORM_PATHS.tdx_cw_dir
TDX_BLOCKNEW_DIR = PLATFORM_PATHS.tdx_blocknew_dir
TDX_HQ_CACHE_DIR = PLATFORM_PATHS.tdx_hq_cache_dir
TDX_SIGNALS_DIR = PLATFORM_PATHS.tdx_signals_dir
OUTPUT_DIR = PLATFORM_PATHS.output_dir
KRONOS_ROOT = PLATFORM_PATHS.kronos_root

# Compatibility names retained while in-scope callers migrate to the explicit
# path names above. Child project commands always use the active interpreter.
TONGDAXIN_PYTHON = sys.executable
TONGDAXIN_DIR = str(TDX_DAILY_DIR)

WEB_ROOT = PROJECT_ROOT / "web"
DERIVED_FINAL_DIR = DATA_DIR / "derived" / "datasets" / "final"
WATCHLIST_PATH = DATA_DIR / "derived" / "watchlist.json"
CAPITAL_FLOW_CACHE = DATA_DIR / "derived" / "cache" / "capital_flow" / "capital_flow_full.json"

# Defaults
DEFAULT_SYMBOL = "601600"
DEFAULT_HISTORY_LIMIT = 120
DEFAULT_HERMES_MODEL = os.environ.get("HERMES_MODEL", "").strip()
DATA_UPDATE_OUTPUT_TAIL_LINES = 8
