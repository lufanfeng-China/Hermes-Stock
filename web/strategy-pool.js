(function () {
  'use strict';

  var API = {
    capabilities: '/api/strategy-pool/capabilities',
    plans: '/api/strategy-pool/plans',
    save: '/api/strategy-pool/plans/save',
    remove: '/api/strategy-pool/plans/delete',
    evaluate: '/api/strategy-pool/evaluate',
    scopes: '/api/stock-filter/scopes'
  };
  var DRAFT_KEY = 'strategyPoolDraftV1';
  var SCOPE_STEP_ID = '__scope__';
  var state = {
    capabilities: null, capabilityById: new Map(), scopeCatalog: null, plans: [],
    currentPlanId: '', scope: { stock_scope: 'all', industry_l2_codes: [], concept_codes: [] },
    steps: [], selectedStepId: SCOPE_STEP_ID, evaluation: null, page: 1, sort: 'symbol', direction: 'asc',
    dirty: true, runSequence: 0, evaluationRunning: false, evaluationQueued: false,
    editingStepId: '', editingIsNew: false,
    draftConditions: [], scopeMode: '', scopeDraft: new Set(), scopeConfigReturn: false, draggedStepId: '',
    draftFallbackPlanId: '', draftRecoveryNotice: ''
  };

  var byId = function (id) { return document.getElementById(id); };
  var deepCopy = function (value) { return JSON.parse(JSON.stringify(value)); };
  function esc(value) {
    var node = document.createElement('span');
    node.textContent = value == null || value === '' ? '—' : String(value);
    return node.innerHTML;
  }
  function fixed(value, digits) {
    if (value == null || value === '') return '—';
    var number = Number(value);
    return Number.isFinite(number) ? number.toFixed(digits == null ? 1 : digits) : '—';
  }
  function pricePercentileCell(row) {
    var value = row.price_percentile_5y;
    if (value == null || !Number.isFinite(Number(value))) return '<span class="unknown">—</span>';
    var audit = '通达信前复权五年股价分位｜截至 ' + (row.price_percentile_5y_as_of || row.qfq_as_of || '未知') +
      '｜窗口 ' + (row.price_percentile_5y_window_start || '未知') + ' 至 ' + (row.price_percentile_5y_window_end || '未知') +
      '｜样本 ' + (row.price_percentile_5y_sample_count == null ? '未知' : row.price_percentile_5y_sample_count + '日');
    return '<span title="' + esc(audit) + '">' + fixed(value, 1) + '%</span>';
  }
  function marketCapCell(row) {
    var value = row.total_market_cap;
    if (value == null || !Number.isFinite(Number(value))) return '<span class="unknown">—</span>';
    var audit = '总市值｜' + fixed(value, 2) + '亿元｜股价日期 ' + (row.price_date || '未知');
    return '<span title="' + esc(audit) + '">' + fixed(value, 1) + '亿</span>';
  }
  function industryTemperatureCell(row) {
    var value = row.industry_temperature;
    var ready = row.industry_temperature_status === 'ready' && value != null;
    if (!ready) {
      var missing = row.industry_temperature_status === 'stale' ? '温度快照未对齐' : '行业温度数据不足';
      return '<span class="unknown" title="' + missing + '">—</span>';
    }
    var trend = String(row.industry_temperature_trend || 'unknown');
    var trendClass = trend === 'warming' ? 'warming' : (trend === 'cooling' ? 'cooling' : 'unknown');
    var change = row.industry_temperature_change;
    var changeText = change == null ? '无前值' : (Number(change) > 0 ? '+' : '') + String(change);
    var previous = row.industry_temperature_previous == null ? '无前值' :
      (row.industry_temperature_previous_label || '未知') + ' ' + row.industry_temperature_previous + '级';
    var gap = row.industry_temperature_previous_gap_days == null ? '' : ' · ' + row.industry_temperature_previous_gap_days + '个交易日前';
    var audit = '行业温度截至 ' + (row.industry_temperature_as_of || '未知') +
      '｜' + (row.industry_temperature_window == null ? '未知' : row.industry_temperature_window + '日窗口') +
      '｜当前 ' + (row.industry_temperature_label || '未知') + ' ' + value + '级' +
      '｜前温 ' + previous + gap;
    return '<span class="industry-temperature" title="' + esc(audit) + '"><strong>' +
      esc(row.industry_temperature_label || '未知') + ' · ' + esc(value) + '级</strong><small class="' + trendClass + '">' +
      esc(row.industry_temperature_trend_label || '无前值') + ' ' + esc(changeText) + '</small></span>';
  }
  function trimmedUpDownVolumeRatio20Cell(row) {
    var status = String(row.up_down_volume_ratio_20_status || '');
    var value = row.up_down_volume_ratio_20;
    var valid = status === 'ok' && value !== null && value !== undefined && Number.isFinite(Number(value));
    var labels = {insufficient_history:'样本不足', insufficient_up_days:'上涨日不足',
      insufficient_down_days:'下跌日不足', zero_trimmed_down_volume:'剔除后无下跌量'};
    var label = valid ? fixed(value, 2) : (labels[status] || '—');
    var audit = '前复权截至 ' + (row.qfq_as_of || '未知') +
      '｜22日上下各剔除1个最大成交量日' +
      '｜上涨原始量 ' + (row.up_volume_sum_22_raw == null ? '未知' : fixed(row.up_volume_sum_22_raw, 0)) +
      '，剔除 ' + (row.up_volume_max_removed_22 == null ? '未知' : fixed(row.up_volume_max_removed_22, 0)) +
      '，剩余 ' + (row.up_volume_sum_22_trimmed == null ? '未知' : fixed(row.up_volume_sum_22_trimmed, 0)) +
      '｜下跌原始量 ' + (row.down_volume_sum_22_raw == null ? '未知' : fixed(row.down_volume_sum_22_raw, 0)) +
      '，剔除 ' + (row.down_volume_max_removed_22 == null ? '未知' : fixed(row.down_volume_max_removed_22, 0)) +
      '，剩余 ' + (row.down_volume_sum_22_trimmed == null ? '未知' : fixed(row.down_volume_sum_22_trimmed, 0));
    return '<span title="' + esc(audit) + '">' + label + '</span>';
  }
  function volumeMa50RatioCell(row) {
    var ratioStatus = String(row.volume_ma50_ratio_status || '');
    var value = row.volume_ma50_ratio;
    var valid = ratioStatus === 'ok' && value !== null && value !== undefined && Number.isFinite(Number(value));
    var label = valid ? fixed(value, 2) : ratioStatus === 'insufficient_history' ? '样本不足' : '—';
    var audit = '前复权截至 ' + (row.qfq_as_of || '未知') +
      '｜当日量 ' + (row.volume_current == null ? '未知' : fixed(row.volume_current, 0)) +
      '｜MA50量 ' + (row.volume_ma50 == null ? '未知' : fixed(row.volume_ma50, 0)) +
      '｜MA50包含当日；需50个有效交易日';
    return '<span title="' + esc(audit) + '">' + label + '</span>';
  }
  function upDownVolumeRatioCell(row) {
    var status = String(row.up_down_volume_ratio_50_status || '');
    var value = row.up_down_volume_ratio_50;
    var valid = status === 'ok' && value !== null && value !== undefined && Number.isFinite(Number(value));
    var label = valid ? fixed(value, 2) : status === 'insufficient_history' ? '样本不足' : status === 'no_down_volume' ? '无下跌量' : '—';
    var audit = '前复权截至 ' + (row.qfq_as_of || '未知') +
      '｜上涨量 ' + (row.up_volume_sum_50 == null ? '未知' : fixed(row.up_volume_sum_50, 0)) +
      '｜下跌量 ' + (row.down_volume_sum_50 == null ? '未知' : fixed(row.down_volume_sum_50, 0)) +
      '｜平盘量排除';
    return '<span title="' + esc(audit) + '">' + label + '</span>';
  }
  function apiError(payload, fallback) {
    return payload && payload.error && payload.error.message || fallback || '请求失败';
  }
  async function getJSON(url) {
    var response = await fetch(url, { cache: 'no-store' });
    var payload = await response.json();
    if (!response.ok || payload.ok === false) throw new Error(apiError(payload));
    return payload;
  }
  async function postJSON(url, body) {
    var response = await fetch(url, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    var payload = await response.json();
    if (!response.ok || payload.ok === false) {
      var error = new Error(apiError(payload));
      error.code = payload && payload.error && payload.error.code;
      throw error;
    }
    return payload;
  }
  function setStatus(message, isError) {
    var status = byId('strategy-status');
    if (!status) return;
    status.textContent = message || '';
    status.classList.toggle('is-error', Boolean(isError));
  }
  function setEvaluationBusy(busy) {
    var active = Boolean(busy);
    var topButton = byId('recalculate');
    var overviewButton = byId('overview-recalculate');
    if (topButton) {
      topButton.disabled = active;
      topButton.textContent = active ? '计算中…' : '重新计算';
    }
    if (overviewButton) {
      overviewButton.disabled = active;
      overviewButton.textContent = active ? '计算中…' : '开始选股 / 重新计算';
    }
    var workbench = byId('strategy-steps');
    if (workbench) workbench.setAttribute('aria-busy', active ? 'true' : 'false');
  }
  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'step-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 9);
  }
  function markDirty() {
    state.dirty = true;
    if (byId('dirty-state')) byId('dirty-state').textContent = '草稿未保存';
    saveDraft();
  }
  function saveDraft() {
    try {
      localStorage.setItem(DRAFT_KEY, JSON.stringify({
        scope: state.scope, steps: state.steps, selectedStepId: state.selectedStepId,
        currentPlanId: state.currentPlanId, planName: byId('plan-name').value,
        savedAt: new Date().toISOString()
      }));
    } catch (_) {}
  }
  function clearDraft() {
    try { localStorage.removeItem(DRAFT_KEY); } catch (_) {}
  }
  function draftIsCompatible(draft) {
    if (!draft || !Array.isArray(draft.steps) || !draft.scope) return false;
    if (!['all', 'csi300', 'main_board', 'chinext', 'star', 'dual_creative'].includes(draft.scope.stock_scope || 'all')) return false;
    if (!Array.isArray(draft.scope.industry_l2_codes || []) || !Array.isArray(draft.scope.concept_codes || [])) return false;
    return draft.steps.every(function (step) {
      if (!step || !Array.isArray(step.conditions)) return false;
      var seen = new Set();
      return step.conditions.every(function (condition) {
        var spec = conditionSpec(condition && condition.field);
        if (!spec || condition.operator !== spec.kind || seen.has(condition.field)) return false;
        seen.add(condition.field);
        if (spec.kind === 'multi') {
          var allowed = new Set((spec.options || []).map(function (item) { return String(item.value); }));
          return Array.isArray(condition.values) && condition.values.every(function (value) { return allowed.has(String(value)); });
        }
        if (spec.kind === 'select') {
          return (spec.options || []).some(function (item) { return String(item.value) === String(condition.value); });
        }
        if (spec.kind === 'range') {
          return ['min', 'max'].every(function (key) {
            var value = condition[key];
            if (value === null || value === undefined || value === '') return true;
            var number = Number(value);
            return Number.isFinite(number) && (spec.min == null || number >= spec.min) && (spec.max == null || number <= spec.max);
          });
        }
        return true;
      });
    });
  }
  function loadDraft() {
    try {
      var draft = JSON.parse(localStorage.getItem(DRAFT_KEY) || 'null');
      if (!draft || !Array.isArray(draft.steps) || !draft.scope) return false;
      var matchedPlan = state.plans.find(function (plan) { return plan.id === draft.currentPlanId; }) ||
        state.plans.find(function (plan) { return plan.name === String(draft.planName || '').trim(); });
      if (!draftIsCompatible(draft)) {
        state.draftFallbackPlanId = matchedPlan ? matchedPlan.id : '';
        state.draftRecoveryNotice = '草稿条件已过期或不兼容，已恢复已保存方案';
        clearDraft();
        return false;
      }
      state.currentPlanId = matchedPlan ? matchedPlan.id : '';
      state.scope = draft.scope;
      state.steps = draft.steps;
      var selectedExists = draft.selectedStepId === SCOPE_STEP_ID || state.steps.some(function (step) { return step.id === draft.selectedStepId; });
      state.selectedStepId = selectedExists ? draft.selectedStepId : SCOPE_STEP_ID;
      byId('plan-name').value = draft.planName || '';
      return true;
    } catch (_) { return false; }
  }

  function conditionSpec(field) { return state.capabilityById.get(field); }
  function allConditions() {
    return (state.capabilities && state.capabilities.groups || []).reduce(function (items, group) {
      return items.concat((group.conditions || []).map(function (condition) {
        return Object.assign({ groupLabel: group.label }, condition);
      }));
    }, []);
  }
  function requiredOptions(required) {
    return (((state.capabilities || {}).required_options || {})[required] || []);
  }
  function renderConditionPicker() {
    var used = new Set(state.draftConditions.map(function (item) { return item.field; }));
    byId('condition-picker').innerHTML = (state.capabilities.groups || []).map(function (group) {
      var options = (group.conditions || []).filter(function (item) { return !used.has(item.id); }).map(function (item) {
        return '<option value="' + esc(item.id) + '">' + esc(item.label) + '</option>';
      }).join('');
      return options ? '<optgroup label="' + esc(group.label) + '">' + options + '</optgroup>' : '';
    }).join('');
    byId('add-condition').disabled = !byId('condition-picker').value;
  }
  function newCondition(spec) {
    var condition = { field: spec.id, operator: spec.kind };
    if (spec.kind === 'range') { condition.min = null; condition.max = null; }
    if (spec.kind === 'multi') condition.values = [];
    if (spec.kind === 'select') condition.value = (spec.options[0] || {}).value || '';
    if (spec.kind === 'integer') condition.value = spec.min == null ? 1 : spec.min;
    if (spec.kind === 'date') condition.value = '';
    if (spec.kind === 'compound') condition.values = {};
    (spec.requires || []).forEach(function (key) { condition[key] = ''; });
    return condition;
  }
  var compoundLabels = {
    return_n_days: '交易日N', return_n_pct_min: '涨跌幅下限%', return_n_pct_max: '涨跌幅上限%',
    change_days_n: '交易日N', up_days_min: '上涨天数下限', up_days_max: '上涨天数上限',
    down_days_min: '下跌天数下限', down_days_max: '下跌天数上限',
    turnover_percentile_1y_cross_n: '分位上穿N（0–100）', turnover_percentile_1y_first_m: 'M交易日内首次（1–250）',
    swing_state: '结构状态', swing_entry_days: '刚进入1-5日'
  };
  var compoundInputAttrs = {
    turnover_percentile_1y_cross_n: ' min="0" max="100" step="0.1"',
    turnover_percentile_1y_first_m: ' min="1" max="250" step="1"'
  };
  function renderInputForCondition(condition, index) {
    var spec = conditionSpec(condition.field);
    if (!spec) return '<span class="unknown">未知条件</span>';
    var html = '';
    if (spec.kind === 'range') {
      html = '<div class="condition-inputs"><label class="dialog-field">下限<input type="number" step="any" data-cond-index="' + index + '" data-cond-key="min" value="' + esc(condition.min == null ? '' : condition.min) + '"></label><label class="dialog-field">上限<input type="number" step="any" data-cond-index="' + index + '" data-cond-key="max" value="' + esc(condition.max == null ? '' : condition.max) + '"></label></div>';
    } else if (spec.kind === 'multi') {
      html = '<div class="multi-options">' + (spec.options || []).map(function (option) {
        var checked = (condition.values || []).indexOf(option.value) >= 0 ? ' checked' : '';
        return '<label><input type="checkbox" data-cond-index="' + index + '" data-cond-multi="' + esc(option.value) + '"' + checked + '>' + esc(option.label) + '</label>';
      }).join('') + '</div>';
    } else if (spec.kind === 'select') {
      html = '<label class="dialog-field">选项<select data-cond-index="' + index + '" data-cond-key="value">' + (spec.options || []).map(function (option) { return '<option value="' + esc(option.value) + '"' + (condition.value === option.value ? ' selected' : '') + '>' + esc(option.label) + '</option>'; }).join('') + '</select></label>';
    } else if (spec.kind === 'integer' || spec.kind === 'date') {
      html = '<label class="dialog-field">数值<input type="' + (spec.kind === 'date' ? 'date' : 'number') + '" data-cond-index="' + index + '" data-cond-key="value" value="' + esc(condition.value || '') + '"' + (spec.min != null ? ' min="' + esc(spec.min) + '"' : '') + (spec.max != null ? ' max="' + esc(spec.max) + '"' : '') + '></label>';
    } else if (spec.kind === 'compound') {
      html = '<div class="condition-inputs">' + (spec.params || []).map(function (param) {
        if (param === 'swing_state') {
          var swing = conditionSpec('swing_state');
          return '<label class="dialog-field">结构状态<select multiple data-cond-index="' + index + '" data-compound-multi="' + param + '">' + (swing.options || []).map(function (option) { return '<option value="' + esc(option.value) + '"' + (((condition.values || {})[param] || []).indexOf(option.value) >= 0 ? ' selected' : '') + '>' + esc(option.label) + '</option>'; }).join('') + '</select></label>';
        }
        return '<label class="dialog-field">' + esc(compoundLabels[param] || param) + '<input type="number"' + (compoundInputAttrs[param] || ' step="any"') + ' data-cond-index="' + index + '" data-compound-key="' + esc(param) + '" value="' + esc((condition.values || {})[param] == null ? '' : condition.values[param]) + '"></label>';
      }).join('') + '</div>';
    }
    (spec.requires || []).forEach(function (required) {
      var label = required === 'annual_period' ? '年度报告期（如2025A）' : '季度报告期（如2026Q3）';
      var options = requiredOptions(required);
      if (required === 'annual_period' && options.length) {
        html += '<label class="dialog-field">' + label + '<select data-cond-index="' + index + '" data-cond-key="' + required + '"><option value="">-</option>' + options.map(function (option) {
          return '<option value="' + esc(option.value) + '"' + (condition[required] === option.value ? ' selected' : '') + '>' + esc(option.label) + '</option>';
        }).join('') + '</select></label>';
      } else {
        html += '<label class="dialog-field">' + label + '<input type="text" data-cond-index="' + index + '" data-cond-key="' + required + '" value="' + esc(condition[required] || '') + '"></label>';
      }
    });
    return html;
  }
  function renderConditionRows() {
    byId('condition-rows').innerHTML = state.draftConditions.map(function (condition, index) {
      var spec = conditionSpec(condition.field) || { label: condition.field, groupLabel: '' };
      var meta = [spec.groupLabel, spec.unit].filter(Boolean).join(' · ');
      return '<section class="condition-row" data-condition-index="' + index + '"><div class="condition-identity"><span class="condition-identity-icon" aria-hidden="true">▥</span><div><strong>' + esc(spec.label) + '</strong><small>' + esc(meta || '筛选条件') + '</small></div></div><div class="condition-editor">' + renderInputForCondition(condition, index) + '</div><button class="button danger condition-remove" type="button" data-remove-condition="' + index + '">⌫ 删除</button></section>';
    }).join('') || '<p class="unknown">尚未添加条件。每个正式步骤至少需要一个条件。</p>';
    renderConditionPicker();
  }
  function readConditionInputs() {
    byId('condition-rows').querySelectorAll('[data-cond-key]').forEach(function (input) {
      var condition = state.draftConditions[Number(input.dataset.condIndex)];
      var value = input.value.trim();
      condition[input.dataset.condKey] = input.type === 'number' ? (value === '' ? null : Number(value)) : value;
    });
    byId('condition-rows').querySelectorAll('[data-cond-multi]').forEach(function (input) {
      var condition = state.draftConditions[Number(input.dataset.condIndex)];
      condition.values = condition.values || [];
      var value = input.dataset.condMulti;
      var position = condition.values.indexOf(value);
      if (input.checked && position < 0) condition.values.push(value);
      if (!input.checked && position >= 0) condition.values.splice(position, 1);
    });
    byId('condition-rows').querySelectorAll('[data-compound-key]').forEach(function (input) {
      var condition = state.draftConditions[Number(input.dataset.condIndex)];
      condition.values = condition.values || {};
      var value = input.value.trim();
      condition.values[input.dataset.compoundKey] = value === '' ? null : Number(value);
    });
    byId('condition-rows').querySelectorAll('[data-compound-multi]').forEach(function (input) {
      var condition = state.draftConditions[Number(input.dataset.condIndex)];
      condition.values = condition.values || {};
      condition.values[input.dataset.compoundMulti] = Array.prototype.map.call(input.selectedOptions, function (option) { return option.value; });
    });
  }
  function openConditionDialog(stepId, isNew) {
    var step = state.steps.find(function (item) { return item.id === stepId; });
    if (!step) return;
    state.editingStepId = stepId; state.editingIsNew = Boolean(isNew);
    state.draftConditions = deepCopy(step.conditions || []);
    byId('condition-dialog-title').textContent = isNew ? '添加股票筛选步骤' : '编辑股票筛选步骤';
    byId('condition-step-index').textContent = state.steps.findIndex(function (item) { return item.id === stepId; }) + 2;
    byId('condition-step-name').value = step.name || '';
    renderConditionRows();
    byId('condition-dialog').showModal();
  }
  function applyConditionDialog() {
    readConditionInputs();
    var name = byId('condition-step-name').value.trim();
    if (!name) { setStatus('步骤名称不能为空。', true); return; }
    if (!state.draftConditions.length) { setStatus('每个步骤至少需要一个筛选条件。', true); return; }
    var step = state.steps.find(function (item) { return item.id === state.editingStepId; });
    if (!step) return;
    step.name = name; step.conditions = deepCopy(state.draftConditions);
    state.editingIsNew = false;
    byId('condition-dialog').close(); markDirty(); renderSteps(); evaluateStrategy();
  }

  function formatCondition(condition) {
    var spec = conditionSpec(condition.field) || { label: condition.field, options: [] };
    var suffix = spec.unit ? spec.unit : '';
    if (condition.operator === 'range') {
      var bounds = [];
      if (condition.min != null) bounds.push('≥ ' + condition.min + suffix);
      if (condition.max != null) bounds.push('≤ ' + condition.max + suffix);
      return spec.label + ' ' + bounds.join(' 且 ');
    }
    if (condition.operator === 'multi') {
      var map = new Map((spec.options || []).map(function (item) { return [item.value, item.label]; }));
      return spec.label + '：' + (condition.values || []).map(function (value) { return map.get(value) || value; }).join(' 或 ');
    }
    if (condition.operator === 'select') return spec.label + '：' + condition.value;
    if (condition.operator === 'integer' || condition.operator === 'date') return spec.label + '：' + condition.value;
    return spec.label + '：' + Object.keys(condition.values || {}).map(function (key) { return (compoundLabels[key] || key) + '=' + condition.values[key]; }).join('，');
  }
  function stepAudit(step) {
    var summary = (step.conditions || []).map(formatCondition).join('\n且 ');
    return summary || '尚未设置条件';
  }
  function renderOverview() {
    var evaluation = state.evaluation || {};
    var evaluatedSteps = evaluation.steps || [];
    var initial = Number((evaluation.initial_scope || {}).matched_count || 0);
    var final = evaluatedSteps.length ? Number(evaluatedSteps[evaluatedSteps.length - 1].matched_count || 0) : initial;
    var conditions = state.steps.reduce(function (total, step) { return total + (step.conditions || []).length; }, 0);
    var reduction = initial > 0 ? Math.max(0, (1 - final / initial) * 100) : 0;
    byId('overview-initial').textContent = initial ? initial.toLocaleString('zh-CN') : '-';
    byId('overview-final').textContent = initial ? final.toLocaleString('zh-CN') : '-';
    byId('overview-step-count').textContent = state.steps.length + 1;
    byId('overview-condition-count').textContent = conditions;
    byId('overview-reduction').textContent = initial > 0 ? reduction.toFixed(2) + '%' : '-';
    byId('steps-title').textContent = '筛选步骤（共' + (state.steps.length + 1) + '步）';
  }
  function renderSteps() {
    var resultMap = new Map(((state.evaluation || {}).steps || []).map(function (item) { return [item.id, item]; }));
    var initialScope = (state.evaluation || {}).initial_scope || {};
    renderOverview();
    byId('scope-step').classList.toggle('is-selected', state.selectedStepId === SCOPE_STEP_ID);
    byId('scope-input-count').textContent = initialScope.input_count == null ? '—' : Number(initialScope.input_count).toLocaleString('zh-CN');
    byId('scope-count').textContent = initialScope.matched_count == null ? '—' : Number(initialScope.matched_count).toLocaleString('zh-CN');
    if (!state.steps.length) {
      byId('filter-steps').innerHTML = '<div class="empty-steps">股票范围已作为第1步；点击“添加步骤”继续编排筛选条件。</div>';
      return;
    }
    byId('filter-steps').innerHTML = state.steps.map(function (step, index) {
      var audit = resultMap.get(step.id) || {};
      var input = audit.input_count == null ? '—' : Number(audit.input_count).toLocaleString('zh-CN');
      var matched = audit.matched_count == null ? '—' : Number(audit.matched_count).toLocaleString('zh-CN');
      return '<article class="strategy-step' + (state.selectedStepId === step.id ? ' is-selected' : '') + '" tabindex="0" draggable="true" data-step-id="' + esc(step.id) + '" title="点击编辑条件"><div class="step-tooltip">' + esc(stepAudit(step)) + '</div><div class="step-head"><div class="step-name"><span class="step-number">' + (index + 2) + '</span><strong>' + esc(step.name) + '</strong></div><span class="step-index step-badge">' + (step.conditions || []).length + '项</span></div><div class="step-count"><span>' + input + '</span><span>→</span><strong>' + matched + '</strong></div><button class="button view-step" type="button" data-view-step="' + esc(step.id) + '">查看清单</button><div class="step-actions"><button type="button" data-move-step="-1"' + (index === 0 ? ' disabled' : '') + '>上移</button><button type="button" data-move-step="1"' + (index === state.steps.length - 1 ? ' disabled' : '') + '>下移</button><button type="button" data-copy-step>复制</button><button type="button" data-delete-step>删除</button></div></article>';
    }).join('');
  }
  function moveStep(stepId, delta) {
    var index = state.steps.findIndex(function (item) { return item.id === stepId; });
    var target = index + delta;
    if (index < 0 || target < 0 || target >= state.steps.length) return;
    var moved = state.steps.splice(index, 1)[0]; state.steps.splice(target, 0, moved);
    markDirty(); renderSteps(); evaluateStrategy();
  }
  function copyStep(stepId) {
    var index = state.steps.findIndex(function (item) { return item.id === stepId; });
    if (index < 0) return;
    var copy = deepCopy(state.steps[index]); copy.id = uuid(); copy.name = copy.name + ' 副本';
    state.steps.splice(index + 1, 0, copy); state.selectedStepId = copy.id;
    markDirty(); renderSteps(); evaluateStrategy();
  }
  function deleteStep(stepId) {
    var index = state.steps.findIndex(function (item) { return item.id === stepId; });
    if (index < 0 || !window.confirm('删除这个筛选步骤？')) return;
    state.steps.splice(index, 1);
    if (state.selectedStepId === stepId) state.selectedStepId = (state.steps[Math.min(index, state.steps.length - 1)] || {}).id || SCOPE_STEP_ID;
    markDirty(); renderSteps(); evaluateStrategy();
  }
  function viewStepResults(stepId) {
    state.selectedStepId = stepId; state.page = 1; renderSteps(); evaluateStrategy();
  }

  function renderScopeSummary() {
    var industries = new Map(((state.scopeCatalog || {}).industries || []).map(function (item) { return [String(item.code), item.name]; }));
    var concepts = new Map(((state.scopeCatalog || {}).concepts || []).map(function (item) { return [String(item.code), item.name]; }));
    function names(codes, map) { return codes.length ? codes.map(function (code) { return map.get(String(code)) || code; }).join('、') : '不限'; }
    var industryNames = names(state.scope.industry_l2_codes, industries);
    var conceptNames = names(state.scope.concept_codes, concepts);
    byId('scope-summary').innerHTML = '<span>二级行业：<strong>' + esc(industryNames) + '</strong></span><span>概念：<strong>' + esc(conceptNames) + '</strong></span>';
    byId('stock-scope').value = state.scope.stock_scope || 'all';
    var boardLabel = byId('stock-scope').selectedOptions[0].textContent;
    byId('scope-step-summary').textContent = boardLabel + ' · 行业' +
      (state.scope.industry_l2_codes.length ? state.scope.industry_l2_codes.length + '项' : '不限') + ' · 概念' +
      (state.scope.concept_codes.length ? state.scope.concept_codes.length + '项' : '不限');
    byId('scope-step-tooltip').textContent = '方案独立范围｜大板块：' + boardLabel +
      '\n二级行业：' + industryNames + '\n概念：' + conceptNames;
  }
  function openScopeConfigDialog() {
    renderScopeSummary();
    var dialog = byId('scope-config-dialog');
    if (!dialog.open) dialog.showModal();
  }
  function openScopeDialog(mode) {
    var configDialog = byId('scope-config-dialog');
    state.scopeConfigReturn = configDialog.open;
    if (configDialog.open) configDialog.close();
    state.scopeMode = mode;
    var isIndustry = mode === 'industry';
    state.scopeDraft = new Set(isIndustry ? state.scope.industry_l2_codes : state.scope.concept_codes);
    byId('scope-dialog-title').textContent = isIndustry ? '选择二级行业' : '选择概念';
    byId('scope-dialog-description').textContent = '同类多选取并集，与大板块及另一类范围取交集。';
    byId('scope-search').value = '';
    renderScopeOptions(); byId('scope-dialog').showModal();
  }
  function renderScopeOptions() {
    var query = byId('scope-search').value.trim().toLowerCase();
    var items = state.scopeMode === 'industry' ? (state.scopeCatalog.industries || []) : (state.scopeCatalog.concepts || []);
    items = items.filter(function (item) { return !query || String(item.name).toLowerCase().indexOf(query) >= 0 || String(item.code).toLowerCase().indexOf(query) >= 0; });
    byId('scope-options').innerHTML = items.map(function (item) {
      var code = String(item.code), checked = state.scopeDraft.has(code) ? ' checked' : '';
      return '<label class="scope-option"><input type="checkbox" data-scope-code="' + esc(code) + '"' + checked + '><span>' + esc(item.name) + '</span><small>' + Number(item.member_count || 0).toLocaleString('zh-CN') + '只</small></label>';
    }).join('') || '<p class="unknown">没有匹配项。</p>';
    byId('scope-selected-count').textContent = '已选择 ' + state.scopeDraft.size + ' 项';
  }
  function applyScopeDialog() {
    var values = Array.from(state.scopeDraft).sort();
    if (state.scopeMode === 'industry') state.scope.industry_l2_codes = values;
    else state.scope.concept_codes = values;
    byId('scope-dialog').close(); renderScopeSummary(); markDirty(); state.page = 1; evaluateStrategy();
    if (state.scopeConfigReturn) { state.scopeConfigReturn = false; openScopeConfigDialog(); }
  }

  function requestBody() {
    return {
      scope: deepCopy(state.scope), steps: deepCopy(state.steps), selected_step_id: state.selectedStepId,
      page: state.page, page_size: 50, sort: state.sort, direction: state.direction
    };
  }
  function evaluateStrategy() {
    state.runSequence += 1;
    if (state.evaluationRunning) {
      state.evaluationQueued = true;
      setStatus('条件已更新，当前计算完成后将自动重算…', false);
      return;
    }
    runEvaluationLoop();
  }
  async function runEvaluationLoop() {
    state.evaluationRunning = true;
    setEvaluationBusy(true);
    try {
      while (true) {
        state.evaluationQueued = false;
        var sequence = state.runSequence;
        var incompleteStep = state.steps.find(function (step) { return !(step.conditions || []).length; });
        if (incompleteStep) {
          renderSteps();
          setStatus('存在未完成的筛选步骤「' + (incompleteStep.name || '未命名步骤') + '」，请先添加条件；已保留上次成功结果。', true);
          break;
        }
        setStatus(state.evaluation ? '正在按最新条件重新计算；当前仍显示上次成功结果…' : '正在计算全部步骤…', false);
        try {
          var payload = await postJSON(API.evaluate, requestBody());
          if (sequence !== state.runSequence || state.evaluationQueued) continue;
          state.evaluation = payload;
          if (byId('data-as-of')) byId('data-as-of').textContent = payload.data_as_of || '未知';
          byId('scope-count').textContent = Number((payload.initial_scope || {}).matched_count || 0).toLocaleString('zh-CN');
          renderSteps(); renderResults();
          var initialCount = Number((payload.initial_scope || {}).matched_count || 0);
          var lastStep = (payload.steps || [])[Math.max(0, (payload.steps || []).length - 1)] || payload.initial_scope || {};
          var finalCount = Number(lastStep.matched_count || 0);
          var recovered = state.draftRecoveryNotice ? state.draftRecoveryNotice + '；' : '';
          state.draftRecoveryNotice = '';
          setStatus(recovered + '计算完成：' + initialCount.toLocaleString('zh-CN') + ' → ' + finalCount.toLocaleString('zh-CN') + '只。', false);
          break;
        } catch (error) {
          if (sequence !== state.runSequence || state.evaluationQueued) continue;
          if (error.code === 'incomparable_financial_sort' && (state.sort === 'annual_total' || state.sort === 'quarterly_total')) {
            state.sort = 'symbol'; state.direction = 'asc'; state.page = 1; byId('result-sort').value = 'symbol';
            state.runSequence += 1;
            setStatus('候选池包含不同财务模型或报告期，已恢复按股票代码排序并自动重算。', true);
            continue;
          }
          setStatus('重新计算失败：' + error.message + '；已保留上次成功结果，可再次重试。', true);
          break;
        }
      }
    } finally {
      state.evaluationRunning = false;
      state.evaluationQueued = false;
      setEvaluationBusy(false);
    }
  }
  function financialCell(row, kind) {
    var score = row[kind + '_total'];
    var period = row[kind + '_period'] || '报告期未知';
    var model = row.financial_model_label || row.financial_model_code || '模型未知';
    var scoreText = fixed(score, 0);
    var financialAudit = model + '｜' + period;
    var extra = '';
    if (kind === 'quarterly' && score == null && row.financial_previous_quarterly_score != null) {
      extra = '<small>上一可信 ' + fixed(row.financial_previous_quarterly_score, 0) + '｜' + esc(row.financial_previous_quarterly_period || '期间未知') + '</small>';
    }
    return '<span class="' + (score == null ? 'unknown' : Number(score) >= 70 ? 'score-good' : 'score-risk') + '" title="' + esc(financialAudit) + '" aria-label="评分 ' + esc(scoreText) + '；' + esc(financialAudit) + '">' + scoreText + '</span>' + extra;
  }
  function renderResults() {
    var payload = state.evaluation;
    var meta = payload && payload.list_meta || {};
    var modelKeys = Object.keys(meta.financial_model_distribution || {});
    var annualKeys = Object.keys(meta.annual_period_distribution || {}).filter(function (key) { return key !== 'pending'; });
    var quarterKeys = Object.keys(meta.quarterly_period_distribution || {}).filter(function (key) { return key !== 'pending'; });
    var annualComparable = modelKeys.length === 1 && annualKeys.length === 1 && !((meta.annual_period_distribution || {}).pending);
    var quarterComparable = modelKeys.length === 1 && quarterKeys.length === 1 && !((meta.quarterly_period_distribution || {}).pending);
    var annualOption = byId('result-sort').querySelector('option[value="annual_total"]');
    var quarterOption = byId('result-sort').querySelector('option[value="quarterly_total"]');
    annualOption.disabled = Boolean(payload) && !annualComparable;
    quarterOption.disabled = Boolean(payload) && !quarterComparable;
    annualOption.title = annualOption.disabled ? '仅同一模型、同一报告期可排序' : '';
    quarterOption.title = quarterOption.disabled ? '仅同一模型、同一报告期可排序' : '';
    if (!payload || !state.selectedStepId) {
      byId('results-title').textContent = '选股结果';
      byId('result-rows').innerHTML = '<tr><td colspan="15" class="unknown">请选择步骤下方的“查看清单”。</td></tr>';
      byId('results-meta').textContent = '尚未选择步骤。';
      byId('result-page-meta').textContent = '第 1 / 1 页';
      byId('pagination').innerHTML = '';
      return;
    }
    var step = state.steps.find(function (item) { return item.id === state.selectedStepId; });
    var selectedName = state.selectedStepId === SCOPE_STEP_ID ? '股票范围' : (step ? step.name : '当前步骤');
    byId('results-title').textContent = '选股结果（共' + Number(payload.total_matched || 0).toLocaleString('zh-CN') + '只）';
    byId('results-meta').textContent = selectedName + '｜共 ' + Number(payload.total_matched || 0).toLocaleString('zh-CN') + '只｜数据 ' + (payload.data_as_of || '未知');
    var rows = payload.rows || [];
    byId('result-rows').innerHTML = rows.map(function (row) {
      var swing = row.swing_structure || {};
      var structure = swing.state || '数据不足';
      var stars = swing.star_count == null ? '' : '｜' + (swing.tendency_label || '') + ' ' + swing.star_count + '星';
      var priceText = fixed(row.price, 2);
      var priceAudit = '不复权｜' + (row.price_date || '日期未知');
      var turnoverText = fixed(row.turnover_percentile_1y, 1) + '%';
      var turnoverAudit = row.turnover_percentile_1y_as_of || payload.data_as_of || '日期未知';
      var structureText = structure + stars;
      var structureAudit = swing.last_bar_date || row.qfq_as_of || payload.data_as_of || '日期未知';
      var structureContent = row.market && row.symbol && structureAudit !== '日期未知'
        ? '<button type="button" class="swing-chart-link" data-swing-chart="1" data-market="' + esc(row.market) + '" data-symbol="' + esc(row.symbol) + '" data-name="' + esc(row.stock_name || '') + '" data-date="' + esc(structureAudit) + '" aria-label="查看' + esc(row.stock_name || row.symbol) + '前复权K线与峰谷证据">' + esc(structureText) + '</button>'
        : esc(structureText);
      return '<tr><td class="stock-cell"><strong><a class="stock-link" href="/stock-analysis.html?market=' + encodeURIComponent(row.market) + '&symbol=' + encodeURIComponent(row.symbol) + '&name=' + encodeURIComponent(row.stock_name || row.symbol) + '">' + esc(row.stock_name || row.symbol) + '</a></strong><small>' + esc(row.market) + ' ' + esc(row.symbol) + '</small></td><td title="' + esc(priceAudit) + '" aria-label="现价 ' + esc(priceText) + '；' + esc(priceAudit) + '">' + priceText + '</td><td>' + pricePercentileCell(row) + '</td><td>' + marketCapCell(row) + '</td><td>' + fixed(row.mrs_score, 1) + '<small>' + esc(row.mrs_label || '') + '</small></td><td>' + financialCell(row, 'annual') + '</td><td>' + financialCell(row, 'quarterly') + '</td><td title="' + esc(turnoverAudit) + '" aria-label="换手分位 ' + esc(turnoverText) + '；数据日期 ' + esc(turnoverAudit) + '">' + turnoverText + '</td><td>' + volumeMa50RatioCell(row) + '</td><td>' + trimmedUpDownVolumeRatio20Cell(row) + '</td><td>' + upDownVolumeRatioCell(row) + '</td><td>' + fixed(row.pe_ttm, 2) + '</td><td class="structure-cell" title="' + esc(structureAudit) + '">' + structureContent + '</td><td>' + esc(row.industry_level_2_name || row.industry || '未分类') + '</td><td>' + industryTemperatureCell(row) + '</td></tr>';
    }).join('') || '<tr><td colspan="15" class="unknown">该步骤没有满足条件的股票。</td></tr>';
    var totalPages = Number(payload.total_pages || 1);
    byId('result-page-meta').textContent = '第 ' + state.page + ' / ' + totalPages + ' 页';
    byId('pagination').innerHTML = '<button class="button" type="button" data-page="' + (state.page - 1) + '"' + (state.page <= 1 ? ' disabled' : '') + '>上一页</button><button class="button" type="button" data-page="' + (state.page + 1) + '"' + (state.page >= totalPages ? ' disabled' : '') + '>下一页</button>';
  }

  var swingChartDialog = byId('swing-chart-dialog');
  var swingChartSvg = byId('swing-chart-svg');
  var swingChartMacd = byId('swing-chart-macd');
  var swingChartMeta = byId('swing-chart-meta');
  var swingChartController = null;
  var swingChartTrigger = null;
  var swingKlineChart = null;
  var swingChartData = null;
  var swingChartBars = null;
  function renderSwingViewport(viewport) {
    if (!swingChartBars || !swingChartData) return;
    SwingChart.renderOverlay(swingChartData, swingKlineChart);
    PriceTrendChart.renderMacd(swingChartMacd, swingChartBars, viewport);
  }
  function setSwingWindow(size) {
    if (!swingKlineChart || !swingChartBars) return;
    swingKlineChart.setPreset(size);
    renderSwingViewport(swingKlineChart.visible);
    swingChartDialog.querySelectorAll('[data-swing-window]').forEach(function (button) {
      button.classList.toggle('is-active', Number(button.dataset.swingWindow) === size);
    });
  }
  async function showSwingChart(trigger) {
    if (!swingChartDialog || !swingChartSvg || !swingChartMeta) return;
    if (typeof SwingChart === 'undefined' || typeof PriceTrendChart === 'undefined') {
      swingChartMeta.textContent = 'K线组件未加载，无法绘制前复权峰谷证据。';
      if (!swingChartDialog.open) swingChartDialog.showModal();
      return;
    }
    if (swingChartController) swingChartController.abort();
    var controller = new AbortController();
    swingChartController = controller;
    swingChartTrigger = trigger;
    swingChartData = null; swingChartBars = null;
    swingChartDialog.querySelector('.swing-chart-scroll').hidden = true;
    swingChartMeta.textContent = trigger.dataset.symbol + '｜正在计算单股当前最新有效前复权结构（表格结构截至 ' + trigger.dataset.date + '）…';
    if (!swingChartDialog.open) swingChartDialog.showModal();
    var query = new URLSearchParams({market: trigger.dataset.market, symbol: trigger.dataset.symbol});
    try {
      var responses = await Promise.all([
        fetch('/api/swing-structure?' + query.toString(), {signal: controller.signal}),
        fetch('/api/stock-rps-history?symbol=' + encodeURIComponent(trigger.dataset.symbol), {signal: controller.signal}),
        import('./kline-chart.js?v=20261111-price-rps-nointerp-a')
      ]);
      var payload = await responses[0].json();
      var rps = await responses[1].json().catch(function () { return {ok:false}; });
      if (controller.signal.aborted || !swingChartDialog.open) return;
      if (!responses[0].ok || !payload.ok) throw new Error(payload.error && payload.error.message || '结构证据无法读取');
      var data = payload.data || {};
      var observation = data.observation || {};
      if (data.market !== trigger.dataset.market || data.symbol !== trigger.dataset.symbol ||
          !data.as_of_date || observation.last_bar_date !== data.as_of_date ||
          observation.status !== 'ok' || data.price_basis !== 'tdx_export_qfq' ||
          data.source_type !== 'live_qfq' || !observation.source_sha256) {
        throw new Error('当前前复权源、证券代码或结构证据不一致，拒绝绘制。');
      }
      var rpsOk = responses[1].ok && rps.ok && rps.symbol === trigger.dataset.symbol;
      var evidence = SwingChart.chartEvidence(data, rpsOk ? rps.history : []);
      var KlineChart = responses[2].KlineChart;
      if (!swingKlineChart) swingKlineChart = new KlineChart(swingChartSvg, {marginRight:48, interpolateRps:false});
      swingChartData = data; swingChartBars = evidence.bars;
      swingKlineChart.onViewportChange = function (viewport) {
        renderSwingViewport(viewport);
        swingChartDialog.querySelectorAll('[data-swing-window]').forEach(function (button) { button.classList.remove('is-active'); });
      };
      swingChartDialog.querySelector('.swing-chart-scroll').hidden = false;
      swingKlineChart.load(evidence.bars, evidence.rpsHistory, 120);
      renderSwingViewport(swingKlineChart.visible);
      swingChartDialog.querySelectorAll('[data-swing-window]').forEach(function (button) {
        button.classList.toggle('is-active', Number(button.dataset.swingWindow) === 120);
      });
      swingChartMeta.textContent = trigger.dataset.symbol + ' ' + (data.name || trigger.dataset.name || '') +
        '｜表格结构截至 ' + trigger.dataset.date + '（已发布快照）｜单股当前前复权截至 ' + data.as_of_date + '（本地即时计算；可能与表格状态不同）' +
        '｜结构 ' + (observation.state || '证据不足') + '｜有效日线 ' + evidence.bars.length + ' 根｜实心峰谷=确认，虚线圈=候选' +
        (SwingChart.verifiedBox(observation) ? '｜箱体检验通过：前三组边界／第四组核验' : '｜当前无通过检验的箱体') + '｜RPS' +
        (evidence.rpsAsOf ? '截至 ' + evidence.rpsAsOf + (evidence.rpsAsOf === data.as_of_date ? '' : '（当日缺失，不补值）') : '不可用（未绘制）') +
        (rpsOk ? '' : '；RPS接口读取失败');
    } catch (error) {
      if (controller.signal.aborted || !swingChartDialog.open) return;
      swingChartDialog.querySelector('.swing-chart-scroll').hidden = true;
      swingChartData = null; swingChartBars = null;
      swingChartMeta.textContent = '无法绘制当前前复权结构：' + (error.message || '未知错误');
    }
  }
  byId('result-rows').addEventListener('click', function (event) {
    var trigger = event.target.closest('[data-swing-chart]');
    if (trigger) showSwingChart(trigger);
  });
  swingChartDialog.querySelectorAll('[data-swing-window]').forEach(function (button) {
    button.addEventListener('click', function () { setSwingWindow(Number(button.dataset.swingWindow)); });
  });
  swingChartDialog.querySelector('.swing-chart-close').addEventListener('click', function () { swingChartDialog.close(); });
  swingChartDialog.addEventListener('click', function (event) { if (event.target === swingChartDialog) swingChartDialog.close(); });
  swingChartDialog.addEventListener('close', function () {
    if (swingChartDialog.open) return;
    if (swingChartController) swingChartController.abort();
    if (swingChartTrigger && swingChartTrigger.isConnected) swingChartTrigger.focus();
    swingChartController = null; swingChartTrigger = null; swingChartData = null; swingChartBars = null;
  });

  function renderPlans() {
    byId('strategy-select').innerHTML = '<option value="">未命名方案</option>' + state.plans.map(function (plan) { return '<option value="' + esc(plan.id) + '">' + esc(plan.name) + '</option>'; }).join('');
    byId('strategy-select').value = state.currentPlanId || '';
    byId('delete-plan').disabled = !state.currentPlanId;
  }
  function loadPlan(planId) {
    var plan = state.plans.find(function (item) { return item.id === planId; });
    state.currentPlanId = plan ? plan.id : '';
    if (plan) {
      state.scope = deepCopy(plan.scope); state.steps = deepCopy(plan.steps);
      state.selectedStepId = SCOPE_STEP_ID;
      byId('plan-name').value = plan.name; if (byId('saved-at')) byId('saved-at').textContent = plan.updated_at || '未知';
      state.dirty = false; if (byId('dirty-state')) byId('dirty-state').textContent = '已保存'; clearDraft();
    } else {
      state.scope = { stock_scope: 'all', industry_l2_codes: [], concept_codes: [] };
      state.steps = []; state.selectedStepId = SCOPE_STEP_ID; byId('plan-name').value = ''; if (byId('saved-at')) byId('saved-at').textContent = '未保存'; state.dirty = true;
    }
    state.page = 1; renderPlans(); renderScopeSummary(); renderSteps(); evaluateStrategy();
  }
  async function reloadPlans(selectedId) {
    var payload = await getJSON(API.plans); state.plans = payload.plans || [];
    if (selectedId) state.currentPlanId = selectedId;
    renderPlans();
  }
  async function savePlan(asCopy) {
    var name = byId('plan-name').value.trim();
    if (asCopy) {
      var entered = window.prompt('另存为方案名称', state.currentPlanId ? name + ' 副本' : name);
      if (entered == null) return;
      name = entered.trim(); byId('plan-name').value = name;
    }
    if (!name) { setStatus('请输入方案名称。', true); return; }
    if (!state.steps.length) { setStatus('至少添加一个筛选步骤后才能保存。', true); return; }
    try {
      var body = { name: name, scope: state.scope, steps: state.steps };
      if (state.currentPlanId && !asCopy) body.id = state.currentPlanId;
      var payload = await postJSON(API.save, body);
      state.currentPlanId = payload.plan.id; state.dirty = false; clearDraft();
      if (byId('saved-at')) byId('saved-at').textContent = payload.plan.updated_at; if (byId('dirty-state')) byId('dirty-state').textContent = '已保存';
      await reloadPlans(payload.plan.id); setStatus('方案已保存到服务端JSON。', false);
    } catch (error) { setStatus(error.message, true); }
  }
  async function deletePlan() {
    if (!state.currentPlanId || !window.confirm('删除当前方案？此操作不会删除股票数据。')) return;
    try {
      await postJSON(API.remove, { id: state.currentPlanId });
      await reloadPlans(''); loadPlan(''); setStatus('方案已删除。', false);
    } catch (error) { setStatus(error.message, true); }
  }

  function bindEvents() {
    byId('add-step').addEventListener('click', function () {
      if (state.steps.length >= 20) { setStatus('最多允许20个步骤。', true); return; }
      var step = { id: uuid(), name: '步骤 ' + (state.steps.length + 2), conditions: [] };
      state.steps.push(step); state.selectedStepId = step.id; renderSteps(); openConditionDialog(step.id, true);
    });
    byId('add-condition').addEventListener('click', function () {
      readConditionInputs(); var spec = conditionSpec(byId('condition-picker').value); if (!spec) return;
      state.draftConditions.push(newCondition(spec)); renderConditionRows();
    });
    byId('condition-rows').addEventListener('click', function (event) {
      var button = event.target.closest('[data-remove-condition]'); if (!button) return;
      readConditionInputs(); state.draftConditions.splice(Number(button.dataset.removeCondition), 1); renderConditionRows();
    });
    byId('apply-conditions').addEventListener('click', applyConditionDialog);
    byId('condition-dialog').addEventListener('cancel', function () {
      if (state.editingIsNew) {
        state.steps = state.steps.filter(function (step) { return step.id !== state.editingStepId; });
        state.selectedStepId = (state.steps[0] || {}).id || SCOPE_STEP_ID; renderSteps();
      }
      state.editingIsNew = false;
    });
    document.querySelectorAll('[data-close]').forEach(function (button) { button.addEventListener('click', function () {
      var dialog = byId(button.dataset.close);
      if (dialog.id === 'condition-dialog' && state.editingIsNew) {
        state.steps = state.steps.filter(function (step) { return step.id !== state.editingStepId; }); state.selectedStepId = (state.steps[0] || {}).id || SCOPE_STEP_ID; renderSteps();
      }
      state.editingIsNew = false; dialog.close();
      if (dialog.id === 'scope-dialog' && state.scopeConfigReturn) {
        state.scopeConfigReturn = false; openScopeConfigDialog();
      }
    }); });
    byId('filter-steps').addEventListener('click', function (event) {
      var card = event.target.closest('[data-step-id]'); if (!card) return;
      var id = card.dataset.stepId;
      if (event.target.closest('[data-view-step]')) return viewStepResults(id);
      if (event.target.closest('[data-move-step]')) return moveStep(id, Number(event.target.closest('[data-move-step]').dataset.moveStep));
      if (event.target.closest('[data-copy-step]')) return copyStep(id);
      if (event.target.closest('[data-delete-step]')) return deleteStep(id);
      openConditionDialog(id, false);
    });
    byId('filter-steps').addEventListener('keydown', function (event) {
      var card = event.target.closest('[data-step-id]'); if (!card || event.target !== card) return;
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); openConditionDialog(card.dataset.stepId, false); }
      if (event.altKey && event.key === 'ArrowLeft') moveStep(card.dataset.stepId, -1);
      if (event.altKey && event.key === 'ArrowRight') moveStep(card.dataset.stepId, 1);
    });
    byId('filter-steps').addEventListener('dragstart', function (event) { var card = event.target.closest('[data-step-id]'); if (!card) return; state.draggedStepId = card.dataset.stepId; card.classList.add('is-dragging'); });
    byId('filter-steps').addEventListener('dragover', function (event) { if (event.target.closest('[data-step-id]')) event.preventDefault(); });
    byId('filter-steps').addEventListener('drop', function (event) {
      event.preventDefault(); var target = event.target.closest('[data-step-id]'); if (!target || target.dataset.stepId === state.draggedStepId) return;
      var from = state.steps.findIndex(function (item) { return item.id === state.draggedStepId; }); var to = state.steps.findIndex(function (item) { return item.id === target.dataset.stepId; });
      if (from < 0 || to < 0) return; var moved = state.steps.splice(from, 1)[0]; state.steps.splice(to, 0, moved); markDirty(); renderSteps(); evaluateStrategy();
    });
    byId('filter-steps').addEventListener('dragend', function () { state.draggedStepId = ''; renderSteps(); });
    byId('scope-edit').addEventListener('click', openScopeConfigDialog);
    byId('scope-config-done').addEventListener('click', function () { byId('scope-config-dialog').close(); });
    byId('scope-step').addEventListener('click', function (event) {
      if (event.target.closest('button')) return;
      openScopeConfigDialog();
    });
    byId('scope-step').addEventListener('keydown', function (event) {
      if (event.target !== this || (event.key !== 'Enter' && event.key !== ' ')) return;
      event.preventDefault(); openScopeConfigDialog();
    });
    byId('scope-view-results').addEventListener('click', function () { viewStepResults(SCOPE_STEP_ID); });
    byId('industry-scope-open').addEventListener('click', function () { openScopeDialog('industry'); });
    byId('concept-scope-open').addEventListener('click', function () { openScopeDialog('concept'); });
    byId('scope-search').addEventListener('input', renderScopeOptions);
    byId('scope-options').addEventListener('change', function (event) { if (!event.target.dataset.scopeCode) return; if (event.target.checked) state.scopeDraft.add(event.target.dataset.scopeCode); else state.scopeDraft.delete(event.target.dataset.scopeCode); renderScopeOptions(); });
    byId('scope-clear-draft').addEventListener('click', function () { state.scopeDraft.clear(); renderScopeOptions(); });
    byId('scope-apply').addEventListener('click', applyScopeDialog);
    byId('clear-scope').addEventListener('click', function () { state.scope.industry_l2_codes = []; state.scope.concept_codes = []; renderScopeSummary(); markDirty(); evaluateStrategy(); });
    byId('stock-scope').addEventListener('change', function () { state.scope.stock_scope = this.value; renderScopeSummary(); markDirty(); state.page = 1; evaluateStrategy(); });
    byId('strategy-select').addEventListener('change', function () { if (state.dirty && !window.confirm('切换方案会丢弃当前未保存草稿，是否继续？')) { this.value = state.currentPlanId; return; } loadPlan(this.value); });
    byId('plan-name').addEventListener('input', markDirty);
    byId('save-plan').addEventListener('click', function () { savePlan(false); });
    byId('save-as-plan').addEventListener('click', function () { savePlan(true); });
    byId('delete-plan').addEventListener('click', deletePlan);
    byId('recalculate').addEventListener('click', evaluateStrategy);
    byId('overview-recalculate').addEventListener('click', evaluateStrategy);
    byId('result-sort').addEventListener('change', function () { state.sort = this.value; state.direction = state.sort === 'symbol' ? 'asc' : 'desc'; state.page = 1; evaluateStrategy(); });
    document.querySelector('thead').addEventListener('click', function (event) { var button = event.target.closest('[data-sort]'); if (!button) return; if (state.sort === button.dataset.sort) state.direction = state.direction === 'asc' ? 'desc' : 'asc'; else { state.sort = button.dataset.sort; state.direction = state.sort === 'symbol' ? 'asc' : 'desc'; } byId('result-sort').value = state.sort; state.page = 1; evaluateStrategy(); });
    byId('pagination').addEventListener('click', function (event) { var button = event.target.closest('[data-page]'); if (!button || button.disabled) return; state.page = Number(button.dataset.page); evaluateStrategy(); });
  }

  async function init() {
    bindEvents(); renderSteps();
    try {
      var payloads = await Promise.all([getJSON(API.capabilities), getJSON(API.plans), getJSON(API.scopes)]);
      state.capabilities = payloads[0];
      allConditions().forEach(function (item) { state.capabilityById.set(item.id, item); });
      state.plans = payloads[1].plans || []; state.scopeCatalog = payloads[2];
      renderPlans(); renderScopeSummary();
      var draftLoaded = loadDraft();
      if (!draftLoaded && state.plans.length) loadPlan(state.draftFallbackPlanId || state.plans[0].id);
      else { renderPlans(); renderScopeSummary(); renderSteps(); evaluateStrategy(); }
    } catch (error) { setStatus(error.message, true); }
  }

  window.moveStep = moveStep;
  window.copyStep = copyStep;
  window.deleteStep = deleteStep;
  window.openConditionDialog = openConditionDialog;
  window.applyConditionDialog = applyConditionDialog;
  window.viewStepResults = viewStepResults;
  init();
})();
