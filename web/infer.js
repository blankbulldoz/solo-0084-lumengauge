import {request} from './api.js';
import {$, announce} from './controls.js';
import {element, interval, scalar, badge, table, status} from './format.js';

// 与 examples/inference-demo.json 配套的三个演示场景；参数即后端 infer 入参。
const DEMO_REVISION = 'BN-INF1';
const PRESETS = {
  overlap: {target: 'TR', nm: 1310, direction: 'ab', as_of: 130, max_skew: 10},
  conflict: {target: 'TR', nm: 1310, direction: 'ab', as_of: 260, max_skew: 10},
  missing: {target: 'TR', nm: 1550, direction: 'ab', as_of: 400, max_skew: 10},
};
const RELATION_LABEL = {
  missing: '清单未声明该波长/方向谱（缺厂家谱）',
  declared_inside_inferred: '清单声明范围落在测得共同区间内',
  inferred_inside_declared: '测得共同区间落在清单声明范围内',
  overlap: '测得区间与清单声明部分重叠',
  disjoint: '测得共同区间与清单声明互斥',
  aggregate_conflict: '光路之间约束冲突，无共同区间',
  declared_only: '该器件未被光路引用，仅有清单声明',
  not_applicable: '—',
};

let portfolio = null;
let getIdentity = () => null;
let loadDemoBatch = null;
let runSeq = 0;

export function initInference(getId, loadDemo) {
  getIdentity = getId;
  loadDemoBatch = loadDemo;
  $('infer-form').addEventListener('submit', event => {
    event.preventDefault();
    runInference().catch(error => announce(error.message, true));
  });
  document.querySelectorAll('[data-preset]').forEach(button => {
    button.addEventListener('click', () => runPreset(button.dataset.preset).catch(error => announce(error.message, true)));
  });
  showPlaceholder();
}

export function setInferencePortfolio(data) {
  portfolio = data;
  const select = $('infer-target');
  select.replaceChildren();
  for (const segment of data.segments) {
    const option = document.createElement('option');
    option.value = segment.id;
    option.textContent = `${segment.id} · ${segment.label}`;
    select.append(option);
  }
  if ([...select.options].some(option => option.value === 'TR')) select.value = 'TR';
  showPlaceholder();
}

function showPlaceholder() {
  const root = $('infer-result');
  if (!root) return;
  root.replaceChildren(element('p', '选择器件、核对波长、方向与观察截止条件后点击“反推可行区间”。默认载入的演示清单中，TR（北站/西站共用无源段）@1310 正向可直接核对重叠约束；也可一键载入“反推演示批次”体验三种情况。', 'empty'));
}

function readForm() {
  const nm = $('infer-nm').valueAsNumber;
  const asOf = $('infer-asof').valueAsNumber;
  const maxSkew = $('infer-skew').valueAsNumber;
  if (!Number.isInteger(nm) || nm < 800 || nm > 1800) throw new Error('核对波长必须是 800–1800 的整数 nm');
  if (!Number.isInteger(asOf) || asOf < 0) throw new Error('观察截至刻度必须是非负整数');
  if (!Number.isInteger(maxSkew) || maxSkew < 0 || maxSkew > 3600) throw new Error('双端允许时间差必须是 0–3600 的整数');
  const target = $('infer-target').value;
  if (!target) throw new Error('请先选择器件');
  return {target, nm, direction: $('infer-direction').value, as_of: asOf, max_skew: maxSkew};
}

function applyPresetForm(preset) {
  $('infer-target').value = preset.target;
  $('infer-nm').value = preset.nm;
  $('infer-direction').value = preset.direction;
  $('infer-asof').value = preset.as_of;
  $('infer-skew').value = preset.max_skew;
}

export async function runPreset(name) {
  const preset = PRESETS[name];
  if (!preset) throw new Error('未知演示场景');
  if (!portfolio || portfolio.revision !== DEMO_REVISION) {
    if (typeof loadDemoBatch !== 'function') throw new Error('请先载入反推演示批次');
    await loadDemoBatch();
  }
  applyPresetForm(preset);
  return runInference();
}

