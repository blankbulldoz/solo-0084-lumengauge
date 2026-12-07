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
  $('measurement').replaceChildren(badge(pair.state));
  if(pair.state==='paired') {
    $('measurement').append(element('p',`${pair.session} · 相差 ${pair.skew} 刻度`,'detail'));
    $('measurement').append(table(['方向','读数编号','误差区间 dBm','判断'],Object.entries(data.evidence.directions).map(([k,r])=>[k==='ab'?'甲 → 乙':'乙 → 甲',r.reading,interval(r.observed),badge(r.state)])));
  }
}
