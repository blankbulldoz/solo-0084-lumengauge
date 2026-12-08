import {$} from './controls.js';
import {element, scalar, interval, badge, table, status} from './format.js';
export function showList(portfolio, summary, current, select) {
  $('channels').replaceChildren();
  for (const channel of portfolio.channels) {
    const result = summary.results.find(r => r.channel === channel.id);
    const button=element('button',channel.label,'channel' + (channel.id === current ? ' selected' : ''));
    button.append(element('small',channel.id + ' · ' + status(result.qualification.state)));
    button.onclick=()=>select(channel.id); $('channels').append(button);
  }
  $('totals').textContent = `通过 ${summary.counts.accept} · 待复核 ${summary.counts.review} · 不通过 ${summary.counts.reject}`;
}
function chart(budget) {
  const track = element('div',null,'bar-track');
  const prediction=budget.prediction;
  if (!prediction) return track;
  const low=Math.min(budget.rx[0],prediction[0]), high=Math.max(budget.rx[1],prediction[1],low+1);
  for (const [range,cls] of [[budget.rx,'bar-window'],[prediction,'bar-prediction']]) {
    const bar=element('div',null,cls);bar.style.left=(range[0]-low)/(high-low)*100+'%';bar.style.width=(range[1]-range[0])/(high-low)*100+'%';track.append(bar);
  }
  return track;
}
function reasonText(reasons, sessionReason) {
  const all = [...(reasons || [])];
  if (sessionReason && !all.includes(sessionReason)) all.push(sessionReason);
  return all.length ? all.map(status).join('、') : '有效';
}
function evidenceDetail(pair) {
  const wrap = element('div', null, 'evidence-detail');
  wrap.append(element('p', `证据优先 · 新鲜期 ${pair.freshness} 刻度 · 误差界 ${scalar(pair.max_error)} dB`, 'mini'));
  const candidateRows = pair.candidates.map(item => [
    item.session,
    item.a.id + ' / ' + item.b.id,
    item.skew,
    badge(item.eligible ? 'eligible' : 'reference'),
    reasonText(item.reasons.a) + ' ｜ ' + reasonText(item.reasons.b),
  ]);
  wrap.append(element('h4', '同组完整配对候选（不跨组拼对）'));
  wrap.append(table(['测量组', '甲/乙读数编号', '时差', '资格', '各端落选理由'], candidateRows));
  const observationRows = pair.observations
    .slice()
    .sort((x, y) => x.session.localeCompare(y.session) || x.endpoint.localeCompare(y.endpoint))
    .map(row => [
      row.session,
      row.endpoint === 'a' ? '甲端' : '乙端',
      row.id,
      row.tick,
      row.nm + ' nm',
      scalar(row.error) + ' dB',
      badge(row.valid ? 'consistent' : 'wrong_wave'),
      reasonText(row.reasons, row.session_reason),
      row.usable ? '采用' : '参考',
    ]);
  wrap.append(element('h4', '各端读数有效性与落选理由'));
  wrap.append(table(['测量组', '端点', '读数编号', '刻度', '波长', '仪表误差', '有效性', '落选理由', '用途'], observationRows));
  if (pair.state === 'unpaired') {
    wrap.append(element('p', '没有合格完整配对：以上观测只能参考，验收保持待复核或维持既有明确不通过结论。', 'mini'));
  }
  return wrap;
}
export function showInspection(data, channel) {
  $('channel-title').textContent = channel.label;
  $('qualification').replaceChildren(badge(data.qualification.state));
  $('budget').replaceChildren();
  const loss_traceRows=[];
  for (const [key,b] of Object.entries(data.budget)) {
    const label=key === 'ab' ? '甲 → 乙' : '乙 → 甲';
    const card=element('section',null,'direction');card.append(element('h4',`${label} · ${b.nm} nm`),badge(b.state),element('p',interval(b.prediction)+' dBm','number'),chart(b),element('p','接收窗口 '+interval(b.rx)+' dBm','detail'),element('p',`低侧余量 ${scalar(b.low_margin)} / 高侧余量 ${scalar(b.high_margin)} dB`,'detail'));
    $('budget').append(card);
    for (const entry of b.loss_trace.entries) loss_traceRows.push([label,entry.label,interval(entry.loss),interval(entry.cumulative)]);
  }
  $('loss_trace').replaceChildren(table(['方向','器件','损耗 dB','累计损耗 dB'],loss_traceRows));
  const pair=data.pair;
  $('measurement').replaceChildren(badge(pair.state), badge(data.mode));
  if(pair.state==='paired') {
    $('measurement').append(element('p',`${pair.session} · 相差 ${pair.skew} 刻度`,'detail'));
    $('measurement').append(table(['方向','读数编号','误差区间 dBm','判断'],Object.entries(data.evidence.directions).map(([k,r])=>[k==='ab'?'甲 → 乙':'乙 → 甲',r.reading,interval(r.observed),badge(r.state)])));
  } else if (data.mode !== 'evidence') {
    const sessions = (pair.sessions || []).join('、') || '无';
    $('measurement').append(element('p', '当前截止时刻与允许时差内无同组双端配对，保留可用测量组：' + sessions, 'detail'));
  }
  if (data.mode === 'evidence') $('measurement').append(evidenceDetail(pair));
}
