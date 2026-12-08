import {$} from './controls.js';
import {element, badge, interval, scalar, table, status} from './format.js';
let portfolio = null, runCount = 0;
const history = [];
export function setSelection(data) {
  portfolio = data;
  runCount = 0;
  history.length = 0;
  $('select-result').replaceChildren();
  fillSelectionTemplate();
}
export function fillSelectionTemplate() {
  if (!portfolio) return;
  $('select-request').value = JSON.stringify(template(portfolio), null, 2);
}
function template(data) {
  const lower = profiles => profiles.map(p => ({nm: p.nm,
    ab: [Math.max(0, p.ab[0] - 5), Math.max(0, p.ab[1] - 5)],
    ba: [Math.max(0, p.ba[0] - 5), Math.max(0, p.ba[1] - 5)]}));
  return {required: data.channels.map(c => c.id), cost_limit: 100,
    reserve: Math.max(...data.optics.map(o => o.reserve)),
    positions: data.segments.map(s => ({target: s.id,
      candidates: [{key: 'c1', label: s.label + '·低损候选', cost: 10, profiles: lower(s.profiles)}]}))};
}
const DIRECTION = key => key === 'ab' ? '甲→乙' : '乙→甲';
function choicesTable(choices) {
  return table(['器件位置', '选择', '费用'], choices.map(c =>
    [c.target + ' · ' + c.label, c.kept ? '保留原器件' : c.key + ' · ' + c.option, c.cost]));
}
export function showSelection(result) {
  runCount += 1;
  history.unshift({n: runCount, result});
  if (history.length > 5) history.pop();
  const panel = $('select-result');
  panel.replaceChildren();
  if (history.length > 1) {
    panel.append(element('h3', '最近求解'));
    panel.append(table(['次', '结果', '费用', '实际替换'], history.map(run => [
      '#' + run.n, badge(run.result.status),
      run.result.status === 'feasible' ? run.result.solution.cost : '—',
      run.result.status === 'feasible' ? run.result.solution.replacements + ' 处' : '—'])));
  }
  if (result.status === 'feasible') {
    panel.append(element('p', `可行 · 总费用 ${result.solution.cost} · 实际替换 ${result.solution.replacements} 处 · 组合空间 ${result.combinations} · 更便宜但被否决 ${result.cheaper_rejected} 个`, 'mini'));
    panel.append(choicesTable(result.solution.choices));
    panel.append(element('h3', '必须光路双向验收（对比原配置）'));
    for (const row of result.required) {
      const baseline = result.baseline.find(b => b.channel === row.channel);
      panel.append(element('h4', row.channel));
      panel.append(table(['方向', '原状态', '新状态', '新预测 dBm', '低/高余量 dB'],
        Object.entries(row.directions).map(([key, d]) => [
          DIRECTION(key), badge(baseline.directions[key].state), badge(d.state), interval(d.prediction),
          d.prediction ? scalar(d.low_margin) + ' / ' + scalar(d.high_margin) : '—'])));
    }
    panel.append(element('h3', '其他受影响光路风险'));
    if (result.affected.length) {
      panel.append(table(['光路', '原状态', '新状态', '风险', '方向变化'], result.affected.map(a => [
        a.channel, badge(a.before), badge(a.after), badge(a.risk),
        Object.entries(a.directions).map(([k, v]) => `${DIRECTION(k)} ${status(v.before)}→${status(v.after)}`).join('；')])));
    } else panel.append(element('p', '无其他光路引用被替换器件。', 'detail'));
    if (result.untouched.length) panel.append(element('p', '独立光路：' + result.untouched.join('、'), 'detail'));
    panel.append(element('p', result.note + '；演练配置标识 ' + result.revision, 'detail'));
  } else {
    const blockers = {cost: '费用限制', power: '方向功率约束'};
    panel.append(element('p', `无可行方案 · 瓶颈：${blockers[result.blocker]}`, 'mini'));
    const a = result.analysis;
    panel.append(element('p', `组合 ${result.combinations} · 费用内 ${a.within_cost} · 功率达标 ${a.power_ok}` +
      (a.cheapest_power_ok_cost == null ? ' · 任何费用下均无法满足方向功率约束'
        : ` · 达标最低费用 ${a.cheapest_power_ok_cost}（上限 ${result.cost_limit}）`), 'detail'));
    panel.append(element('h3', '最接近可行的候选'));
    result.nearest.forEach((near, i) => {
      panel.append(element('h4', `候选 ${i + 1} · 费用 ${near.cost}${near.over_cost ? '（超上限）' : ''} · 替换 ${near.replacements} 处`));
      panel.append(choicesTable(near.choices));
      const unmet = [];
      if (near.over_cost) unmet.push(['—', '—', badge('cost'), `费用 ${near.cost} 超过上限 ${result.cost_limit}`]);
      for (const v of near.violations) unmet.push([v.channel, DIRECTION(v.direction), badge(v.constraint),
        v.prediction ? `预测 ${interval(v.prediction)} / 窗口 ${interval(v.rx)}`
                     : (v.constraint === 'unknown' ? '缺谱器件：' + v.missing.join('、') : '—')]);
      if (unmet.length) panel.append(table(['光路', '方向', '未满足约束', '详情'], unmet));
    });
    panel.append(element('p', result.note, 'detail'));
  }
}