export async function runInference() {
  const id = getIdentity();
  if (!id) throw new Error('请先载入清单');
  const params = readForm();
  const sequence = ++runSeq;
  const root = $('infer-result');
  root.replaceChildren(element('p', '正在按配对与区间规则反推…', 'mini'));
  let result;
  try {
    result = await request('infer', {id, ...params});
  } catch (error) {
    if (sequence === runSeq) root.replaceChildren(element('p', '反推失败：' + error.message, 'error'));
    throw error;
  }
  if (sequence !== runSeq) return result;
  showInference(result);
  announce(`反推完成：${result.target} @${result.nm}nm ${result.direction_label} · ${status(result.overall)}`);
  return result;
}

function powerText(value) {
  return `${scalar(value)} dBm`;
}

function relationBadge(code) {
  const span = element('span', RELATION_LABEL[code] || code, 'status infer-rel ' + code);
  return span;
}

function field(label, value) {
  const wrap = element('div', null, 'infer-field');
  wrap.append(element('dt', label), element('dd', null));
  if (value instanceof Node) wrap.lastElementChild.append(value);
  else wrap.lastElementChild.textContent = value;
  return wrap;
}

function readingLine(read) {
  if (!read) return element('span', '—');
  const node = element('div', null, 'infer-reading');
  node.append(element('span', `${read.id}（${read.endpoint === 'a' ? '甲端' : '乙端'}）刻度 ${read.tick} · ${read.session}`, 'detail'));
  node.append(element('span', `读数 ${powerText(read.power)} ± ${scalar(read.error)} dB → 误差区间 ${interval(read.observed)} dBm · 读数波长 ${read.nm} nm`, null));
  return node;
}

function evidenceCard(evidence) {
  const card = element('article', null, 'infer-card ' + evidence.status);
  const header = element('header', null, 'infer-card-head');
  header.append(element('strong', `${evidence.channel} · ${evidence.label}`), badge(evidence.status));
  card.append(header);

  if (evidence.pair) {
    const pair = evidence.pair;
    const pairNode = element('div', null, 'infer-pair');
    pairNode.append(element('p', `配对组 ${pair.session} · 双端刻度差 ${pair.skew}`, 'detail'));
    pairNode.append(table(['端点读数', '编号', '刻度', '波长', '功率 ± 误差'], [
      ['甲端 a', pair.a.id, String(pair.a.tick), `${pair.a.nm} nm`, `${scalar(pair.a.power)} ± ${scalar(pair.a.error)} dBm`],
      ['乙端 b', pair.b.id, String(pair.b.tick), `${pair.b.nm} nm`, `${scalar(pair.b.power)} ± ${scalar(pair.b.error)} dBm`],
    ]));
    card.append(pairNode);
  } else {
    card.append(element('p', '未形成有效双端配对（见排除原因）。', 'infer-reason'));
  }

  const grid = element('dl', null, 'infer-grid');
  grid.append(field('发射端规格', `${evidence.transmitter} 发送区间 ${interval(evidence.tx_interval)} dBm（发送波长以该模块为准）`));
  if (evidence.receive_reading) {
    grid.append(field('接收读数与误差', readingLine(evidence.receive_reading)));
  }
  const traceRows = evidence.segment_trace.map(entry => [
    entry.id, entry.label, entry.loss ? interval(entry.loss) + ' dB' : '缺谱',
  ]);
  if (traceRows.length) {
    grid.append(field('路径其余段损耗（按方向顺序）', table(['器件', '名称', '该波长方向损耗'], traceRows)));
  }
  const knownText = evidence.known_loss ? `${interval(evidence.known_loss)} dB`
    : evidence.partial_known_loss ? `已归集 ${interval(evidence.partial_known_loss)} dB；缺段 ${evidence.missing_segments.join('、')}` : '—';
  grid.append(field('其余已知段合计 R', knownText));
  if (evidence.observed) grid.append(field('读数误差区间 O', `${interval(evidence.observed)} dBm`));
  if (evidence.raw_bounds) {
    grid.append(field('反解原始界', `x ≥ ${evidence.raw_bounds[0]}（0.1 dB），x ≤ ${evidence.raw_bounds[1]}（0.1 dB）`));
  }
  const constraintNode = element('span', null, 'infer-x-value');
  constraintNode.textContent = evidence.constraint ? `x ∈ ${interval(evidence.constraint)} dB（非负，整数边界 [${evidence.constraint[0]}, ${evidence.constraint[1]}]，单位 0.1 dB）` : '无法给出';
  grid.append(field('测得约束（本工具反推）', constraintNode));
  grid.append(field('清单已声明范围', evidence.declared_target ? `${interval(evidence.declared_target)} dB（厂家谱，未被本工具改动）` : '清单在该波长/方向无谱'));
  card.append(grid);

  for (const reason of evidence.reasons) card.append(element('p', reason, 'infer-reason' + (evidence.status === 'usable' ? ' ok' : '')));
  return card;
}

