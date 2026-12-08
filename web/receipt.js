import {$} from './controls.js';
export function saveReceipt(result) {
  const blob=new Blob([JSON.stringify(result,null,2)],{type:'application/json'});
  const url=URL.createObjectURL(blob), link=document.createElement('a');link.href=url;link.download='lumengauge-'+result.digest.slice(0,12)+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  showReceipt(result,'已封存');
}
export function showReceipt(result, label='复算一致') {
  const body = result.body;
  const mode = body.mode === 'evidence' ? '证据优先' : '时间优先';
  $('receipt-result').textContent=label+' · '+result.digest.slice(0,12)+' · 光路 '+body.report.results.length+' 条 · '+mode;
}
