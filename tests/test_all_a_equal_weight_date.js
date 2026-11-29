const test = require('node:test');
const assert = require('node:assert/strict');
const {
  resolveHistoricalSelection,
  deriveAsOfSummary,
  periodStatsAt,
  clampViewportEnd,
  stepTradingDate,
  centeredHistoricalWindow,
  zoomViewportAtRatio,
  tooltipViewportPosition,
  pointerIndexAtRatio,
} = require('../web/all-a-equal-weight-date.js');

const history = [
  { date: '2025-12-31', index_value: 100, daily_return_pct: 1, trend_state: 'bull', trend_label: '强势多头', regime_state: 'bull', regime_label: '牛市环境' },
  { date: '2026-01-02', index_value: 110, daily_return_pct: 10, trend_state: 'bull', trend_label: '强势多头', regime_state: 'bull', regime_label: '牛市环境' },
  { date: '2026-01-05', index_value: 88, daily_return_pct: -20, trend_state: 'bear', trend_label: '空头', regime_state: 'bear', regime_label: '熊市环境' },
  { date: '2026-01-06', index_value: 99, daily_return_pct: 12.5, trend_state: 'range', trend_label: '震荡', regime_state: 'range', regime_label: '震荡环境' },
];

test('exact trading date resolves to that row', () => {
  const result = resolveHistoricalSelection(history, '2026-01-05');
  assert.equal(result.index, 2);
  assert.equal(result.row.date, '2026-01-05');
  assert.equal(result.exact, true);
});

test('non-trading date falls back to the previous trading day', () => {
  const result = resolveHistoricalSelection(history, '2026-01-04');
  assert.equal(result.index, 1);
  assert.equal(result.row.date, '2026-01-02');
  assert.equal(result.exact, false);
  assert.equal(resolveHistoricalSelection(history, '2025-01-01'), null);
  assert.equal(resolveHistoricalSelection(history, '2026-02-30'), null);
  assert.equal(resolveHistoricalSelection(history, '2026-99-99'), null);
  assert.equal(resolveHistoricalSelection(history, '2026-01-07'), null);
});

test('historical viewport can pan into post-selection rows but stays inside history', () => {
  assert.equal(clampViewportEnd(100, 70, 20), 70);
  assert.equal(clampViewportEnd(100, 110, 20), 100);
  assert.equal(clampViewportEnd(100, 5, 20), 20);
});

test('fixed historical window is centered around the observation date', () => {
  assert.deepEqual(centeredHistoricalWindow(100, 40, 20), {start: 31, end: 51, count: 20});
  assert.deepEqual(centeredHistoricalWindow(100, 2, 20), {start: 0, end: 20, count: 20});
  assert.deepEqual(centeredHistoricalWindow(100, 98, 20), {start: 80, end: 100, count: 20});
});

test('wheel zoom preserves the data point under the actual mouse ratio', () => {
  const view = zoomViewportAtRatio(200, 50, 100, 0.25, 40);
  assert.equal(view.count, 40);
  assert.equal(50 + Math.round(0.25 * 99), view.start + Math.round(0.25 * 39));
  assert.deepEqual(zoomViewportAtRatio(200, 0, 100, 0, 40), {start: 0, end: 40, count: 40});
  assert.deepEqual(zoomViewportAtRatio(200, 100, 100, 1, 40), {start: 160, end: 200, count: 40});
  [0.022, 0.066, 0.25, 0.5, 0.83].forEach((ratio) => {
    const zoomed = zoomViewportAtRatio(500, 150, 20, ratio, 24);
    assert.equal(150 + Math.round(ratio * 19), zoomed.start + Math.round(ratio * 23));
  });
});

test('tooltip uses top-left cursor anchor and flips inside viewport near edges', () => {
  assert.deepEqual(tooltipViewportPosition(1200, 800, 300, 200, 194, 140), {left: 312, top: 212, flippedX: false, flippedY: false});
  const edge = tooltipViewportPosition(1200, 800, 1190, 790, 194, 140);
  assert.equal(edge.flippedX, true);
  assert.equal(edge.flippedY, true);
  assert.ok(edge.left >= 8 && edge.left + 194 <= 1192);
  assert.ok(edge.top >= 8 && edge.top + 140 <= 792);
});

test('chart click resolves the nearest visible trading row', () => {
  assert.equal(pointerIndexAtRatio(100, 20, 0), 100);
  assert.equal(pointerIndexAtRatio(100, 20, 0.5), 110);
  assert.equal(pointerIndexAtRatio(100, 20, 1), 119);
  assert.equal(pointerIndexAtRatio(100, 1, 0.8), 100);
});

test('quick date stepping moves by trading rows and clamps at both boundaries', () => {
  assert.equal(stepTradingDate(history, 3, -1, 2).index, 1);
  assert.equal(stepTradingDate(history, 1, 1, 2).index, 3);
  assert.equal(stepTradingDate(history, 1, -1, 99).index, 0);
  assert.equal(stepTradingDate(history, 2, 1, 99).index, 3);
  assert.equal(stepTradingDate(history, 2, -1, 0).index, 1);
  assert.equal(stepTradingDate(history, 2, 0, 5), null);
});

test('selected-day summary derives YTD return and max drawdown without future rows', () => {
  const summary = deriveAsOfSummary(history, 2);
  assert.equal(summary.as_of_date, '2026-01-05');
  assert.equal(summary.ytd_return_pct, -12);
  assert.equal(summary.ytd_max_drawdown_pct, -20);
  assert.equal(summary.ytd_drawdown_peak_date, '2026-01-02');
  assert.equal(summary.ytd_drawdown_trough_date, '2026-01-05');
  assert.equal(summary.trend_label, '空头');
});

test('period statistics end on the selected date rather than latest date', () => {
  const stats = periodStatsAt(history, 3, 2);
  assert.equal(stats.ret, -10);
  assert.equal(stats.dd, -20);
  assert.equal(stats.up, 50);
  assert.equal(periodStatsAt(history, 1, 2), null);
});