export function showInference(result) {
  const root = $('infer-result');
  root.replaceChildren();

  const banner = element('div', null, 'infer-banner infer-overall-' + result.overall);
  const head = element('div', null, 'infer-banner-head');
  head.append(badge(result.overall));
  head.append(relationBadge(result.declared_relation));
  banner.append(head);
  banner.append(element('h3', result.headline));

  const figures = element('div', null, 'infer-figures');
  figures.append(field('共同可行区间（测得）', result.common_interval ? `${interval(result.common_interval)} dB` : '无共同区间'));
  figures.append(field('清单已声明范围', result.declared_interval ? `${interval(result.declared_interval)} dB` : '未声明（缺厂家谱）'));
  figures.append(field('核对条件', `${result.nm} nm · ${result.direction_label} · 截止刻度 ${result.as_of} · 允许时差 ${result.max_skew}`));
  figures.append(field('证据计数', `引用 ${result.counts.referencing} 条 · 有效参与 ${result.counts.usable} 条 · 排除 ${result.counts.excluded} 条 · 自身矛盾 ${result.counts.self_conflict} 条`));
  banner.append(figures);
  banner.append(element('p', result.notice, 'infer-disclaimer'));
  root.append(banner);

  if (result.conflict) {
    const box = element('section', null, 'infer-conflict');
    box.append(element('h3', `互斥约束：冲突光路及各自约束（间隔 ${result.conflict.gap_text}）`));
    const rows = result.conflict.pairs.map(pair => [
      `${pair.a} · ${pair.a_label}`, interval(pair.a_constraint) + ' dB',
      `${pair.b} · ${pair.b_label}`, interval(pair.b_constraint) + ' dB',
      `${result.conflict.gap_text}（${result.conflict.gap} 个 0.1 dB）`,
    ]);
    box.append(table(['光路 A 及其约束', 'A 约束', '光路 B 及其约束', 'B 约束', '下界超出'], rows));
    box.append(element('p', '交集为空时本工具只报告冲突，不选择、不合并、不改写任何一条约束或清单谱值。', 'detail'));
    root.append(box);
  }

  const summaryRows = result.evidences.map(e => [
    `${e.channel} · ${e.label}`,
    e.pair ? `${e.pair.session} / 时差 ${e.pair.skew}` : '无配对',
    e.receive_reading ? `${e.receive_reading.id} @${e.receive_reading.nm}nm` : '—',
    e.constraint ? interval(e.constraint) + ' dB' : '—',
    e.declared_target ? interval(e.declared_target) + ' dB' : '无声明',
    badge(e.status),
  ]);
  const summaryTable = table(['引用光路', '选用配对', '接收读数', '测得约束 x', '清单声明', '参与状态'], summaryRows);
  summaryTable.classList.add('infer-summary-table');
  root.append(element('h3', '逐条约束对照（测得约束 ≠ 清单声明范围）'));
  root.append(summaryTable);

  root.append(element('h3', '证据逐条核对（配对、规格、误差、其余段损耗与反解过程）'));
  const cards = element('div', null, 'infer-cards');
  for (const evidence of result.evidences) cards.append(evidenceCard(evidence));
  root.append(cards);

  root.append(element('p', result.method + ' 推算式：x ≥ max(0, 发送下界 − 其余损耗上界 − 读数区间上界)；x ≤ 发送上界 − 其余损耗下界 − 读数区间下界。所有边界单位为 0.1 dB/dBm 整数。', 'detail infer-formula'));
}
