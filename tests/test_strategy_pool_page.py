from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "web" / "strategy-pool.html"
JS_PATH = ROOT / "web" / "strategy-pool.js"
NAV_PATH = ROOT / "web" / "nav.js"


def test_strategy_pool_page_has_auditable_workbench_contract() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    for token in (
        'id="strategy-select"', 'id="plan-name"', 'id="save-plan"',
        'id="save-as-plan"', 'id="delete-plan"', 'id="recalculate"',
        'id="stock-scope"', 'id="industry-scope-open"', 'id="concept-scope-open"',
        'id="strategy-steps"', 'id="add-step"', 'id="condition-dialog"',
        'id="condition-rows"',
        'id="result-rows"', 'id="pagination"',
    ):
        assert token in html
    for heading in ("股票", "现价", "MRS", "五年健康", "当季健康", "换手分位", "PE-TTM", "波峰波谷结构", "二级行业"):
        assert heading in html
    assert "strategy-pool.js?v=20261130-volume-ma50-ratio-v1" in html


def test_strategy_pool_removes_only_screenshot_marked_copy() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    for text in (
        "先圈定股票范围，再按顺序应用多个筛选步骤。",
        "方案保存：",
        "当前数据：",
        "草稿未保存",
        "大板块、二级行业、概念之间取交集；同类多选取并集。",
        "悬停或聚焦查看完整条件",
    ):
        assert text not in html
    assert "已按最新快照完成累计筛选。" not in script
    assert "本步剔除" not in script
    assert "字段缺失排除" not in script
    for retained in ("累计选股步骤", "股票范围", "筛选步骤", "添加步骤", "查看清单"):
        assert retained in html or retained in script


def test_result_rows_hide_marked_audit_lines_but_keep_hover_and_accessible_evidence() -> None:
    script = JS_PATH.read_text(encoding="utf-8")
    for visible_fragment in (
        "<small>不复权｜",
        "<small>' + esc(model) + '｜' + esc(period) + '</small>",
        "turnover_percentile_1y_as_of || payload.data_as_of) + '</small>",
        "swing.last_bar_date || row.qfq_as_of || '日期未知') + '</small>",
    ):
        assert visible_fragment not in script
    for audit_fragment in (
        "priceAudit", "financialAudit", "turnoverAudit", "structureAudit",
        "title=", "aria-label=",
    ):
        assert audit_fragment in script


def test_initial_scope_uses_compact_single_row_control_layout() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    assert 'class="scope-controls"' in html
    assert ".scope-step{flex-basis:210px;cursor:pointer}" in html
    assert ".filter-steps{display:contents}" in html
    assert ".scope-controls{display:grid;grid-template-columns:auto minmax(160px,1fr)" in html
    assert ".scope-summary{min-width:0;display:flex;align-items:center;flex-wrap:wrap" in html
    assert "@media(max-width:620px)" in html and ".scope-controls{grid-template-columns:1fr}" in html


def test_stock_scope_is_fixed_first_step_inside_each_plan() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    assert '<section class="scope-card"' not in html
    assert 'id="scope-step"' in html
    assert 'id="filter-steps"' in html
    assert html.index('id="scope-step"') < html.index('id="filter-steps"')
    scope_step = html.split('id="scope-step"', 1)[1].split('id="filter-steps"', 1)[0]
    assert '<span class="step-number">1</span>' in scope_step
    assert '股票范围' in scope_step
    assert 'id="scope-step-summary"' in scope_step
    assert 'id="scope-edit"' in scope_step
    assert 'id="stock-scope"' not in scope_step
    assert 'id="scope-view-results"' in scope_step
    assert 'data-move-step' not in scope_step
    assert 'data-copy-step' not in scope_step
    assert 'data-delete-step' not in scope_step
    assert "var SCOPE_STEP_ID = '__scope__';" in script
    assert "state.steps.length + 1" in script
    assert "(index + 2)" in script
    assert "state.scope = deepCopy(plan.scope)" in script
    assert "scope: state.scope, steps: state.steps" in script
    assert "byId('scope-view-results')" in script


def test_scope_step_is_compact_and_opens_full_scope_configuration_dialog() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    scope_step = html.split('id="scope-step"', 1)[1].split('id="filter-steps"', 1)[0]
    assert 'id="scope-step-summary"' in scope_step
    assert 'id="scope-edit"' in scope_step
    assert 'id="stock-scope"' not in scope_step
    assert 'id="industry-scope-open"' not in scope_step
    assert 'id="concept-scope-open"' not in scope_step
    assert 'id="clear-scope"' not in scope_step
    assert '.scope-step{flex-basis:210px' in html
    assert 'id="scope-config-dialog"' in html
    dialog = html.split('id="scope-config-dialog"', 1)[1].split('</dialog>', 1)[0]
    for control in ('id="stock-scope"', 'id="industry-scope-open"', 'id="concept-scope-open"',
                    'id="clear-scope"', 'id="scope-summary"', 'id="scope-config-done"'):
        assert control in dialog
    assert 'function openScopeConfigDialog()' in script
    assert "byId('scope-edit').addEventListener" in script
    assert "byId('scope-step').addEventListener('click'" in script


