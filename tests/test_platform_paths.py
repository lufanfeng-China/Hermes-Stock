from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path


def test_windows_defaults_use_c_drive_tongdaxin_layout() -> None:
    from app.platform_paths import resolve_platform_paths

    paths = resolve_platform_paths(
        project_root=Path("C:/StockSystem/Project-Hermes-Stock"),
        environ={},
        os_name="nt",
        home=Path("C:/Users/TestUser"),
    )

    assert paths.project_root == Path("C:/StockSystem/Project-Hermes-Stock")
    assert paths.data_dir == Path("C:/StockSystem/Project-Hermes-Stock/data")
    assert paths.tdx_install_dir == Path("C:/new_tdx64")
    # mootdx Reader.factory expects the installation root and appends vipdoc.
    assert paths.tdx_daily_dir == Path("C:/new_tdx64")
    assert paths.tdx_qfq_export_dir == Path("C:/new_tdx64/T0002/export")
    assert paths.tdx_cw_dir == Path("C:/new_tdx64/vipdoc/cw")
    assert paths.tdx_blocknew_dir == Path("C:/new_tdx64/T0002/blocknew")
    assert paths.tdx_hq_cache_dir == Path("C:/new_tdx64/T0002/hq_cache")
    assert paths.tdx_signals_dir == Path("C:/new_tdx64/T0002/signals")
    assert paths.output_dir == Path("C:/StockSystem/output")
    assert paths.kronos_root is None


def test_posix_defaults_preserve_old_wsl_daily_layout_without_username_literal() -> None:
    from app.platform_paths import resolve_platform_paths

    home = Path("/home/example-user")
    paths = resolve_platform_paths(
        project_root=home / "Project-Hermes-Stock",
        environ={},
        os_name="posix",
        home=home,
    )

    assert paths.data_dir == home / "Project-Hermes-Stock/data"
    assert paths.tdx_install_dir == Path("/mnt/c/new_tdx64")
    assert paths.tdx_daily_dir == home / "tdx_data"
    assert paths.tdx_qfq_export_dir == Path("/mnt/c/new_tdx64/T0002/export")
    assert paths.tdx_cw_dir == home / "tdx_data/vipdoc/cw"
    assert paths.tdx_blocknew_dir == home / "tdx_data/T0002/blocknew"
    assert paths.tdx_hq_cache_dir == home / "tdx_data/T0002/hq_cache"
    assert paths.tdx_signals_dir == home / "tdx_data/T0002/signals"
    assert paths.output_dir == home / "output"
    assert "lufanfeng" not in "\n".join(str(value) for value in paths.__dict__.values())
    assert "Sky.Lu" not in "\n".join(str(value) for value in paths.__dict__.values())


def test_environment_overrides_every_external_path() -> None:
    from app.platform_paths import resolve_platform_paths

    environ = {
        "HERMES_STOCK_DATA_DIR": "D:/project-data",
        "HERMES_STOCK_TDX_INSTALL_DIR": "D:/tdx",
        "HERMES_STOCK_TDX_DAILY_DIR": "D:/daily",
        "HERMES_STOCK_TDX_QFQ_EXPORT_DIR": "D:/qfq",
        "HERMES_STOCK_TDX_CW_DIR": "D:/cw-modern",
        "TDX_CW_DIR": "D:/cw-legacy",
        "HERMES_STOCK_OUTPUT_DIR": "D:/output",
        "HERMES_STOCK_KRONOS_ROOT": "D:/Kronos",
    }

    paths = resolve_platform_paths(
        project_root=Path("C:/project"),
        environ=environ,
        os_name="nt",
        home=Path("C:/Users/TestUser"),
    )

    assert paths.data_dir == Path("D:/project-data")
    assert paths.tdx_install_dir == Path("D:/tdx")
    assert paths.tdx_daily_dir == Path("D:/daily")
    assert paths.tdx_qfq_export_dir == Path("D:/qfq")
    assert paths.tdx_cw_dir == Path("D:/cw-modern")
    assert paths.tdx_blocknew_dir == Path("D:/tdx/T0002/blocknew")
    assert paths.tdx_hq_cache_dir == Path("D:/tdx/T0002/hq_cache")
    assert paths.output_dir == Path("D:/output")
    assert paths.kronos_root == Path("D:/Kronos")


def test_legacy_tdx_cw_dir_is_used_only_when_modern_name_is_absent() -> None:
    from app.platform_paths import resolve_platform_paths

    paths = resolve_platform_paths(
        project_root=Path("C:/project"),
        environ={"TDX_CW_DIR": "C:/legacy-cw"},
        os_name="nt",
        home=Path("C:/Users/TestUser"),
    )

    assert paths.tdx_cw_dir == Path("C:/legacy-cw")


def test_blank_environment_values_fall_back_to_platform_defaults() -> None:
    from app.platform_paths import resolve_platform_paths

    paths = resolve_platform_paths(
        project_root=Path("C:/project"),
        environ={
            "HERMES_STOCK_TDX_INSTALL_DIR": "   ",
            "HERMES_STOCK_KRONOS_ROOT": "",
        },
        os_name="nt",
        home=Path("C:/Users/TestUser"),
    )

    assert paths.tdx_install_dir == Path("C:/new_tdx64")
    assert paths.kronos_root is None


def test_config_exports_resolved_paths_and_active_interpreter(monkeypatch, tmp_path: Path) -> None:
    names = (
        "HERMES_STOCK_DATA_DIR",
        "HERMES_STOCK_TDX_DAILY_DIR",
        "HERMES_STOCK_TDX_QFQ_EXPORT_DIR",
        "HERMES_STOCK_TDX_CW_DIR",
    )
    previous = {name: os.environ.get(name) for name in names}
    monkeypatch.setenv("HERMES_STOCK_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("HERMES_STOCK_TDX_DAILY_DIR", str(tmp_path / "daily"))
    monkeypatch.setenv("HERMES_STOCK_TDX_QFQ_EXPORT_DIR", str(tmp_path / "qfq"))
    monkeypatch.setenv("HERMES_STOCK_TDX_CW_DIR", str(tmp_path / "cw"))

    import app.config as config

    config = importlib.reload(config)
    try:
        assert config.DATA_DIR == tmp_path / "data"
        assert config.TDX_DAILY_DIR == tmp_path / "daily"
        assert config.TONGDAXIN_DIR == str(tmp_path / "daily")
        assert config.TDX_QFQ_EXPORT_DIR == tmp_path / "qfq"
        assert config.TDX_CW_DIR == tmp_path / "cw"
        assert config.TDX_SIGNALS_DIR == config.PLATFORM_PATHS.tdx_signals_dir
        assert config.TONGDAXIN_PYTHON == sys.executable
    finally:
        for name, value in previous.items():
            if value is None:
                monkeypatch.delenv(name, raising=False)
            else:
                monkeypatch.setenv(name, value)
        importlib.reload(config)
