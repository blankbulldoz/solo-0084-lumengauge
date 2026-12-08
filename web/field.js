import {$} from './controls.js';
import {element, badge, table, status} from './format.js';

const REASON_LABELS = {
  budget_unresolved: '方向预算未决（波长不配或缺损耗谱）',
  no_resource: '无支持该波长且能到达位置的人员/仪表工窗',
  contention: '工窗争用或时差限制，完整双端组无法成立'
};
const END_LABEL = {a: '甲端', b: '乙端'};

export function buildTemplate(portfolio) {
  const places = new Set();
  const channels = portfolio.channels.map(c => {
    const a = c.label.split('/')[0].trim() + '·甲';
    const b = (c.label.split('/')[1] || c.label).trim() + '·乙';
    places.add(a); places.add(b);
    return {channel: c.id, priority: 10, duration: 4, location_a: a, location_b: b};
  });
  const placeList = [...places].sort();
  return {
    name: portfolio.name + ' · 现场测量方案',
    as_of: Number($('asof').value) || 120,
    max_skew: Number($('skew').value) || 10,
    channels,
    staff: [
      {id: 'S-1', places: placeList, windows: [[100, 120]]},
      {id: 'S-2', places: placeList, windows: [[100, 120]]}
    ],
    meters: [
      {id: 'M-1', carrier: 'S-1', nms: [1310, 1490, 1550], error: 3, places: placeList, windows: [[100, 120]]},
      {id: 'M-2', carrier: 'S-2', nms: [1310, 1490, 1550], error: 5, places: placeList, windows: [[100, 120]]}
    ]
  };
}

function endRows(group) {
  return group.ends.map(e => [
    END_LABEL[e.endpoint], e.staff, e.meter, `${e.nm} nm`,
    `${e.start} – ${e.finish}`, e.location, badge(e.assurance)
  ]);
}

export function showPlan(result) {
  $('field-title').textContent = result.name;
  const c = result.coverage;
  $('field-coverage').replaceChildren(element('span',
    `请求 ${c.requested} · 已排 ${c.scheduled}（窗口可保证 ${c.assured} · 现场复核 ${c.field_check}）`, 'mini'));
  const groups = $('field-groups');
  groups.replaceChildren();
  if (!result.groups.length) groups.append(element('p', '没有可成立的完整双端测量组。', 'empty'));
  for (const g of result.groups) {
    const card = element('section', null, 'direction');
    card.append(element('h4', `组 ${g.group} · ${g.channel} · 优先级 ${g.priority}`), badge(g.assurance));
    card.append(element('p', `双端完成相差 ${g.skew} 刻度（允许 ${result.max_skew}），均不晚于截止 ${result.as_of}`, 'detail'));
    card.append(table(['端点', '人员', '仪表', '收端波长', '占用区间 [起, 完成)', '位置', '窗口判断'], endRows(g)));
    groups.append(card);
  }
  const unscheduled = $('field-unscheduled');
  unscheduled.replaceChildren();
  if (!result.unscheduled.length) {
    unscheduled.append(element('p', '全部待验收光路均已排入完整双端组。', 'detail'));
  } else {
    unscheduled.append(table(['光路', '优先级', '端点', '未安排理由'], result.unscheduled.flatMap(u =>
      u.reasons.map(r => [u.channel, u.priority, r.endpoint === 'group' ? '整组' : END_LABEL[r.endpoint],
        REASON_LABELS[r.reason] || status(r.reason)]))));
  }
  $('field-message').textContent = result.search.limited
    ? '方案已生成，但搜索空间触顶，可能不是全局最优。' : '方案已生成，清单与实测数据未被修改。';
}

function placementRows(placements) {
  return placements.map(p => p.state === 'blocked'
    ? [p.channel, END_LABEL[p.endpoint], '未安排', '—', '—', badge('missing')]
    : [p.channel, END_LABEL[p.endpoint], `${p.start} – ${p.finish}`, p.staff, p.meter, badge(p.assurance)]);
}

export function showDemo(demo) {
  $('field-narrative').textContent = demo.narrative;
  const panel = $('field-demo-panel');
  panel.replaceChildren();
  const naive = demo.naive;
  const failed = naive.pairs.filter(p => !p.valid).length;
  panel.append(element('h3', `便捷逐端安排 · 有效组 ${naive.valid_groups}/${naive.pairs.length}`));
  panel.append(table(['光路', '端点', '占用区间', '人员', '仪表', '窗口判断'], placementRows(naive.placements)));
  for (const pair of naive.pairs) {
    panel.append(element('p', `${pair.channel}：${pair.detail}`, pair.valid ? 'detail' : 'mini error'));
  }
  panel.append(element('p', failed ? `其中 ${failed} 条光路的双端读数无法交接，属于无效配对。` : '全部配对有效。', 'mini'));
  const complete = demo.complete;
  panel.append(element('h3', `完整组安排 · 有效组 ${complete.groups.length}/${complete.coverage.requested}`));
  for (const g of complete.groups) {
    const card = element('section', null, 'direction');
    card.append(element('h4', `组 ${g.group} · ${g.channel}`), badge(g.assurance),
      element('p', `双端相差 ${g.skew} 刻度，满足允许值 ${complete.max_skew}，可支持现场复核。`, 'detail'),
      table(['端点', '人员', '仪表', '波长', '占用区间 [起, 完成)', '位置', '窗口判断'], endRows(g)));
    panel.append(card);
  }
  if (complete.unscheduled.length) {
    panel.append(table(['未安排光路', '理由'], complete.unscheduled.flatMap(u =>
      u.reasons.map(r => [u.channel, REASON_LABELS[r.reason] || status(r.reason)]))));
  }
  $('field-input').value = JSON.stringify(demo.scenario, null, 2);
  showPlan(complete);
}
