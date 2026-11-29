(function () {
  'use strict';

  var state = { history: [], visibleCount: 'all', end: 0, dragging: null, pointerClientX: null, selectedIndex: null, payload: null, scope: 'all', latestScopeSummaries: null };
  var windows = {20:'20D',60:'60D',120:'120D',250:'250D',all:'ALL'};

  function byId(id) { return document.getElementById(id); }
  function finite(value) { if(value==null||value==='')return null; var number = Number(value); return Number.isFinite(number) ? number : null; }
  function pct(value) { var number = finite(value); return number == null ? '—' : (number > 0 ? '+' : '') + number.toFixed(2) + '%'; }
  function plainPct(value) { var number = finite(value); return number == null ? '—' : number.toFixed(2) + '%'; }
  function num(value, digits) { var number = finite(value); return number == null ? '—' : number.toFixed(digits == null ? 2 : digits); }
  function tone(element, value) {
    element.classList.remove('tone-up', 'tone-down', 'tone-neutral', 'tone-cyan');
    var number = finite(value);
    element.classList.add(number == null ? 'tone-neutral' : number >= 0 ? 'tone-up' : 'tone-down');
  }
  function setMetric(id, text, value) { var element = byId(id); element.textContent = text; tone(element, value); }
  function toneClass(value) { var number = finite(value); return number == null || number === 0 ? 'tone-neutral' : number > 0 ? 'tone-up' : 'tone-down'; }
  function stateTone(state) { return state === 'bull' || state === 'bull_bias' ? 1 : state === 'bear' || state === 'bear_bias' ? -1 : null; }
  function renderDataStat(strip, labelText, valueText) {
    var stat = document.createElement('span');
    stat.className = 'data-stat';
    var label = document.createElement('small');
    var value = document.createElement('strong');
    label.textContent = labelText;
    value.textContent = valueText;
    stat.append(label, value);
    strip.appendChild(stat);
  }
  function renderDataPills(payload, summary) {
    var dateLabel = state.selectedIndex == null ? '数据日期' : '观察日期';
    var strip = byId('data-strip');
    strip.replaceChildren();
    renderDataStat(strip, dateLabel, summary.as_of_date);
    renderDataStat(strip, '加权方式', '每日等权');
    renderDataStat(strip, '有效成分', (summary.eligible_stock_count || 0).toLocaleString() + '只');
    renderDataStat(strip, '候选总数', (summary.candidate_stock_count || 0).toLocaleString() + '只');
    renderDataStat(strip, '覆盖率', plainPct(summary.coverage_ratio));
    renderDataStat(strip, '指数属性', '内部研究');
  }
  function renderEvidence(items) {
    var list = byId('regime-evidence');
    list.replaceChildren();
    if (!items.length) { var empty = document.createElement('li'); empty.textContent = '证据不可用'; list.appendChild(empty); return; }
    items.forEach(function (item) {
      var row = document.createElement('li');
      var label = document.createElement('span');
      var state = document.createElement('b');
      label.textContent = item.label;
      state.className = item.passed ? 'pass' : 'fail';
      state.textContent = item.passed ? '满足' : '不满足';
      row.append(label, state);
      list.appendChild(row);
    });
  }
  function renderTooltipContent(tip, row, isFuture) {
    var heading = document.createElement('b');
    heading.textContent = row.date + (isFuture ? ' · 观察日后' : '');
    tip.replaceChildren(heading);
    ['指数 ' + num(row.index_value, 2), '日涨跌 ' + pct(row.daily_return_pct), 'MA20 ' + num(row.ma20, 2), 'MA60 ' + num(row.ma60, 2), '回撤 ' + pct(row.drawdown_pct), '成分 ' + row.eligible_stock_count.toLocaleString() + '只', '覆盖 ' + plainPct(row.coverage_ratio)].forEach(function (line) {
      tip.appendChild(document.createElement('br'));
      tip.appendChild(document.createTextNode(line));
    });
  }
  function selectedAsOfIndex() { return state.selectedIndex == null ? state.history.length - 1 : state.selectedIndex; }
  function visibleSlice() {
    var end = state.end || state.history.length;
    var count = state.visibleCount === 'all' ? end : Math.min(Number(state.visibleCount), end);
    var start = Math.max(0, end - count);
    return {rows: state.history.slice(start, end), start: start, end: end};
  }
  function visibleRows() { return visibleSlice().rows; }
  function svgEl(name, attrs) {
    var element = document.createElementNS('http://www.w3.org/2000/svg', name);
    Object.keys(attrs || {}).forEach(function (key) { element.setAttribute(key, attrs[key]); });
    return element;
  }
  function dimensions(svg) {
    var r = svg.getBoundingClientRect();
    return {w:Math.max(1,r.width), h: Math.max(1, r.height), l: 54, r: 18, t: 18, b: 30};
  }
  function pathFor(rows, key, x, y) {
    var path = '';
    var started = false;
    rows.forEach(function (row, index) {
      var value = finite(row[key]);
      if (value == null) { started = false; return; }
      path += (started ? 'L' : 'M') + x(index) + ' ' + y(value) + ' ';
      started = true;
    });
    return path;
  }
  function addGradient(svg, id, topColor, topOpacity, bottomOpacity) {
    var defs = svgEl('defs');
    var gradient = svgEl('linearGradient', {id: id, x1: '0', y1: '0', x2: '0', y2: '1'});
    gradient.appendChild(svgEl('stop', {offset: '0%', 'stop-color': topColor, 'stop-opacity': topOpacity}));
    gradient.appendChild(svgEl('stop', {offset: '100%', 'stop-color': topColor, 'stop-opacity': bottomOpacity}));
    defs.appendChild(gradient);
    svg.appendChild(defs);
  }
  function drawGrid(svg, d, min, max) {
    for (var i = 0; i < 5; i++) {
      var yy = d.t + (d.h - d.t - d.b) * i / 4;
      svg.appendChild(svgEl('line', {x1: d.l, x2: d.w - d.r, y1: yy, y2: yy, stroke: 'rgba(75,143,157,.18)'}));
      var value = max - (max - min) * i / 4;
      var text = svgEl('text', {x: d.l - 7, y: yy + 4, 'text-anchor': 'end', fill: '#809aa2', 'font-size': '11'});
      text.textContent = value.toFixed(1);
      svg.appendChild(text);
    }
  }
  function renderSelectionMarker(svg, view, d, x, y, key, showLabel) {
    if (state.selectedIndex == null || state.selectedIndex < view.start || state.selectedIndex >= view.end) return;
    var localIndex = state.selectedIndex - view.start;
    var row = view.rows[localIndex];
    var value = finite(row[key]);
    if (value == null) return;
    var markerX = x(localIndex);
    var markerY = y(value);
    var group = svgEl('g', {class: 'selected-date-marker', 'data-date': row.date});
    group.appendChild(svgEl('line', {x1: markerX, x2: markerX, y1: d.t, y2: d.h - d.b, stroke: '#ff7790', 'stroke-width': '1.4', 'stroke-dasharray': '5 4', 'vector-effect': 'non-scaling-stroke'}));
    group.appendChild(svgEl('circle', {cx: markerX, cy: markerY, r: '4.2', fill: '#001820', stroke: '#ff7790', 'stroke-width': '2.2', 'vector-effect': 'non-scaling-stroke'}));
    if (showLabel) {
      var labelWidth = 88;
      var labelX = Math.max(d.l, Math.min(d.w - d.r - labelWidth, markerX - labelWidth / 2));
      group.appendChild(svgEl('rect', {x: labelX, y: d.t + 3, width: labelWidth, height: 20, rx: '5', fill: '#3f2432', stroke: '#ff7790', 'stroke-width': '.8'}));
      var label = svgEl('text', {x: labelX + labelWidth / 2, y: d.t + 17, 'text-anchor': 'middle', fill: '#ffd8df', 'font-size': '10', 'font-weight': '700'});
      label.textContent = row.date;
      group.appendChild(label);
    }
    svg.appendChild(group);
  }
  function renderFutureRegion(svg, view, d, x) {
    if (state.selectedIndex == null || state.selectedIndex + 1 >= view.end) return;
    var firstFutureLocal = state.selectedIndex + 1 - view.start;
    var right = d.w - d.r;
    var left = firstFutureLocal <= 0 ? d.l : (x(firstFutureLocal - 1) + x(firstFutureLocal)) / 2;
    svg.appendChild(svgEl('rect', {class: 'future-region', x: left, y: d.t, width: Math.max(0, right - left), height: d.h - d.t - d.b, fill: 'rgba(126, 87, 194, .13)', 'data-after-date': state.history[state.selectedIndex].date}));
  }
  function renderLineChart() {
    var svg = byId('index-chart');
    var view = visibleSlice();
    var rows = view.rows;
    svg.innerHTML = '';
    if (!rows.length) return;
    var d = dimensions(svg);
    var values = [];
    rows.forEach(function (row) {
      ['index_value', 'ma20', 'ma60'].forEach(function (key) {
        var value = finite(row[key]);
        if (value != null) values.push(value);
      });
    });
    var rawMin = Math.min.apply(null, values);
    var rawMax = Math.max.apply(null, values);
    var pad = (rawMax - rawMin || 1) * .08;
    var min = Math.max(0, rawMin - pad);
    var max = rawMax + pad;
    var x = function (index) { return d.l + (d.w - d.l - d.r) * (rows.length === 1 ? 0 : index / (rows.length - 1)); };
    var y = function (value) { return d.t + (max - value) / (max - min) * (d.h - d.t - d.b); };

    addGradient(svg, 'index-area-gradient', '#2dd9df', '.22', '.015');
    renderFutureRegion(svg, view, d, x);
    drawGrid(svg, d, min, max);
    for (var gridIndex = 0; gridIndex < 5; gridIndex++) {
      var gx = d.l + (d.w - d.l - d.r) * gridIndex / 4;
      svg.appendChild(svgEl('line', {x1: gx, x2: gx, y1: d.t, y2: d.h - d.b, stroke: 'rgba(75,143,157,.09)'}));
    }

    var indexPath = pathFor(rows, 'index_value', x, y);
    var baseline = d.h - d.b;
    var areaPath = indexPath + 'L' + x(rows.length - 1) + ' ' + baseline + ' L' + x(0) + ' ' + baseline + ' Z';
    svg.appendChild(svgEl('path', {d: areaPath, fill: 'url(#index-area-gradient)', stroke: 'none'}));
    [['index_value', '#e9f2f1', 2.15], ['ma20', '#2dd9df', 1.65], ['ma60', '#f0a400', 1.75]].forEach(function (spec) {
      svg.appendChild(svgEl('path', {d: pathFor(rows, spec[0], x, y), fill: 'none', stroke: spec[1], 'stroke-width': spec[2], 'vector-effect': 'non-scaling-stroke'}));
    });
    for (var i = 0; i < 5; i++) {
      var idx = Math.round((rows.length - 1) * i / 4);
      var label = svgEl('text', {x: x(idx), y: d.h - 8, 'text-anchor': i === 0 ? 'start' : i === 4 ? 'end' : 'middle', fill: '#809aa2', 'font-size': '11'});
      label.textContent = rows[idx].date.slice(2);
      svg.appendChild(label);
    }
    renderSelectionMarker(svg, view, d, x, y, 'index_value', true);
    svg.dataset.plot = JSON.stringify({l: d.l, r: d.r, w: d.w});
  }
  function renderDrawdown() {
    var svg = byId('drawdown-chart');
    var view = visibleSlice();
    var rows = view.rows;
    svg.innerHTML = '';
    if (!rows.length) return;
    var d = dimensions(svg);
    var values = rows.map(function (row) { return finite(row.drawdown_pct) || 0; });
    var min = Math.min.apply(null, values.concat([-1]));
    var x = function (index) { return d.l + (d.w - d.l - d.r) * (rows.length === 1 ? 0 : index / (rows.length - 1)); };
    var y = function (value) { return d.t + (0 - value) / (0 - min) * (d.h - d.t - d.b); };
    addGradient(svg, 'drawdown-area-gradient', '#22df8a', '.58', '.08');
    renderFutureRegion(svg, view, d, x);
    drawGrid(svg, d, min, 0);
    var area = 'M' + x(0) + ' ' + y(0) + ' ' + rows.map(function (row, index) { return 'L' + x(index) + ' ' + y(finite(row.drawdown_pct) || 0); }).join(' ') + ' L' + x(rows.length - 1) + ' ' + y(0) + ' Z';
    svg.appendChild(svgEl('path', {d: area, fill: 'url(#drawdown-area-gradient)', stroke: '#22df8a', 'stroke-width': '1.45', 'vector-effect': 'non-scaling-stroke'}));
    renderSelectionMarker(svg, view, d, x, y, 'drawdown_pct', false);
  }
  function periodStats(days) {
    return AllAEqualWeightDate.periodStatsAt(state.history, selectedAsOfIndex(), days);
  }
  function trendArrow(value) {
    if (value < 0) return '↓ ';
    if (value > 0) return '↑ ';
    return '→ ';
  }
  function periodDirection(value) { return value > 0 ? '上涨' : value < 0 ? '下跌' : '持平'; }
  function renderPeriodTable() {
    byId('period-body').innerHTML = [20, 60, 120, 250].map(function (days) {
      var stats = periodStats(days);
      if (!stats) return '<tr><td>' + days + '日</td><td colspan="4">—</td></tr>';
      return '<tr><td>' + days + '日</td><td class="' + toneClass(stats.ret) + '">' + pct(stats.ret) + '</td><td class="' + toneClass(stats.dd) + '">' + pct(stats.dd) + '</td><td>' + pct(stats.up) + '</td><td class="trend-cell ' + toneClass(stats.ret) + '">' + trendArrow(stats.ret) + periodDirection(stats.ret) + '</td></tr>';
    }).join('');
  }
  function renderSparkline() {
    var end = selectedAsOfIndex() + 1;
    var rows = state.history.slice(Math.max(0, end - 60), end);
    var svg = document.querySelector('.metric-sparkline');
    if (!svg) return;
    var area = byId('metric-sparkline-path');
    var line = svg.querySelector('.line');
    area.setAttribute('d', '');
    line.setAttribute('d', '');
    if (rows.length < 2) return;
    var values = rows.map(function (row) { return Number(row.index_value); });
    var min = Math.min.apply(null, values);
    var max = Math.max.apply(null, values);
    var x = function (index) { return 150 * index / (rows.length - 1); };
    var y = function (value) { return 8 + (max - value) / (max - min || 1) * 48; };
    var linePath = rows.map(function (row, index) { return (index ? 'L' : 'M') + x(index) + ' ' + y(row.index_value); }).join(' ');
    area.setAttribute('d', linePath + ' L150 64 L0 64 Z');
    line.setAttribute('d', linePath);
  }
  function renderScopeComparison(payload) {
    var body = byId('scope-comparison-body');
    body.replaceChildren();
    (payload.scope_order || []).forEach(function (scope) {
      var summary = (payload.scope_summaries || {})[scope] || {};
      var row = document.createElement('tr');
      row.dataset.scope = scope;
      row.classList.toggle('active', scope === state.scope);
      function cell(text, className) {
        var td = document.createElement('td');
        td.textContent = text;
        if (className) td.className = className;
        row.appendChild(td);
      }
      cell(summary.scope_label || scope);
      if (!summary.available) {
        var unavailable = document.createElement('td');
        unavailable.colSpan = 7;
        unavailable.textContent = '数据不可用';
        row.appendChild(unavailable);
      } else {
        cell(pct(summary.return_20_pct), toneClass(summary.return_20_pct));
        cell(pct(summary.return_60_pct), toneClass(summary.return_60_pct));
        cell(pct(summary.ytd_return_pct), toneClass(summary.ytd_return_pct));
        cell(plainPct(summary.above_ma60_ratio));
        cell((summary.eligible_stock_count || 0).toLocaleString() + ' / ' + (summary.candidate_stock_count || 0).toLocaleString());
        cell(summary.trend_label || '—');
        cell(summary.regime_label || '—');
      }
      body.appendChild(row);
    });
  }
  function renderSummary(payload, summaryOverride) {
    var summary = summaryOverride || payload.summary || {};
    var latest = state.history[selectedAsOfIndex()] || {};
    var indexEl = byId('metric-index');
    indexEl.textContent = num(summary.index_value, 2);
    indexEl.className = 'tone-cyan';
    var changeEl = byId('metric-index-change');
    changeEl.textContent = (summary.daily_return_pct < 0 ? '▼ ' : summary.daily_return_pct > 0 ? '▲ ' : '') + pct(summary.daily_return_pct);
    tone(changeEl, summary.daily_return_pct);
    byId('metric-index-meta').textContent = '基期：' + payload.base_date + ' = 1000';
    setMetric('metric-ytd', pct(summary.ytd_return_pct), summary.ytd_return_pct);
    byId('metric-ytd-meta').textContent = '截至 ' + summary.as_of_date + '｜以上年末为基准';
    setMetric('metric-drawdown', pct(summary.ytd_max_drawdown_pct), summary.ytd_max_drawdown_pct);
    byId('metric-drawdown-meta').textContent = '峰值：' + summary.ytd_drawdown_peak_date + '｜谷值：' + summary.ytd_drawdown_trough_date;
    var trendValue = summary.trend_state === 'range' ? null : stateTone(summary.trend_state);
    setMetric('metric-trend', summary.trend_label || '—', trendValue);
    byId('metric-trend-meta').textContent = '指标：MA20 / MA60 / 五日斜率';
    var regimeValue = summary.regime_state === 'range' ? null : stateTone(summary.regime_state);
    setMetric('metric-regime', summary.regime_label || '—', regimeValue);
    var passedCount = (latest.regime_evidence || []).filter(function (item) { return item.passed; }).length;
    byId('metric-regime-meta').textContent = '多头条件满足：' + passedCount + ' / 5';
    var coverageEl = byId('metric-coverage');
    coverageEl.textContent = (summary.eligible_stock_count || 0).toLocaleString() + '只';
    coverageEl.className = 'tone-cyan';
    byId('metric-coverage-meta').textContent = '覆盖：' + plainPct(summary.coverage_ratio) + '｜站上MA60：' + plainPct(summary.above_ma60_ratio) + '｜历史不足排除：' + (summary.history_excluded_stock_count || 0).toLocaleString() + '只';
    renderDataPills(payload, summary);
    renderEvidence(latest.regime_evidence || []);
    renderScopeComparison(payload);
    renderPeriodTable();
    renderSparkline();
  }
  function render() { renderLineChart(); renderDrawdown(); }
  function setWindow(value) {
    state.visibleCount = value === 'all' ? 'all' : Number(value);
    if (value === 'all' || state.selectedIndex == null) state.end = state.history.length;
    else state.end = AllAEqualWeightDate.centeredHistoricalWindow(state.history.length, state.selectedIndex, state.visibleCount).end;
    document.querySelectorAll('#range-buttons button').forEach(function (button) { var active = button.dataset.window === String(value); button.classList.toggle('active', active); button.setAttribute('aria-pressed', String(active)); });
    render();
  }
  function refreshComparisonAt(asOfDate) {
    var params = new URLSearchParams({window: '20'});
    params.set('scope', state.scope);
    params.set('as_of_date', asOfDate);
    fetch('/api/all-a-equal-weight-index?' + params.toString()).then(function (response) {
      return response.json().then(function (body) { if (!response.ok || !body.ok) throw new Error((body.error || {}).message || '板块对比加载失败'); return body; });
    }).then(function (payload) {
      if (state.selectedIndex == null || state.history[state.selectedIndex].date !== asOfDate) return;
      state.payload.scope_summaries = payload.scope_summaries;
      renderScopeComparison(state.payload);
    }).catch(function () { /* Main historical view remains usable when comparison refresh fails. */ });
  }
  function selectHistoricalDate(requestedDate, options) {
    var preserveViewport = Boolean(options && options.preserveViewport);
    var selection = AllAEqualWeightDate.resolveHistoricalSelection(state.history, requestedDate);
    var status = byId('history-date-status');
    if (!selection) {
      var currentDate = state.history[selectedAsOfIndex()].date;
      byId('history-date').value = currentDate;
      status.textContent = '日期无效或超出可选范围 ' + state.history[0].date + ' 至 ' + state.history[state.history.length - 1].date + '，已保持 ' + currentDate;
      return;
    }
    if (selection.index === state.history.length - 1) { resetToLatest(); return; }
    state.selectedIndex = selection.index;
    var reset = byId('reset-latest');
    reset.disabled = false;
    byId('history-date').value = selection.row.date;
    status.textContent = (selection.exact ? '正在查看 ' + selection.row.date + ' 的历史截面' : requestedDate + ' 非交易日，已定位至此前交易日 ' + selection.row.date) + '；最新交易日 ' + state.payload.as_of_date;
    var summary = AllAEqualWeightDate.deriveAsOfSummary(state.history, selection.index);
    if (!preserveViewport) setWindow('all');
    renderSummary(state.payload, summary);
    refreshComparisonAt(selection.row.date);
    if (preserveViewport) render();
    updateStepButtons();
  }

  function selectDateFromChart(event) {
    var view = visibleSlice();
    if (!view.rows.length) return;
    var rect = event.currentTarget.getBoundingClientRect();
    var ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - 54) / Math.max(1, rect.width - 72)));
    var index = AllAEqualWeightDate.pointerIndexAtRatio(view.start, view.rows.length, ratio);
    var row = state.history[index];
    if (!row) return;
    selectHistoricalDate(row.date, {preserveViewport: true});
    byId('history-date-status').textContent = index === state.history.length - 1 ? '已从趋势图选择最新交易日 ' + row.date : '已从趋势图选择 ' + row.date + ' 的历史截面；最新交易日 ' + state.payload.as_of_date;
  }
  function resetToLatest() {
    state.selectedIndex = null;
    state.payload.scope_summaries = state.latestScopeSummaries;
    var reset = byId('reset-latest');
    reset.disabled = true;
    var latestDate = state.payload.as_of_date;
    byId('history-date').value = latestDate;
    byId('history-date-status').textContent = '当前最新交易日 ' + latestDate;
    renderSummary(state.payload);
    setWindow('all');
    updateStepButtons();
  }
  function configureHistoricalDateControls() {
    var input = byId('history-date');
    input.min = state.history[0].date;
    input.max = state.history[state.history.length - 1].date;
    input.value = state.payload.as_of_date;
    var reset = byId('reset-latest');
    reset.disabled = true;
    byId('history-date-status').textContent = '当前最新交易日 ' + state.payload.as_of_date + '，可选择 ' + input.min + ' 至 ' + input.max;
    updateStepButtons();
  }
  function normalizedHistoryStep() {
    var input = byId('history-step');
    var value = Math.max(1, Math.min(1000, Math.floor(Number(input.value) || 1)));
    input.value = String(value);
    return value;
  }
  function updateStepButtons() {
    if (!state.history.length) return;
    var step = normalizedHistoryStep();
    var index = selectedAsOfIndex();
    var backward = byId('step-backward');
    var forward = byId('step-forward');
    backward.disabled = index <= 0;
    forward.disabled = index >= state.history.length - 1;
    backward.setAttribute('aria-label', '向更早移动 ' + step + ' 个交易日');
    forward.setAttribute('aria-label', '向更晚移动 ' + step + ' 个交易日');
  }
  function stepHistoricalDate(direction) {
    var step = normalizedHistoryStep();
    var currentIndex = selectedAsOfIndex();
    var target = AllAEqualWeightDate.stepTradingDate(state.history, currentIndex, direction, step);
    if (!target || target.index === currentIndex) { updateStepButtons(); return; }
    var moved = Math.abs(target.index - currentIndex);
    if (target.atEnd) {
      resetToLatest();
      byId('history-date-status').textContent = '已后移 ' + moved + ' 个交易日至最新交易日 ' + target.row.date;
    } else {
      selectHistoricalDate(target.row.date);
      byId('history-date-status').textContent = (direction < 0 ? '已前移 ' : '已后移 ') + moved + ' 个交易日至 ' + target.row.date + '；最新交易日 ' + state.payload.as_of_date;
    }
    updateStepButtons();
  }
  function hover(event) {
    var rows = visibleRows();
    var svg = byId('index-chart');
    if (!rows.length) return;
    var rect = svg.getBoundingClientRect();
    var ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - 54) / Math.max(1, rect.width - 72)));
    var index = Math.round(ratio * (rows.length - 1));
    var row = rows[index];
    var tip = byId('chart-tooltip');
    var globalIndex = visibleSlice().start + index;
    renderTooltipContent(tip, row, state.selectedIndex != null && globalIndex > state.selectedIndex);
    tip.style.display = 'block';
    var tipRect = tip.getBoundingClientRect();
    var position = AllAEqualWeightDate.tooltipViewportPosition(window.innerWidth, window.innerHeight, event.clientX, event.clientY, tipRect.width, tipRect.height);
    tip.style.left = position.left + 'px';
    tip.style.top = position.top + 'px';
  }

  byId('range-buttons').addEventListener('click', function (event) { var button = event.target.closest('button[data-window]'); if (button) setWindow(button.dataset.window); });
  byId('history-date').addEventListener('change', function (event) { selectHistoricalDate(event.target.value); });
  byId('reset-latest').addEventListener('click', resetToLatest);
  byId('history-step').addEventListener('change', updateStepButtons);
  byId('step-backward').addEventListener('click', function () { stepHistoricalDate(-1); });
  byId('step-forward').addEventListener('click', function () { stepHistoricalDate(1); });
  byId('index-chart').addEventListener('pointermove', function (event) {
    state.pointerClientX = event.clientX;
    if (state.dragging) {
      state.dragging.moved = Math.max(state.dragging.moved, Math.hypot(event.clientX - state.dragging.x, event.clientY - state.dragging.y));
    }
    if (state.dragging && state.visibleCount !== 'all') {
      var delta = Math.round((state.dragging.x - event.clientX) / 8);
      var count = state.visibleCount === 'all' ? state.history.length : Number(state.visibleCount);
      state.end = AllAEqualWeightDate.clampViewportEnd(state.history.length, state.dragging.end + delta, count);
      render();
    }
    hover(event);
  });
  byId('index-chart').addEventListener('pointerleave', function () { byId('chart-tooltip').style.display = 'none'; state.dragging = null; state.pointerClientX = null; });
  byId('index-chart').addEventListener('pointerdown', function (event) { state.dragging = {x: event.clientX, y: event.clientY, end: state.end || state.history.length, moved: 0, selectable: event.button === 0}; event.currentTarget.setPointerCapture(event.pointerId); });
  byId('index-chart').addEventListener('pointerup', function (event) {
    var dragging = state.dragging;
    state.dragging = null;
    if (!dragging || !dragging.selectable) return;
    var moved = Math.max(dragging.moved, Math.hypot(event.clientX - dragging.x, event.clientY - dragging.y));
    if (moved <= 5) selectDateFromChart(event);
  });
  byId('index-chart').addEventListener('wheel', function (event) {
    event.preventDefault();
    var view = visibleSlice();
    var rect = event.currentTarget.getBoundingClientRect();
    var anchorClientX = state.pointerClientX == null ? event.clientX : state.pointerClientX;
    var ratio = Math.max(0, Math.min(1, (anchorClientX - rect.left - 54) / Math.max(1, rect.width - 72)));
    var current = view.rows.length;
    var next = Math.max(20, Math.min(state.history.length, Math.round(current * (event.deltaY > 0 ? 1.2 : .8))));
    if (next >= state.history.length) { state.visibleCount = 'all'; state.end = state.history.length; }
    else {
      var zoomed = AllAEqualWeightDate.zoomViewportAtRatio(state.history.length, view.start, current, ratio, next);
      state.visibleCount = zoomed.count;
      state.end = zoomed.end;
    }
    document.querySelectorAll('#range-buttons button').forEach(function (button) { button.classList.remove('active'); button.setAttribute('aria-pressed', 'false'); });
    render();
  }, {passive: false});
  window.addEventListener('resize', render);

  function loadScope(scope) {
    var params = new URLSearchParams({window: 'all'});
    params.set('scope', scope);
    byId('scope-buttons').setAttribute('aria-busy', 'true');
    return fetch('/api/all-a-equal-weight-index?' + params.toString()).then(function (response) {
      return response.json().then(function (body) { if (!response.ok || !body.ok) throw new Error((body.error || {}).message || '加载失败'); return body; });
    }).then(function (payload) {
      state.scope = scope;
      state.payload = payload;
      state.latestScopeSummaries = payload.scope_summaries;
      state.history = payload.history || [];
      state.end = state.history.length;
      state.selectedIndex = null;
      document.querySelectorAll('#scope-buttons button[data-scope]').forEach(function (button) {
        var active = button.dataset.scope === scope;
        button.classList.toggle('active', active);
        button.setAttribute('aria-pressed', String(active));
      });
      byId('scope-current-name').textContent = payload.scope_label + '等权';
      byId('scope-chart-title').textContent = payload.scope_label + '等权指数走势';
      byId('scope-chart-description').textContent = payload.scope_label + '可比股票每日等权收益复合点位，不构造指数OHLC。';
      configureHistoricalDateControls();
      renderSummary(payload);
      setWindow('all');
    }).catch(function (error) {
      var errorBox = document.createElement('div');
      errorBox.className = 'status-error';
      errorBox.textContent = error.message;
      byId('data-strip').replaceChildren(errorBox);
    }).finally(function () {
      byId('scope-buttons').removeAttribute('aria-busy');
    });
  }

  byId('scope-buttons').addEventListener('click', function (event) {
    var button = event.target.closest('button[data-scope]');
    if (button && button.dataset.scope !== state.scope) loadScope(button.dataset.scope);
  });
  byId('scope-comparison-body').addEventListener('click', function (event) {
    var row = event.target.closest('tr[data-scope]');
    if (row && row.dataset.scope !== state.scope) loadScope(row.dataset.scope);
  });
  loadScope('all');
})();
