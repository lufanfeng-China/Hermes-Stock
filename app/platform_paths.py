"""Cross-platform external path resolution for Project-Hermes-Stock."""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PlatformPaths:
    project_root: Path
    data_dir: Path
    tdx_install_dir: Path
    tdx_daily_dir: Path
    tdx_qfq_export_dir: Path
    tdx_cw_dir: Path
    tdx_blocknew_dir: Path
    tdx_hq_cache_dir: Path
    tdx_signals_dir: Path
    output_dir: Path
    kronos_root: Path | None


def _path_value(environ: Mapping[str, str], name: str) -> Path | None:
    value = str(environ.get(name) or "").strip()
    return Path(value) if value else None


def resolve_platform_paths(
    *,
    project_root: Path,
    environ: Mapping[str, str] | None = None,
    os_name: str | None = None,
    home: Path | None = None,
) -> PlatformPaths:
    """Resolve project and external data paths without probing the filesystem."""
    values = os.environ if environ is None else environ
    platform_name = os.name if os_name is None else os_name
    home_dir = Path.home() if home is None else Path(home)
    root = Path(project_root)
    is_windows = platform_name == "nt"

    default_install = Path("C:/new_tdx64") if is_windows else Path("/mnt/c/new_tdx64")
    tdx_install = _path_value(values, "HERMES_STOCK_TDX_INSTALL_DIR") or default_install
    # mootdx Reader.factory expects the Tongdaxin installation root and
    # resolves vipdoc/<market>/lday beneath it on every platform.
    default_daily = tdx_install if is_windows else home_dir / "tdx_data"
    tdx_daily = _path_value(values, "HERMES_STOCK_TDX_DAILY_DIR") or default_daily
    tdx_cw = (
        _path_value(values, "HERMES_STOCK_TDX_CW_DIR")
        or _path_value(values, "TDX_CW_DIR")
        or (tdx_install / "vipdoc/cw" if is_windows else tdx_daily / "vipdoc/cw")
    )

    tdx_config_root = tdx_install if is_windows else tdx_daily

    return PlatformPaths(
        project_root=root,
        data_dir=_path_value(values, "HERMES_STOCK_DATA_DIR") or root / "data",
        tdx_install_dir=tdx_install,
        tdx_daily_dir=tdx_daily,
        tdx_qfq_export_dir=(
            _path_value(values, "HERMES_STOCK_TDX_QFQ_EXPORT_DIR")
            or tdx_install / "T0002/export"
        ),
        tdx_cw_dir=tdx_cw,
        tdx_blocknew_dir=tdx_config_root / "T0002/blocknew",
        tdx_hq_cache_dir=tdx_config_root / "T0002/hq_cache",
        tdx_signals_dir=tdx_config_root / "T0002/signals",
        output_dir=(
            _path_value(values, "HERMES_STOCK_OUTPUT_DIR")
            or (Path("C:/StockSystem/output") if is_windows else home_dir / "output")
        ),
        kronos_root=_path_value(values, "HERMES_STOCK_KRONOS_ROOT"),
    )
