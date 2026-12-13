"""Swing snapshot isolation, date/prefix, immutability and missing-source controls."""
import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from app import swing_snapshot


def _bars(day='2026-10-30'):
    days=pd.date_range('2026-10-26',day,freq='B')
    return pd.DataFrame({'open':[10.]*len(days),'high':[11.]*len(days),
                         'low':[9.]*len(days),'close':[10.]*len(days),
                         'volume':[100.]*len(days)},index=days)


def test_build_sample_prefix_isolation_stale_and_immutable(tmp_path: Path):
    export=tmp_path/'export'; export.mkdir()
    (export/'SH#600000.txt').write_text('real source one')
    (export/'SH#600001.txt').write_text('real source two')
    output=tmp_path/'output'
    source=tmp_path/'sync.json';source.write_text('{}')
    with patch.object(swing_snapshot,'_source_day',return_value='2026-10-30'), \
         patch.object(swing_snapshot,'discover_universe',return_value=[('sh','600000','A'),('sh','600001','B')]), \
         patch.object(swing_snapshot,'load_tdx_qfq_daily',side_effect=lambda code, export_dir: _bars('2026-10-29' if code=='600001' else '2026-10-30')), \
         patch('app.swing_structure.classify',return_value={'state':'上涨突破','reason':'confirmed','bars':5}):
        payload=swing_snapshot.build_snapshot(export,output,sync_manifest=source,limit=2)
        assert payload['coverage']['symbols_total']==2
        assert payload['coverage']['states_current']==1
        assert payload['stocks']['sh:600001']['state'] is None
        assert payload['stocks']['sh:600001']['status']=='stale_qfq'
        assert payload['stocks']['sh:600000']['last_bar_date']=='2026-10-30'
        published=json.loads((output/'swing_structure_v8/2026-10-30.json').read_text(encoding='utf-8'))
        assert published==payload
        assert swing_snapshot.build_snapshot(export,output,sync_manifest=source,limit=2)==payload
        with pytest.raises(ValueError,match='roll'):
            swing_snapshot.build_snapshot(export,output,trading_day='2026-10-29',sync_manifest=source,limit=2)
        with pytest.raises(ValueError,match='stale'):
            swing_snapshot.build_snapshot(export,output,trading_day='2026-10-31',sync_manifest=source,limit=2)
    assert not (output/'.swing_structure.building').exists()


def test_sample_refuses_production_output(tmp_path: Path):
    with patch.object(swing_snapshot,'_source_day',return_value='2026-10-30'):
        with pytest.raises(ValueError,match='isolated'):
            swing_snapshot.build_snapshot(tmp_path,swing_snapshot.DEFAULT_OUTPUT_DIR,limit=1)


def test_immutable_snapshot_ignores_cross_platform_paths_in_parse_errors(tmp_path: Path):
    export=tmp_path/'export'; export.mkdir()
    (export/'SH#600000.txt').write_text('valid source')
    (export/'SH#600001.txt').write_text('empty source')
    output=tmp_path/'output'
    source=tmp_path/'sync.json';source.write_text('{}')
    error_paths=iter([
        '/mnt/c/new_tdx64/T0002/export/SH#600001.txt',
        r'C:\new_tdx64\T0002\export\SH#600001.txt',
    ])

    def load(code, export_dir):
        if code == '600001':
            raise ValueError(f'Tongdaxin QFQ export contains no daily bars: {next(error_paths)}')
        return _bars()

    with patch.object(swing_snapshot,'_source_day',return_value='2026-10-30'), \
         patch.object(swing_snapshot,'discover_universe',return_value=[('sh','600000','A'),('sh','600001','B')]), \
         patch.object(swing_snapshot,'load_tdx_qfq_daily',side_effect=load), \
         patch('app.swing_structure.classify',return_value={'state':'上涨突破','reason':'confirmed','bars':5}):
        first=swing_snapshot.build_snapshot(export,output,sync_manifest=source,limit=2)
        # Simulate the immutable snapshot produced on the former WSL host.
        first['stocks']['sh:600001']['reason'] = (
            'ValueError: Tongdaxin QFQ export contains no daily bars: '
            '/mnt/c/new_tdx64/T0002/export/SH#600001.txt'
        )
        text=json.dumps(first,ensure_ascii=False,separators=(',',':'))
        (output/'swing_structure_v8_current.json').write_text(text,encoding='utf-8')
        (output/'swing_structure_v8/2026-10-30.json').write_text(text,encoding='utf-8')
        second=swing_snapshot.build_snapshot(export,output,sync_manifest=source,limit=2)

    assert second == first
    assert first['stocks']['sh:600001']['status'] == 'parse_error'
    assert first['stocks']['sh:600001']['reason'].endswith('SH#600001.txt')


def test_immutable_snapshot_rejects_non_path_reason_changes_before_posix_path():
    base = {
        'schema_version': swing_snapshot.SCHEMA_VERSION,
        'stocks': {
            'sh:600001': {
                'status': 'parse_error',
                'reason': 'ValueError: prefix/A-detail/mnt/c/export/SH#600001.txt',
            },
        },
    }
    changed = json.loads(json.dumps(base))
    changed['stocks']['sh:600001']['reason'] = (
        'ValueError: prefix/B-detail/C:/new/export/SH#600001.txt'
    )

    assert swing_snapshot._snapshots_equivalent(base, changed) is False