def test_recalculation_errors_are_visible_and_drafts_stay_bound_to_saved_plans() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    assert 'id="strategy-status"' in html
    assert 'role="status"' in html
    assert 'aria-live="polite"' in html
    assert 'currentPlanId: state.currentPlanId' in script
    assert 'function draftIsCompatible(draft)' in script
    assert "setStatus('存在未完成的筛选步骤" in script
    assert "计算完成：" in script
    assert "草稿条件已过期或不兼容" in script


def test_strategy_evaluation_coalesces_changes_and_preserves_last_success_on_error() -> None:
    script = JS_PATH.read_text(encoding="utf-8")
    assert "evaluationRunning: false" in script
    assert "evaluationQueued: false" in script
    assert "条件已更新，当前计算完成后将自动重算" in script
    assert "async function runEvaluationLoop()" in script
    assert "setEvaluationBusy(true)" in script
    assert "setEvaluationBusy(false)" in script
    evaluate_block = script.split("async function runEvaluationLoop()", 1)[1].split("function financialCell", 1)[0]
    assert "state.evaluation = null" not in evaluate_block
    assert "已保留上次成功结果" in evaluate_block


def test_strategy_pool_uses_reference_workbench_layout_and_live_overview() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    for token in (
        "策略池",
        'class="workbench-grid"', 'class="config-column"',
        'class="overview-panel"', 'id="overview-initial"', 'id="overview-final"',
        'id="overview-step-count"', 'id="overview-condition-count"',
        'id="overview-reduction"', 'id="overview-recalculate"',
        "选股方案", "筛选概览", "选股结果",
    ):
        assert token in html
    for behavior in ("renderOverview", "overview-recalculate", "overview-step-count", "overview-reduction"):
        assert behavior in script
    assert ".workbench-grid{display:grid;grid-template-columns:minmax(0,3.4fr) minmax(280px,1fr)" in html
    assert ".strategy-step.is-selected" in html and "box-shadow" in html
    assert "initial > 0 ? reduction.toFixed(2) + '%' : '-'" in script

    assert "index === 0 ? ' disabled'" in script
    assert "index === state.steps.length - 1 ? ' disabled'" in script


def test_result_data_cells_are_larger_and_centered_except_stock_column() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    assert "#result-rows td:not(.stock-cell){text-align:center;vertical-align:middle;font-size:14px" in html
    assert "#result-rows td:not(.stock-cell) small{font-size:12px" in html
    assert ".stock-cell{text-align:left;vertical-align:top}" in html
    assert "thead th:not(:first-child){text-align:center;vertical-align:middle}" in html
    assert "thead th:not(:first-child) button{width:100%;text-align:center}" in html
    assert "thead th:first-child{text-align:left}" in html
    assert "th,td" in html and "th{position:sticky" in html


def test_strategy_pool_script_wires_real_apis_and_step_interactions() -> None:
    script = JS_PATH.read_text(encoding="utf-8")
    for endpoint in (
        "/api/strategy-pool/capabilities", "/api/strategy-pool/plans",
        "/api/strategy-pool/plans/save", "/api/strategy-pool/plans/delete",
        "/api/strategy-pool/evaluate", "/api/stock-filter/scopes",
    ):
        assert endpoint in script
    for behavior in (
        "dragstart", "dragover", "drop", "moveStep", "copyStep", "deleteStep",
        "openConditionDialog", "applyConditionDialog", "viewStepResults",
        "runSequence", "localStorage", "showModal",
    ):
        assert behavior in script
    assert "selected_step_id" in script
    assert "financial_model_label" in script and "quarterly_period" in script
    assert "byId('result-page-meta').textContent = '第 1 / 1 页'" in script
    assert "byId('pagination').innerHTML = ''" in script


def test_annual_report_period_is_a_capability_driven_select() -> None:
    script = JS_PATH.read_text(encoding="utf-8")
    assert "function requiredOptions(required)" in script
    assert "required === 'annual_period' && options.length" in script
    assert "<select data-cond-index=" in script
    assert "<option value=\"\">-</option>" in script
    assert "required_options" in script


def test_condition_dialog_matches_reference_card_layout_without_losing_multi_condition_controls() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    for token in (
        'class="dialog-shell condition-dialog-shell"',
        'class="dialog-head condition-dialog-head"',
        'class="condition-step-card"', 'id="condition-step-index"',
        'class="condition-builder-card"', '指标/因子',
        'id="condition-rows" class="condition-list"',
        'class="dialog-foot condition-dialog-foot"',
        '设置本步骤的筛选条件，逐步缩小股票范围',
    ):
        assert token in html
    for token in (
        "isNew ? '添加股票筛选步骤' : '编辑股票筛选步骤'",
        "byId('condition-step-index').textContent",
        'class="condition-identity"', 'class="condition-editor"',
        'class="button danger condition-remove"',
    ):
        assert token in script
    assert '#condition-dialog{width:min(1440px,calc(100vw - 32px))' in html
    assert '.condition-row{display:grid;grid-template-columns:minmax(240px,.7fr) minmax(0,1.5fr) auto' in html
    assert '.condition-dialog-body{display:grid;gap:14px;padding:18px 20px 34px' in html
    assert 'scrollbar-gutter:stable' in html
    assert '.condition-editor{display:flex;align-items:end;gap:12px;min-width:0}' in html


