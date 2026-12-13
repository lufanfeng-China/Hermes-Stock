"""Commands for the daily-data update workbench."""
import importlib
import subprocess
import sys
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from threading import Thread

from app.config import DERIVED_FINAL_DIR, PROJECT_ROOT, TONGDAXIN_DIR, TONGDAXIN_PYTHON
from app.platform_process import run_process

DEFAULT_SYMBOL = "601600"


DATA_UPDATE_SEQUENCES: list[dict[str, str]] = [
    {
        'id': 'independent',
        'name': '独立发布任务',
        'description': '任务互不消费彼此产物；单项失败后继续执行后续任务。',
        'failure_policy': 'continue',
    },
    {
        'id': 'financial_sector',
        'name': '银行 / 证券外部财报',
        'description': '逐股更新外部监管证据，再构建银行/证券专用健康快照。',
        'failure_policy': 'dependency_skip',
    },
    {
        'id': 'dependent',
        'name': '关联数据更新',
        'description': '按依赖顺序执行；失败只跳过其后代，其他分支继续。',
        'failure_policy': 'dependency_skip',
    },
]


_TASK_SPECS: dict[str, list[dict[str, object]]] = {
    'independent': [
        {'id': 'rebuild_macd_signals', 'name': '重建 MACD信号', 'desc': '全市场MACD二次金叉/金叉转强/背离信号检测', 'depends_on': []},
        {'id': 'build_concept_temperature', 'name': '构建概念温度快照', 'desc': '读通达信概念板块 + 前复权日线，逐窗口计算概念温度、连续天数与热度序列', 'depends_on': []},
        {'id': 'build_industry_temperature', 'name': '构建二级行业温度快照', 'desc': '使用申万二级行业成分计算行业温度、连续天数与热度序列', 'depends_on': []},
        {'id': 'build_wyckoff_snapshot', 'name': '更新威科夫量价事件快照', 'desc': '按最新交易日增量更新六类威科夫事件及确认/失效状态', 'depends_on': []},
    ],
    'financial_sector': [
        {'id': 'update_financial_sector_external', 'name': '更新银行/证券外部财报字段', 'desc': '逐股发现巨潮年报、季报和第三支柱报告，提取监管字段并保存逐股状态', 'depends_on': []},
        {'id': 'build_financial_sector_health_snapshot', 'name': '构建银行/证券专用健康快照', 'desc': '合并通达信财报与已验证监管证据，生成银行/证券专用年度分和季报分', 'depends_on': ['update_financial_sector_external']},
    ],
    'dependent': [
        {'id': 'sync_tdx_qfq_exports', 'name': '接入并核验前复权日K线', 'desc': '读取通达信 T0002/export 前复权日线，写入覆盖范围审计清单', 'depends_on': []},
        {'id': 'refresh_industry_membership', 'name': '刷新行业归属（申万二级）', 'desc': '解析通达信行业配置并重建行业归属快照', 'depends_on': []},
        {'id': 'build_stock_filter_qfq_daily', 'name': '重建股票筛选前复权日线', 'desc': '从本地前复权导出重建股票筛选 OHLCV 日线', 'depends_on': ['sync_tdx_qfq_exports']},
        {'id': 'build_stock_filter_market_snapshot', 'name': '构建股票筛选行情快照', 'desc': '预计算每股价格、换手率、量价信号与周/月趋势', 'depends_on': ['build_stock_filter_qfq_daily']},
        {'id': 'build_all_a_equal_weight_index', 'name': '重建全A等权指数', 'desc': '重建全A每日等权指数、均线、回撤、趋势与牛熊环境', 'depends_on': ['build_stock_filter_qfq_daily']},
        {'id': 'build_market_relative_strength', 'name': '重建相对大盘强弱（MRS）', 'desc': '构建全A等权基准下的20/40/60/120日相对强弱与抗跌度', 'depends_on': ['build_stock_filter_qfq_daily']},
        {'id': 'update_financial_ts', 'name': '更新财报时序库', 'desc': '检测通达信本地财报更新并增量追加到 Parquet 仓库', 'depends_on': []},
        {'id': 'build_strict_financial_health_snapshot', 'name': '重建股票筛选季报快照', 'desc': '逐股使用最近一期已披露季报构建严格财务健康快照', 'depends_on': ['update_financial_ts']},
        {'id': 'build_financial_health_peer_snapshot', 'name': '增量更新行业财务健康度快照', 'desc': '按统一财务锚点发布全市场财务健康同业快照', 'depends_on': ['update_financial_ts']},
        {'id': 'build_financial_snapshot', 'name': '构建财务快照', 'desc': '基于最新财报生成全市场六维评分快照', 'depends_on': ['update_financial_ts']},
        {'id': 'build_industry_metric_snapshot', 'name': '构建行业财务指标同业快照', 'desc': '基于严格财务快照与行业归属发布同业指标分区快照', 'depends_on': ['build_strict_financial_health_snapshot', 'refresh_industry_membership']},
        {'id': 'build_industry_relative_valuation_snapshot', 'name': '构建行业估值快照', 'desc': '逐行业计算 PE/PS 经验分位及成员估值证据', 'depends_on': ['build_stock_filter_market_snapshot', 'refresh_industry_membership', 'update_financial_ts']},
        {'id': 'build_good_stock_financial_snapshot', 'name': '构建好股低估专用财报快照', 'desc': '使用本地财报时序库构建逐股最新季度及五年年度证据', 'depends_on': ['update_financial_ts']},
        {'id': 'build_good_stock_undervaluation_current', 'name': '构建好股低估诊断快照', 'desc': '合并前复权行情、好股专用财报与行业估值发布诊断快照', 'depends_on': ['build_good_stock_financial_snapshot', 'build_industry_relative_valuation_snapshot', 'build_stock_filter_market_snapshot']},
        {'id': 'refresh_rps_daily', 'name': '刷新 RPS 数据', 'desc': '仅使用前复权数据计算全市场截面 RPS 并更新历史/当前快照', 'depends_on': ['build_stock_filter_qfq_daily']},
        {'id': 'build_stock_filter_pe_percentile_snapshot', 'name': '构建个股 PE-TTM 五年分位', 'desc': '在行情与财报更新后计算全市场每日 PE 分位', 'depends_on': ['build_stock_filter_market_snapshot', 'update_financial_ts']},
        {'id': 'build_stock_filter_turnover_percentile_snapshot', 'name': '构建换手率一年分位', 'desc': '使用前复权日线、RPS股票池和财报股本计算换手率分位', 'depends_on': ['build_stock_filter_qfq_daily', 'refresh_rps_daily', 'update_financial_ts']},
        {'id': 'build_stock_filter_fundamental_history', 'name': '发布当日历史筛选PIT快照', 'desc': '按公告日截断财报并核对原始价格、前复权行情与市场快照同日', 'depends_on': ['build_stock_filter_qfq_daily', 'build_stock_filter_market_snapshot', 'update_financial_ts']},
        {'id': 'build_swing_snapshot', 'name': '更新波峰波谷走势快照', 'desc': '使用前复权5+5确认与逐股状态判读发布同日全市场快照', 'depends_on': ['build_stock_filter_qfq_daily']},
        {'id': 'build_swing_state_runs', 'name': '更新波峰波谷状态进入日', 'desc': '基于同日完整波峰波谷快照计算新进入状态', 'depends_on': ['build_swing_snapshot']},
    ],
}


