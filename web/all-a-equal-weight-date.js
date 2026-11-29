(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.AllAEqualWeightDate = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  function round(value, digits) {
    if (!Number.isFinite(value)) return null;
    var scale = Math.pow(10, digits == null ? 6 : digits);
    return Math.round((value + Number.EPSILON) * scale) / scale;
  }

  function isValidIsoDate(value) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(String(value || ''))) return false;
    var parsed = new Date(value + 'T00:00:00Z');
    return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
  }

  function resolveHistoricalSelection(history, requestedDate) {
    if (!Array.isArray(history) || !history.length || !isValidIsoDate(requestedDate)) return null;
    if (requestedDate < history[0].date || requestedDate > history[history.length - 1].date) return null;
    var low = 0;
    var high = history.length - 1;
    var answer = -1;
    while (low <= high) {
      var middle = Math.floor((low + high) / 2);
      if (history[middle].date <= requestedDate) { answer = middle; low = middle + 1; }
      else high = middle - 1;
    }
    if (answer < 0) return null;
    return {index: answer, row: history[answer], exact: history[answer].date === requestedDate, requestedDate: requestedDate};
  }

  function clampViewportEnd(totalCount, proposedEnd, minimumEnd) {
    var minEnd = Math.min(totalCount, Math.max(1, minimumEnd));
    return Math.max(minEnd, Math.min(totalCount, proposedEnd));
  }

  function centeredHistoricalWindow(totalCount, selectedIndex, requestedCount) {
    var count = Math.max(1, Math.min(totalCount, Math.floor(Number(requestedCount) || 1)));
    var start = selectedIndex - Math.floor((count - 1) / 2);
    start = Math.max(0, Math.min(totalCount - count, start));
    return {start: start, end: start + count, count: count};
  }

  function zoomViewportAtRatio(totalCount, currentStart, currentCount, cursorRatio, requestedCount) {
    var count = Math.max(1, Math.min(totalCount, Math.floor(Number(requestedCount) || 1)));
    var ratio = Math.max(0, Math.min(1, Number(cursorRatio) || 0));
    var anchorIndex = currentStart + Math.round(ratio * Math.max(0, currentCount - 1));
    var start = anchorIndex - Math.round(ratio * Math.max(0, count - 1));
    start = Math.max(0, Math.min(totalCount - count, start));
    return {start: start, end: start + count, count: count};
  }

  function tooltipViewportPosition(viewportWidth, viewportHeight, mouseX, mouseY, tooltipWidth, tooltipHeight) {
    var gap = 12;
    var margin = 8;
    var left = mouseX + gap;
    var top = mouseY + gap;
    var flippedX = left + tooltipWidth > viewportWidth - margin;
    var flippedY = top + tooltipHeight > viewportHeight - margin;
    if (flippedX) left = mouseX - tooltipWidth - gap;
    if (flippedY) top = mouseY - tooltipHeight - gap;
    left = Math.max(margin, Math.min(viewportWidth - margin - tooltipWidth, left));
    top = Math.max(margin, Math.min(viewportHeight - margin - tooltipHeight, top));
    return {left: left, top: top, flippedX: flippedX, flippedY: flippedY};
  }

  function pointerIndexAtRatio(viewStart, rowCount, cursorRatio) {
    var ratio = Math.max(0, Math.min(1, Number(cursorRatio) || 0));
    return viewStart + Math.round(ratio * Math.max(0, rowCount - 1));
  }

  function stepTradingDate(history, currentIndex, direction, step) {
    if (!Array.isArray(history) || !history.length || !Number.isInteger(currentIndex) || currentIndex < 0 || currentIndex >= history.length || (direction !== -1 && direction !== 1)) return null;
    var amount = Math.max(1, Math.floor(Number(step) || 1));
    var index = Math.max(0, Math.min(history.length - 1, currentIndex + direction * amount));
    return {index: index, row: history[index], atStart: index === 0, atEnd: index === history.length - 1};
  }

  function deriveAsOfSummary(history, selectedIndex) {
    if (!Array.isArray(history) || selectedIndex < 0 || selectedIndex >= history.length) return null;
    var row = history[selectedIndex];
    var year = row.date.slice(0, 4);
    var yearStart = selectedIndex;
    while (yearStart > 0 && history[yearStart - 1].date.slice(0, 4) === year) yearStart--;
    var previousYearIndex = yearStart - 1;
    var pathStart = previousYearIndex >= 0 ? previousYearIndex : yearStart;
    var baseline = previousYearIndex >= 0 ? Number(history[previousYearIndex].index_value) : null;
    var peakValue = -Infinity;
    var peakDate = null;
    var worstDrawdown = 0;
    var troughDate = row.date;
    for (var i = pathStart; i <= selectedIndex; i++) {
      var value = Number(history[i].index_value);
      if (value > peakValue) { peakValue = value; peakDate = history[i].date; }
      var drawdown = value / peakValue - 1;
      if (drawdown < worstDrawdown) { worstDrawdown = drawdown; troughDate = history[i].date; }
    }
    var summary = Object.assign({}, row);
    summary.as_of_date = row.date;
    summary.ytd_return_pct = baseline && baseline > 0 ? round((Number(row.index_value) / baseline - 1) * 100, 4) : null;
    summary.ytd_max_drawdown_pct = round(worstDrawdown * 100, 4);
    summary.ytd_drawdown_peak_date = peakDate;
    summary.ytd_drawdown_trough_date = troughDate;
    summary.current_drawdown_pct = peakValue > 0 ? round((Number(row.index_value) / peakValue - 1) * 100, 4) : null;
    return summary;
  }

  function periodStatsAt(history, selectedIndex, days) {
    if (!Array.isArray(history) || !Number.isInteger(days) || days < 1 || selectedIndex < days || selectedIndex >= history.length) return null;
    var rows = history.slice(selectedIndex - days, selectedIndex + 1);
    var first = rows[0];
    var last = rows[rows.length - 1];
    var peak = -Infinity;
    var maxDrawdown = 0;
    var up = 0;
    rows.forEach(function (row, index) {
      var value = Number(row.index_value);
      peak = Math.max(peak, value);
      maxDrawdown = Math.min(maxDrawdown, value / peak - 1);
      if (index > 0 && Number(row.daily_return_pct) > 0) up++;
    });
    return {
      ret: round((Number(last.index_value) / Number(first.index_value) - 1) * 100, 6),
      dd: round(maxDrawdown * 100, 6),
      up: round(up / days * 100, 6),
    };
  }

  return {
    resolveHistoricalSelection: resolveHistoricalSelection,
    deriveAsOfSummary: deriveAsOfSummary,
    periodStatsAt: periodStatsAt,
    clampViewportEnd: clampViewportEnd,
    centeredHistoricalWindow: centeredHistoricalWindow,
    zoomViewportAtRatio: zoomViewportAtRatio,
    tooltipViewportPosition: tooltipViewportPosition,
    pointerIndexAtRatio: pointerIndexAtRatio,
    stepTradingDate: stepTradingDate,
  };
});