def test_strategy_pool_reuses_full_swing_evidence_dialog_and_correct_stock_link() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    for token in (
        'id="swing-chart-dialog"', 'id="swing-chart-svg"', 'id="swing-chart-macd"',
        'data-swing-window="20"', 'data-swing-window="60"', 'data-swing-window="120"',
        'data-swing-window="250"', 'data-swing-window="-1"',
        '/swing-chart.js?v=', '/price-trend-chart.js?v=',
        '波峰波谷 · 前复权K线与峰谷证据', '滚轮缩放、拖动平移',
        '@media(max-height:700px)',
    ):
        assert token in html
    for token in (
        'data-swing-chart="1"', 'showSwingChart', 'SwingChart.chartEvidence',
        "import('./kline-chart.js", 'PriceTrendChart.renderMacd',
        "market=' + encodeURIComponent(row.market)",
        "symbol=' + encodeURIComponent(row.symbol)",
        "name=' + encodeURIComponent(row.stock_name || row.symbol)",
    ):
        assert token in script


def test_strategy_pool_renders_turnover_first_cross_compound_inputs() -> None:
    script = JS_PATH.read_text(encoding="utf-8")
    for token in (
        "turnover_percentile_1y_cross_n: '分位上穿N（0–100）'",
        "turnover_percentile_1y_first_m: 'M交易日内首次（1–250）'",
        "turnover_percentile_1y_cross_n: ' min=\"0\" max=\"100\" step=\"0.1\"'",
        "turnover_percentile_1y_first_m: ' min=\"1\" max=\"250\" step=\"1\"'",
    ):
        assert token in script


def test_strategy_pool_renders_volume_ma50_ratio_column_and_sort() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    assert '<option value="volume_ma50_ratio">缩量比</option>' in html
    assert '<th><button data-sort="volume_ma50_ratio">缩量比</button></th>' in html
    assert 'volumeMa50RatioCell(row)' in script
    assert 'row.volume_ma50' in script
    assert 'row.volume_current' in script
    assert 'colspan="15"' in html
    assert 'colspan="15"' in script


def test_strategy_pool_renders_up_down_volume_ratio_column_and_sort() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    assert '<option value="up_down_volume_ratio_50">涨跌量比50</option>' in html
    assert '<th><button data-sort="up_down_volume_ratio_50">涨跌量比50</button></th>' in html
    assert 'row.up_down_volume_ratio_50' in script
    assert 'row.up_volume_sum_50' in script
    assert 'row.down_volume_sum_50' in script
    assert '<option value="up_down_volume_ratio_20">涨跌量比20</option>' in html
    assert '<th><button data-sort="up_down_volume_ratio_20">涨跌量比20</button></th>' in html
    assert 'row.up_down_volume_ratio_20' in script
    assert 'row.up_volume_max_removed_22' in script
    assert 'row.down_volume_max_removed_22' in script
    assert 'colspan="15"' in script


def test_strategy_pool_renders_price_percentile_market_cap_and_industry_temperature_columns() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    script = JS_PATH.read_text(encoding="utf-8")
    assert '<option value="price_percentile_5y">股价五年分位</option>' in html
    assert '<option value="total_market_cap">总市值</option>' in html
    assert '<th><button data-sort="price_percentile_5y">股价五年分位</button></th>' in html
    assert '<th><button data-sort="total_market_cap">总市值</button></th>' in html
    assert '<th>行业温度</th>' in html
    assert 'pricePercentileCell(row)' in script
    assert 'marketCapCell(row)' in script
    assert 'industryTemperatureCell(row)' in script
    assert 'row.industry_temperature_change' in script
    assert 'row.industry_temperature_trend_label' in script
    assert 'row.industry_temperature_as_of' in script
    assert 'colspan="15"' in html
    assert 'colspan="15"' in script


def test_strategy_pool_header_matches_stock_analysis_navigation_format() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    assert '<main class="app-shell">' in html
    assert '<header class="topbar"><div><h1>策略池</h1></div><div class="topbar-actions" id="global-nav"></div></header>' in html
    assert '.topbar h1{font-size:28px;letter-spacing:.035em;white-space:nowrap}' in html
    assert 'class="topbar strategy-topbar"' not in html
    assert '选股助手' not in html


def test_global_navigation_contains_strategy_pool() -> None:
    nav = NAV_PATH.read_text(encoding="utf-8")
    assert "{ href: '/strategy-pool.html', label: '策略池' }" in nav
