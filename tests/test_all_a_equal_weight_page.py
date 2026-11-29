from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_equal_weight_page_api_and_navigation_contract() -> None:
    html_path = ROOT / "web/all-a-equal-weight.html"
    js_path = ROOT / "web/all-a-equal-weight.js"
    assert html_path.exists()
    assert js_path.exists()
    html = html_path.read_text(encoding="utf-8")
    script = js_path.read_text(encoding="utf-8")
    date_script = (ROOT / "web/all-a-equal-weight-date.js").read_text(encoding="utf-8")
    for token in (
        '<main class="app-shell">', 'id="global-nav"', '全A等权',
        'id="index-chart"', 'id="drawdown-chart"', 'id="regime-evidence"',
        'id="metric-index"', 'id="metric-ytd"', 'id="metric-drawdown"',
        'id="metric-trend"', 'id="metric-regime"', 'id="metric-coverage"',
        '/all-a-equal-weight.js?v=', '/nav.js', '幸存者偏差',
        'class="metric-icon"', 'class="metric-card-art metric-sparkline"',
        'class="metric-card-art metric-bear-art"', 'class="metric-card-art metric-wave-art"',
        'class="metric-card-art metric-bars-art"', 'class="chart-title-icon"',
        'data-window="all" class="active"', '数据日期', '有效成分', '候选总数', '覆盖率',
        '<th>区间方向</th>',
        'id="history-date"', 'id="history-date-status"', 'id="reset-latest"',
        'id="history-step"', 'id="step-backward"', 'id="step-forward"', '交易日间隔',
        '/all-a-equal-weight-date.js?v=',
        'id="scope-buttons"', 'data-scope="all"', 'data-scope="main"',
        'data-scope="chinext"', 'data-scope="star"', 'data-scope="bse"',
        'id="scope-comparison-body"', '板块横向对比', '<th>站上MA60</th>',
    ):
        assert token in html
    assert 'grid-template-columns:repeat(3,minmax(0,1fr))' in html
    assert 'grid-template-columns:minmax(0,.92fr) minmax(0,1.08fr)' in html
    for token in (
        '/api/all-a-equal-weight-index', '20D', '60D', '120D', '250D', 'ALL',
        'pointermove', 'wheel', 'drawdown_pct', 'coverage_ratio', 'ma20', 'ma60',
        'index-area-gradient', 'metric-sparkline-path', 'trendArrow', "setWindow('all')",
        'periodDirection(stats.ret)', 'toneClass(stats.ret)', 'stateTone',
        'AllAEqualWeightDate.resolveHistoricalSelection', 'renderSelectionMarker',
        'selected-date-marker', 'selectedIndex', 'reset-latest',
        'reset.disabled = false', 'reset.disabled = true',
        'AllAEqualWeightDate.clampViewportEnd', 'AllAEqualWeightDate.centeredHistoricalWindow', 'AllAEqualWeightDate.zoomViewportAtRatio', 'AllAEqualWeightDate.tooltipViewportPosition', 'AllAEqualWeightDate.pointerIndexAtRatio',
        "area.setAttribute('d', '')", "line.setAttribute('d', '')", 'future-region',
        "state.visibleCount !== 'all'",
        'state.pointerClientX',
        'AllAEqualWeightDate.stepTradingDate', 'updateStepButtons', 'stepHistoricalDate',
        'selectDateFromChart', 'preserveViewport', 'moved <= 5',
        'loadScope', 'renderScopeComparison', "params.set('scope', scope)",
    ):
        assert token in script
    assert "history.slice(selectedIndex - days, selectedIndex + 1)" in date_script
    assert "if (index > 0" in date_script
    assert "if(value==null||value==='')return null" in script
    assert "w:Math.max(1,r.width)" in script
    assert "Math.max(640,r.width)" not in script
    assert 'trend: last.trend_label' not in script
    assert "trend_state === 'range' ? null" in script
    assert "regime_state === 'range' ? null" in script
    assert 'tip.innerHTML' not in script
    assert "byId('regime-evidence').innerHTML" not in script
    assert "byId('data-strip').innerHTML" not in script
    assert "addEventListener('change', function (event) { selectHistoricalDate(event.target.value); });" in script
    assert "if (selection.index === state.history.length - 1) { resetToLatest(); return; }" in script
    assert "tooltipViewportPosition(window.innerWidth, window.innerHeight" in script
    assert "event.clientY - rect.top - 100" not in script
    assert '观察日后走势' in html
    assert '.chart-tooltip { position: fixed;' in html
    assert 'transform: none;' in html
    nav = (ROOT / "web/nav.js").read_text(encoding="utf-8")
    assert "{ href: '/all-a-equal-weight.html', label: '全A等权' }" in nav
    assert ".period-table{width:100%;table-layout:fixed" in html
    assert "min-width:600px" not in html


def test_equal_weight_scope_console_uses_compact_auditable_grid() -> None:
    html = (ROOT / "web/all-a-equal-weight.html").read_text(encoding="utf-8")
    script = (ROOT / "web/all-a-equal-weight.js").read_text(encoding="utf-8")

    for token in (
        'class="scope-console"', 'class="scope-console-main"',
        'id="scope-current-name"', 'id="scope-buttons"', 'id="data-strip"',
        '.data-strip { display:grid; grid-template-columns:repeat(6,minmax(0,1fr))',
        '.scope-console-main { display:flex; align-items:center; gap:18px;',
    ):
        assert token in html
    for token in (
        'function renderDataStat', "renderDataStat(strip, dateLabel, summary.as_of_date)",
        "renderDataStat(strip, '有效成分'", "renderDataStat(strip, '候选总数'",
        "renderDataStat(strip, '覆盖率'", "renderDataStat(strip, '指数属性', '内部研究')",
        "byId('scope-current-name').textContent = payload.scope_label + '等权'",
    ):
        assert token in script
    assert 'class="data-pill"' not in html
    assert "pill.className = 'data-pill'" not in script


def test_equal_weight_api_route_and_builder_are_registered_before_mrs() -> None:
    handler = (ROOT / "app/handler.py").read_text(encoding="utf-8")
    commands = (ROOT / "app/pipeline/commands.py").read_text(encoding="utf-8")
    freshness = (ROOT / "app/pipeline/task_freshness.py").read_text(encoding="utf-8")
    assert 'parsed.path == "/api/all-a-equal-weight-index"' in handler
    assert "def handle_all_a_equal_weight_index" in handler
    assert '(params.get("scope") or ["all"])[0]' in handler
    assert (ROOT / "scripts/build_all_a_equal_weight_index.py").exists()
    task_ids = [name for name, _ in __import__('app.pipeline.commands', fromlist=['_data_update_commands'])._data_update_commands('2026-11-19')]
    plan_ids = [row['id'] for row in __import__('app.handler', fromlist=['DATA_UPDATE_TASK_PLAN']).DATA_UPDATE_TASK_PLAN]
    assert task_ids.index("build_all_a_equal_weight_index") < task_ids.index("build_market_relative_strength")
    assert task_ids == plan_ids
    assert "build_all_a_equal_weight_index" in dict(__import__('app.pipeline.commands', fromlist=['_data_update_commands'])._data_update_commands('2026-11-19', retry_failed=True))
    assert "'build_all_a_equal_weight_index'" in handler
    assert "'build_all_a_equal_weight_index': (FINAL + 'all_a_equal_weight_index_current.json', 'as_of_date')" in freshness
