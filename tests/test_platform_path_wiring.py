from __future__ import annotations

import ast
import importlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import app.config as config

ROOT = Path(__file__).resolve().parents[1]
IN_SCOPE_PATH_CONSUMERS = (
    "app/handler.py",
    "app/search/index.py",
    "app/tdx/kline.py",
    "app/stock_filter.py",
    "app/stock_filter_scope.py",
    "app/wyckoff_snapshot.py",
    "app/relative_valuation/daily_pe_percentile.py",
    "app/industry/heatmap.py",
    "app/archive/jobs.py",
    "app/pipeline/commands.py",
    "app/pipeline/runner.py",
    "scripts/sync_tdx_qfq_exports.py",
    "scripts/parse_industry_dataset.py",
    "scripts/build_concept_temperature.py",
    "scripts/build_macd_signals.py",
    "scripts/refresh_rps_daily.py",
    "scripts/build_stock_filter_pe_percentile_snapshot.py",
    "scripts/update_financial_ts.py",
    "scripts/financial_ts_builder.py",
)
FORBIDDEN_LITERAL = re.compile(
    r"/home/lufanfeng|/mnt/c/new_tdx64|Sky\.Lu|\.venvs/moontdx-china-stock-data"
)
FORBIDDEN_APP_DATA_PATH = re.compile(
    r"(?:PROJECT_ROOT|ROOT)\s*/\s*['\"]data['\"]"
    r"|Path\(PROJECT_ROOT\)\s*/\s*['\"]data['\"]"
    r"|Path\(['\"]data/"
    r"|Path\(__file__\)[^\n]*/\s*['\"]data(?:/|['\"])"
)


def _registered_script_paths() -> tuple[str, ...]:
    source = (ROOT / "app/pipeline/commands.py").read_text(encoding="utf-8")
    return tuple(
        sorted(
            {
                f"scripts/{match.group(1)}"
                for node in ast.walk(ast.parse(source))
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
                for match in [re.search(r"scripts/([A-Za-z0-9_]+\.py)", node.value)]
                if match is not None
            }
        )
    )


def test_in_scope_consumers_have_no_machine_specific_literals() -> None:
    failures: list[str] = []
    for relative in IN_SCOPE_PATH_CONSUMERS:
        path = ROOT / relative
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if FORBIDDEN_LITERAL.search(line):
                failures.append(f"{relative}:{number}: {line.strip()}")

    assert failures == []


def test_application_data_paths_use_central_platform_exports() -> None:
    failures: list[str] = []
    for path in sorted((ROOT / "app").rglob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if FORBIDDEN_APP_DATA_PATH.search(line):
                failures.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")

    assert failures == []


def test_registered_update_scripts_use_central_data_paths() -> None:
    failures: list[str] = []
    for relative in _registered_script_paths():
        path = ROOT / relative
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if FORBIDDEN_APP_DATA_PATH.search(line):
                failures.append(f"{relative}:{number}: {line.strip()}")

    assert failures == []


def test_registered_script_defaults_follow_isolated_data_dir(tmp_path: Path) -> None:
    module_names = [relative.removesuffix(".py").replace("/", ".") for relative in _registered_script_paths()]
    script = f"""
import importlib
import json
from pathlib import Path

production = Path({str(ROOT / 'data')!r}).resolve()
failures = []
for module_name in {module_names!r}:
    module = importlib.import_module(module_name)
    for name, value in vars(module).items():
        if not isinstance(value, Path):
            continue
        resolved = value.resolve()
        if resolved == production or resolved.is_relative_to(production):
            failures.append(f"{{module_name}}.{{name}}={{value}}")
print(json.dumps(failures, ensure_ascii=False))
"""
    env = dict(os.environ)
    env["HERMES_STOCK_DATA_DIR"] = str(tmp_path)
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert json.loads(result.stdout.splitlines()[-1]) == []


def test_application_modules_reuse_central_path_exports() -> None:
    from app.archive import jobs
    from app.industry import heatmap
    from app.pipeline import commands, runner
    from app.tdx import kline
    from app import stock_filter

    assert stock_filter.ROOT == config.PROJECT_ROOT
    assert stock_filter.FINAL == config.DERIVED_FINAL_DIR
    assert commands.TONGDAXIN_PYTHON == sys.executable == config.TONGDAXIN_PYTHON
    assert commands.TONGDAXIN_DIR == config.TONGDAXIN_DIR
    assert runner.TONGDAXIN_PYTHON == config.TONGDAXIN_PYTHON
    assert heatmap.TONGDAXIN_PYTHON == config.TONGDAXIN_PYTHON
    assert heatmap.TONGDAXIN_DIR == config.TONGDAXIN_DIR
    assert jobs.TONGDAXIN_PYTHON == config.TONGDAXIN_PYTHON
    assert jobs.TONGDAXIN_DIR == config.TONGDAXIN_DIR
    assert jobs.TDXHY_PATH == config.TDX_HQ_CACHE_DIR / "tdxhy.cfg"
    assert jobs.EXTERN_SYS_PATH == config.TDX_SIGNALS_DIR / "extern_sys.txt"
    assert kline.TONGDAXIN_PYTHON == config.TONGDAXIN_PYTHON
    assert kline.TONGDAXIN_DIR == str(config.TDX_INSTALL_DIR)


def test_registered_script_defaults_reuse_central_path_exports() -> None:
    modules = {
        name: importlib.import_module(name)
        for name in (
            "scripts.sync_tdx_qfq_exports",
            "scripts.build_concept_temperature",
            "scripts.build_macd_signals",
            "scripts.refresh_rps_daily",
            "scripts.build_stock_filter_pe_percentile_snapshot",
            "scripts.update_financial_ts",
        )
    }

    assert modules["scripts.sync_tdx_qfq_exports"].EXPORT_DIR == config.TDX_QFQ_EXPORT_DIR
    assert (
        modules["scripts.build_concept_temperature"].CONCEPT_MAPPING_PATH
        == config.TDX_QFQ_EXPORT_DIR / "概念板块.txt"
    )
    assert modules["scripts.build_macd_signals"].DEFAULT_TDX_DIR == config.TONGDAXIN_DIR
    assert modules["scripts.refresh_rps_daily"].DEFAULT_TDX_DIR == config.TONGDAXIN_DIR
    assert (
        modules["scripts.build_stock_filter_pe_percentile_snapshot"].TDX_DIR
        == config.TDX_INSTALL_DIR
    )
    assert modules["scripts.update_financial_ts"].TDX_CW == config.TDX_CW_DIR

    builder_source = (ROOT / "scripts/financial_ts_builder.py").read_text(encoding="utf-8")
    assert "TDX_CW = TDX_CW_DIR" in builder_source
    assert "PYTHON_TDX = TONGDAXIN_PYTHON" in builder_source