def _task_enabled(task_id: str) -> bool:
    """Keep Wyckoff manually available but out of native-Windows daily runs."""
    return not (sys.platform == 'win32' and task_id == 'build_wyckoff_snapshot')


def data_update_task_specs() -> dict[str, list[dict[str, object]]]:
    return {
        sequence_id: [dict(task) for task in tasks if _task_enabled(str(task['id']))]
        for sequence_id, tasks in _TASK_SPECS.items()
    }


def data_update_task_spec_map() -> dict[str, dict[str, object]]:
    return {str(task['id']): dict(task) for tasks in _TASK_SPECS.values() for task in tasks}



def _latest_trading_day_for_refresh() -> str | None:
    try:
        search_index = importlib.import_module('app.search.index')
        snapshot = search_index._load_latest_daily_snapshot('sh', DEFAULT_SYMBOL)
        trading_day = str(snapshot.get('trading_day') or '').strip()
        if trading_day:
            return trading_day
    except Exception:
        return None
    return None


@lru_cache(maxsize=1)
def _latest_minute_trading_day() -> str | None:
    """Return the newest locally available 1-minute date for the archive symbol.

    Daily snapshots can be newer than the locally synced minute files.  The
    archive requires complete minute bars, so it must not run ahead of this
    source.
    """
    script = (
        'from mootdx.reader import Reader; '
        f'r=Reader.factory(market="std", tdxdir=r"{TONGDAXIN_DIR}"); '
        f'f=r.minute(symbol="{DEFAULT_SYMBOL}", suffix=1); '
        'print(f.index.max().date().isoformat() if not f.empty else "")'
    )
    try:
        result = run_process(
            [TONGDAXIN_PYTHON, '-c', script],
            cwd=PROJECT_ROOT,
            timeout=60,
        )
        latest_day = result.stdout.strip()
        return latest_day if result.returncode == 0 and latest_day else None
    except (OSError, subprocess.SubprocessError):
        return None


