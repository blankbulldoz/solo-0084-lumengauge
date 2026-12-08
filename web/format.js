const labels = {ready:'储备充足', thin:'储备不足', unknown:'缺损耗谱', wavelength:'波长不匹配', outside:'超出接收窗口', partial:'部分超界', paired:'双端配对', unpaired:'缺有效配对', consistent:'一致', deviation:'偏离预测', uncertain:'读数跨界', wrong_wave:'读数波长不符', unresolved:'预算未定', missing:'缺观测', conflict:'观测冲突', incomplete:'证据不完整', accept:'通过', review:'待复核', reject:'不通过', feasible:'可行', infeasible:'无可行方案', degraded:'风险升高', changed:'状态变化', steady:'状态不变', low_window:'低于接收下窗', high_window:'高于接收上窗', low_margin:'低侧储备不足', high_margin:'高侧储备不足', cost:'费用超限'};
export const status = key => labels[key] || key;
export const scalar = x => Number.isFinite(x) ? (x / 10).toFixed(1) : '—';
export const interval = x => x ? scalar(x[0]) + ' ~ ' + scalar(x[1]) : '—';
export function element(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
export function badge(key) { return element('span',status(key), 'status ' + key); }
export function table(headings, rows) {
  const result = element('table'); const head = element('thead'); const tr = element('tr');
  headings.forEach(h => tr.append(element('th',h))); head.append(tr); result.append(head);
  const body = element('tbody');
  rows.forEach(row => {const line = element('tr'); row.forEach(value => {
    const cell = element('td'); if(value instanceof Node) cell.append(value); else cell.textContent = value; line.append(cell);
  }); body.append(line);});
  result.append(body); return result;
}
