import {$, selectOptions, announce} from './controls.js';
import {element, badge, interval, table, status} from './format.js';

let current = null;

export function setSegments(portfolio) {
  current = portfolio;
  selectOptions($('target'), portfolio.segments, s => s.id, s => s.label);
  function preview() {
    const s = portfolio.segments.find(s => s.id === $('target').value);
    if (s) $('candidate').value = JSON.stringify({label: s.label, profiles: s.profiles}, null, 2);
  }
  $('target').onchange = preview;
  preview();
  $('trial-result').replaceChildren();
  $('drill-a').onclick = () => fillControl('a');
  $('drill-b').onclick = () => fillControl('b');
}

function trSegment() {
  return current && current.segments.find(s => s.id === 'TR');
}

function fillControl(kind) {
  try {
    const tr = trSegment();
    if (!tr) throw new Error('当前清单没有共用器件 TR（南北公用无源段），无法运行对照演练');
    const candidate = JSON.parse(JSON.stringify({label: tr.label, profiles: tr.profiles}));
    const cell = nm => candidate.profiles.find(p => p.nm === nm);
    const forward1310 = cell(1310);
    if (!forward1310) throw new Error('TR 缺少 1310 nm 谱，无法构造对照演练');
    forward1310.ab = [14, 19];
    if (kind === 'b') {
      const reverse1490 = cell(1490);
      if (!reverse1490) throw new Error('TR 缺少 1490 nm 谱，无法构造双向对照演练');
      reverse1490.ba = [20, 30];
    }
    $('target').value = 'TR';
    $('candidate').value = JSON.stringify(candidate, null, 2);
    $('trial-mode').value = 'directional';
    announce(kind === 'a'
      ? '已填入对照 A：TR 仅改 1310 nm 甲→乙损耗；点击“演练替换”查看逐方向继承证明。'
      : '已填入对照 B：TR 的 1310 正向与 1490 反向损耗同改；点击“演练替换”查看补测要求。');
  } catch (error) {
    announce(error.message, true);
  }
}

function renderSummary(panel, summary) {
  const box = element('div', null, 'inh-summary');
  box.append(element('p',
    `方向继承汇总：签成通过 ${summary.decisions.accept} 条光路 · 待补测/复核 ${summary.decisions.review} 条 · 不通过 ${summary.decisions.reject} 条。`,
    'mini'));
  if (summary.required_measurements.length) {
    box.append(element('p', '必须补测的接收方向（不得因另一方向读数一致而签通过）：', 'detail'));
    const list = element('ul', null, 'remeasure-list');
    for (const item of summary.required_measurements) {
      const reasons = item.reason_codes.map(code => status(code)).join('、');
      list.append(element('li',
        `${item.channel} · ${item.label}：${status(item.status)}；旧读数身份 ${item.old_reading_id || '无'}；理由：${reasons}`));
    }
    box.append(list);
  }
  panel.append(box);
}