def archive_daily_is_ready(trading_day: str | None) -> bool:
    """Whether local minute data covers the day requested by archive_daily."""
    latest_minute_day = _latest_minute_trading_day()
    return bool(trading_day and latest_minute_day and latest_minute_day >= trading_day)


def clear_runtime_data_caches() -> None:
    module_names = [
        'app.search.index',
        'app.stock_filter',
        'app.market_relative_strength',
        'app.relative_valuation.data_loader',
        'app.relative_valuation.history',
        'app.financial.reports',
        'app.financial.health_peer_snapshot',
        'app.undervaluation.service',
    ]
    for module_name in module_names:
        try:
            module = importlib.import_module(module_name)
        except Exception:
            continue
        for attr_name in dir(module):
            attr = getattr(module, attr_name, None)
            cache_clear = getattr(attr, 'cache_clear', None)
            if callable(cache_clear):
                try:
                    cache_clear()
                except Exception:
                    continue



def _data_update_commands(
    trading_day: str | None,
    retry_failed: bool = False,
    *,
    include_daily_disabled: bool = False,
) -> list[tuple[str, list[str]]]:
    if retry_failed:
        commands = [
            ('update_financial_sector_external', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/update_financial_sector_external.py')]),
            ('build_financial_sector_health_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_financial_sector_health_snapshot.py')]),
            ('build_strict_financial_health_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_strict_financial_health_snapshot.py')]),
            ('build_industry_metric_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_industry_metric_snapshot.py')]),
            (
                'build_industry_relative_valuation_snapshot',
                [
                    TONGDAXIN_PYTHON,
                    str(PROJECT_ROOT / 'scripts/build_industry_relative_valuation_snapshot.py'),
                    '--reuse-existing-complete',
                ],
            ),
            ('build_good_stock_financial_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_good_stock_financial_snapshot.py')]),
            ('build_good_stock_undervaluation_current', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_good_stock_undervaluation_current.py')]),
            ('build_stock_filter_pe_percentile_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_stock_filter_pe_percentile_snapshot.py')]),
            ('build_stock_filter_turnover_percentile_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_stock_filter_turnover_percentile_snapshot.py')]),
            ('build_stock_filter_fundamental_history', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_stock_filter_fundamental_history.py'), '--latest-trading-day']),
            # 慢任务失败时只重跑自身；重试子集也保持与全量链一致的末尾顺序。
            ('build_swing_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_swing_snapshot.py')]),
            ('build_swing_state_runs', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_swing_state_runs.py')]),
            ('build_concept_temperature', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_concept_temperature.py')]),
            ('build_industry_temperature', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_concept_temperature.py'), '--scope', 'industry']),
            ('build_wyckoff_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_wyckoff_snapshot.py')]),
            ('build_all_a_equal_weight_index', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_all_a_equal_weight_index.py')]),
        ]
        return [
            (task_id, command)
            for task_id, command in commands
            if include_daily_disabled or _task_enabled(task_id)
        ]
    commands: list[tuple[str, list[str]]] = [
        # The workbench deliberately excludes archive_daily: that legacy archive
        # builds 1-minute/15-minute artifacts for a single symbol, while current
        # production indicators are daily-bar and financial-data based.
        ('sync_tdx_qfq_exports', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/sync_tdx_qfq_exports.py')]),
        # 行业归属（通达信 tdxhy.cfg → 申万二级行业）必须早于行业温度、行业指标与
        # 筛选页行业列，否则这些产物会用上一次的行业划分。解析只要几秒。
        (
            'refresh_industry_membership',
            [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/parse_industry_dataset.py')]
            + (['--trading-day', trading_day] if trading_day else []),
        ),
        ('build_stock_filter_qfq_daily', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_stock_filter_qfq_daily.py')]),
        # Derived once during data maintenance so /api/stock-filter never groups 12M daily rows.
        ('build_stock_filter_market_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_stock_filter_market_snapshot.py')]),
        ('build_all_a_equal_weight_index', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_all_a_equal_weight_index.py')]),
        ('build_market_relative_strength', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_market_relative_strength.py')]),
        ('update_financial_ts', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/update_financial_ts.py')]),
        # 银行/证券监管字段来自巨潮年报、季报和第三支柱报告；逐股隔离失败并持久化状态，
        # 成功股票立即进入各股最新财报口径，失败股票保留上一可信结果并可单股重试。
        ('update_financial_sector_external', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/update_financial_sector_external.py')]),
        ('build_financial_sector_health_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_financial_sector_health_snapshot.py')]),
        # 股票筛选页的当季健康直接读这份快照。它必须紧跟财报仓库和金融外部数据更新重建，否则
        # 新披露的季报永远进不了页面（曾经整整一季停在 2026Q2）。每只股票各自
        # 取最近一期已披露季报，季报缺失不影响是否入库。
        ('build_strict_financial_health_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_strict_financial_health_snapshot.py')]),
        ('build_financial_health_peer_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_financial_health_peer_snapshot.py')]),
        ('build_financial_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_financial_snapshot_from_warehouse.py'), 'latest']),
        # Snapshot-only source for stock-analysis industry peer dialogs.  It is
        # independently runnable/retryable and never blocks technical tasks.
        ('build_industry_metric_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_industry_metric_snapshot.py')]),
        ('build_industry_relative_valuation_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_industry_relative_valuation_snapshot.py')]),
        # Independent local-only good-stock publications; never overwrite legacy financial rankings.
        ('build_good_stock_financial_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_good_stock_financial_snapshot.py')]),
        ('build_good_stock_undervaluation_current', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_good_stock_undervaluation_current.py')]),
        # Incrementally recompute from the last published RPS day through the current QFQ day.
        ('refresh_rps_daily', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/refresh_rps_daily.py')]),
        # 原始日线 + 最新已披露财报构建自身每日 PE 分位；QFQ/RPS 与原始价日期不一致时拒绝发布。
        ('build_stock_filter_pe_percentile_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_stock_filter_pe_percentile_snapshot.py')]),
        # 股本缺证时只使用交易日已公告财报；全市场换手率分位单独发布、失败不覆盖旧值。
        ('build_stock_filter_turnover_percentile_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_stock_filter_turnover_percentile_snapshot.py')]),
        # PIT 当日文件在财报、前复权行情及换手输入就绪后发布；脚本在启动时校验源日期，
        # 已发布同版本日期则复用，不使用链首可能过期的 trading_day。
        ('build_stock_filter_fundamental_history', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_stock_filter_fundamental_history.py'), '--latest-trading-day']),
        (
            'rebuild_macd_signals',
            [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_macd_signals.py'),
             '--tdxdir', TONGDAXIN_DIR],
        ),
        # 已确认峰谷因果式v5独立快照；不更改旧生命周期分类器，筛选仅读同日完整发布。
        ('build_swing_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_swing_snapshot.py')]),
        # 同日v5结构状态的连续区间证据；从刚发布的完整波峰波谷快照取日期，
        # 不得沿用链首日期；失败独立重试，不现场扫描筛选请求。
        ('build_swing_state_runs', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_swing_state_runs.py')]),
        # 概念温度快照：读通达信 概念板块.txt + QFQ 日线，逐窗口(3/5/10/20/60)算温度、
        # 连续天数与热度序列。单次 10-40 分钟，故排在流水线尾段：只写
        # dataset_concept_temperature_current.json，没有任何后续任务读它，
        # 失败不影响前面每一步，可单独重跑。
        ('build_concept_temperature', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_concept_temperature.py')]),
        # 行业温度与概念温度同一算法、不同成分来源（申万二级行业）。同样排在尾段,
        # 产物只被行业榜单读取,失败不影响前面每一步,可单独重跑。
        ('build_industry_temperature', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_concept_temperature.py'), '--scope', 'industry']),
        # 全市场前复权威科夫事件只写独立的版本化快照；完成其他产物后最后运行，
        # 避免耗时扫描阻断上游；失败可单独重试。
        ('build_wyckoff_snapshot', [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/build_wyckoff_snapshot.py')]),

        # Optional: Kronos AI prediction (CPU ~10s/stock, 5000 stocks ~14 hours)
        # Uncomment to enable daily AI prediction rebuild:
        # (
        #     'rebuild_kronos_prediction',
        #     [TONGDAXIN_PYTHON, str(PROJECT_ROOT / 'scripts/predict_kronos.py'),
        #      '--tdxdir', TONGDAXIN_DIR],
        # ),
    ]
    return [
        (task_id, command)
        for task_id, command in commands
        if include_daily_disabled or _task_enabled(task_id)
    ]


def _data_update_commands_for_sequence(
    sequence_id: str,
    trading_day: str | None,
) -> list[tuple[str, list[str]]]:
    if sequence_id not in _TASK_SPECS:
        raise ValueError(f'unsupported data update sequence: {sequence_id}')
    command_map = dict(_data_update_commands(trading_day))
    selected: list[tuple[str, list[str]]] = []
    for task in data_update_task_specs()[sequence_id]:
        task_id = str(task['id'])
        command = command_map.get(task_id)
        if command is None:
            raise KeyError(f'missing command for registered data update task: {task_id}')
        selected.append((task_id, command))
    return selected

