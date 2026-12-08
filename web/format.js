const labels = {ready:'储备充足', thin:'储备不足', unknown:'缺损耗谱', wavelength:'波长不匹配', outside:'超出接收窗口', partial:'部分超界', paired:'双端配对', unpaired:'缺有效配对', consistent:'一致', deviation:'偏离预测', uncertain:'读数跨界', wrong_wave:'读数波长不符', unresolved:'预算未定', missing:'缺观测', conflict:'观测冲突', incomplete:'证据不完整', accept:'通过', review:'待复核', reject:'不通过',
  feasible:'共同可行 · 约束重叠', single:'仅一条证据', no_evidence:'无可用证据', no_reference:'器件未被引用', usable:'证据可用', excluded:'无法参与', self_conflict:'自身约束矛盾',
  missing_profile:'其余段缺谱', reading_wave:'读数波长不符', tx_wavelength:'方向波长不符', no_pair:'缺配对', empty_constraint:'无非负可行值',
  declared_inside_inferred:'声明范围落在反推区间内', inferred_inside_declared:'反推区间在声明范围内', overlap:'与声明范围部分重叠', disjoint:'与声明范围互斥', aggregate_conflict:'光路间约束冲突', declared_only:'仅有清单声明', not_applicable:'—'};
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