function renderDirection(panel, direction) {
  const card = element('section', null, 'inh-direction');
  const title = element('div', null, 'inh-title');
  title.append(element('strong', `${direction.label} · 适用 ${direction.wavelength} nm`));
  title.append(badge(direction.status));
  card.append(title);

  if (direction.old_reading_identity) {
    const reading = direction.old_reading;
    card.append(element('p',
      `旧读数身份 ${direction.old_reading_identity}（端点 ${reading.endpoint} · 组 ${direction.pair_session} · 现场刻度 ${reading.tick} · 配置来源 ${direction.source_revision}）`,
      'detail lineage'));
  } else {
    card.append(element('p', '原同组配对中没有属于该接收方向的读数，没有可继承的读数身份。', 'detail'));
  }

  if (direction.reason_codes.length) {
    const reasons = element('div', null, 'reason-list');
    for (const code of direction.reason_codes) reasons.append(badge(code));
    card.append(reasons);
    card.append(element('p',
      direction.status === 'unprovable'
        ? '证明不完整（缺谱或波长问题），不算未受影响；该方向必须补测后才能验收。'
        : '方向的端点、路径、波长或损耗谱存在参数变化；即使候选预算仍显示储备充足，也必须明确补测，旧读数不得继承。',
      'detail warn'));
  } else {
    card.append(element('p',
      '证明通过：实际端点、有序器件顺序、适用波长与各段该方向损耗闭区间逐项一致，可继承该方向旧读数及配置来源。',
      'detail ok'));
  }

  const proofRows = direction.proof_entries.map(entry => [
    `${entry.label}（${entry.segment}）`,
    `${entry.nm} nm · ${entry.direction === 'ab' ? '甲→乙' : '乙→甲'}`,
    interval(entry.old_loss),
    interval(entry.candidate_loss),
    entry.loss_changed ? '参数不同' : '一致',
  ]);
  card.append(table(['有序器件', '适用谱/方向', '原方向损耗 dB', '候选方向损耗 dB', '参数比对'], proofRows));
  card.append(element('p',
    `实际端点：发 ${direction.endpoints.old.transmitter.id} → 收 ${direction.endpoints.old.receiver.id}（候选 ${direction.endpoints.candidate.unchanged ? '相同' : '已变化'}）；`
    + `遍历顺序：${direction.traversal.old.join(' → ')}`, 'detail'));

  if (direction.inherited_evidence) {
    const evidence = direction.inherited_evidence;
    const line = element('p', null, 'detail evidence-line');
    line.append('继承读数候选复核：');
    line.append(badge(evidence.state));
    line.append(document.createTextNode(`　读数 ${evidence.reading} · 误差区间 ${interval(evidence.observed)} dBm · 来源配置 ${evidence.lineage.source_config_revision}`));
    card.append(line);
  }
  panel.append(card);
}

function renderInheritance(panel, inheritance) {
  const box = element('div', null, 'inh-box');
  const head = element('div', null, 'inh-head');
  box.append(element('h4', '按方向证据继承复核'));
  head.append(element('span', '候选结论：', 'detail'));
  head.append(badge(inheritance.decision.state));
  head.append(element('span',
    `（继承 ${inheritance.decision.inherited_count} 个方向 / 须补测 ${inheritance.decision.remeasure_count} 个；候选预算状态 ${status(inheritance.decision.budget_state)}）`,
    'detail'));
  box.append(head);
  for (const direction of Object.values(inheritance.directions)) renderDirection(box, direction);
  panel.append(box);
}

export function showTrial(result) {
  const panel = $('trial-result');
  panel.replaceChildren();
  const modeText = result.mode === 'directional' ? '按方向证明继承' : '保守模式（不继承旧读数）';
  panel.append(element('p', `模式：${modeText}；影响 ${result.affected.length} 条光路；独立 ${result.untouched.length} 条。`, 'mini'));
  if (result.inheritance_summary) renderSummary(panel, result.inheritance_summary);
  for (const row of result.affected) {
    panel.append(element('h3', row.channel));
    const head = element('div', null, 'trial-row-head');
    head.append(element('span', '候选完整重算：', 'detail'));
    head.append(badge(row.delta.new_qualification));
    if (row.inheritance) {
      head.append(element('span', '方向继承复核：', 'detail'));
      head.append(badge(row.inheritance.decision.state));
    }
    panel.append(head);
    panel.append(table(['方向', '功率边界变化 dB', '候选预算'],
      Object.entries(row.delta.directions).map(([key, value]) => [
        key === 'ab' ? '甲→乙' : '乙→甲', interval(value.power_change), badge(value.new_state)])));
    panel.append(element('p',
      row.delta.observations_invalidated
        ? '保守重算：候选配置标识与旧读数不同，原双端配对不参与候选复核。'
        : '候选当前缺少同配置新读数。', 'detail'));
    if (row.inheritance) renderInheritance(panel, row.inheritance);
  }
}
