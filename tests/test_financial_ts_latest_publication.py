"""Atomic, regular-file publication for financial_ts/latest.parquet."""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _builder(tmp_path: Path):
    config = ModuleType("app.config")
    setattr(config, "DATA_DIR", tmp_path / "data")
    setattr(config, "TDX_CW_DIR", tmp_path / "tdx-cw")
    setattr(config, "TONGDAXIN_PYTHON", sys.executable)
    spec = importlib.util.spec_from_file_location(
        "financial_ts_builder_publication_test",
        ROOT / "scripts" / "financial_ts_builder.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get("app.config")
    sys.modules["app.config"] = config
    try:
        spec.loader.exec_module(module)
    finally:
        if previous is None:
            sys.modules.pop("app.config", None)
        else:
            sys.modules["app.config"] = previous
    return module


@pytest.fixture(scope="module")
def builder(tmp_path_factory):
    return _builder(tmp_path_factory.mktemp("financial-ts-builder-module"))


def _temporary_publication_files(folder: Path) -> list[Path]:
    return list(folder.glob(".latest.parquet.*.tmp"))


def test_publish_latest_is_regular_file_with_exact_source_bytes(builder, tmp_path):
    folder = tmp_path / "warehouse"
    folder.mkdir()
    source = folder / "2026Q3.parquet"
    latest = folder / "latest.parquet"
    source.write_bytes(b"PAR1-new-quarter-content-PAR1")
    latest.write_bytes(b"old-latest")

    with patch.object(builder.tempfile, "mkstemp", wraps=tempfile.mkstemp) as make_temp, \
         patch.object(builder.os, "replace", wraps=os.replace) as replace, \
         patch.object(builder.os, "fsync", wraps=os.fsync) as fsync:
        published = builder.publish_latest_parquet(source, latest)

    assert published == latest
    assert latest.is_file()
    assert not latest.is_symlink()
    assert latest.read_bytes() == source.read_bytes()
    assert Path(make_temp.call_args.kwargs["dir"]) == folder
    temp_arg, destination_arg = replace.call_args.args
    assert Path(temp_arg).parent == folder
    assert Path(destination_arg) == latest
    assert fsync.call_count >= 1
    assert _temporary_publication_files(folder) == []


def test_copy_failure_preserves_previous_latest_and_removes_temp(builder, tmp_path):
    source = tmp_path / "2026Q3.parquet"
    latest = tmp_path / "latest.parquet"
    source.write_bytes(b"new")
    latest.write_bytes(b"trusted-old")

    with patch.object(builder.shutil, "copyfileobj", side_effect=OSError("copy failed")):
        with pytest.raises(OSError, match="copy failed"):
            builder.publish_latest_parquet(source, latest)

    assert latest.read_bytes() == b"trusted-old"
    assert _temporary_publication_files(tmp_path) == []


def test_replace_failure_preserves_previous_latest_and_removes_temp(builder, tmp_path):
    source = tmp_path / "2026Q3.parquet"
    latest = tmp_path / "latest.parquet"
    source.write_bytes(b"new")
    latest.write_bytes(b"trusted-old")

    with patch.object(builder.os, "replace", side_effect=OSError("replace failed")):
        with pytest.raises(OSError, match="replace failed"):
            builder.publish_latest_parquet(source, latest)

    assert latest.read_bytes() == b"trusted-old"
    assert _temporary_publication_files(tmp_path) == []


def test_repeated_publication_of_same_quarter_is_safe(builder, tmp_path):
    source = tmp_path / "2026Q3.parquet"
    latest = tmp_path / "latest.parquet"
    source.write_bytes(b"same-quarter")

    builder.publish_latest_parquet(source, latest)
    first = latest.read_bytes()
    builder.publish_latest_parquet(source, latest)

    assert first == latest.read_bytes() == source.read_bytes()
    assert not latest.is_symlink()
    assert _temporary_publication_files(tmp_path) == []


def test_force_cleanup_keeps_latest_until_new_publication():
    source = (ROOT / "scripts" / "financial_ts_builder.py").read_text(encoding="utf-8")

    assert 'existing.name == "latest.parquet"' in source
    assert ".symlink_to(" not in source
