import {$, selectOptions} from './controls.js';
import {element, badge, interval, table} from './format.js';
export function setSegments(portfolio) {
  selectOptions($('target'),portfolio.segments,s=>s.id,s=>s.label);
  function preview(){const s=portfolio.segments.find(s=>s.id===$('target').value);if(s)$('candidate').value=JSON.stringify({label:s.label,profiles:s.profiles},null,2);}
  $('target').onchange=preview;preview();$('trial-result').replaceChildren();
}
export function showTrial(result) {
  const panel=$('trial-result');panel.replaceChildren(element('p',`影响 ${result.affected.length} 条光路；独立 ${result.untouched.length} 条。`,'mini'));
  for (const row of result.affected) panel.append(element('h3',row.channel), badge(row.delta.new_qualification), table(['方向','功率边界变化 dB','候选预算'],Object.entries(row.delta.directions).map(([k,v])=>[k==='ab'?'甲→乙':'乙→甲',interval(v.power_change),badge(v.new_state)])),element('p',row.delta.observations_invalidated?'原配置读数已失效，需重新测量。':'候选当前缺新读数。','detail'));
}
