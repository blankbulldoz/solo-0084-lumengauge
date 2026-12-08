const labels = {ready:'储备充足', thin:'储备不足', unknown:'缺损耗谱', wavelength:'波长不匹配', outside:'超出接收窗口', partial:'部分超界', paired:'双端配对', unpaired:'缺有效配对', consistent:'一致', deviation:'偏离预测', uncertain:'读数跨界', wrong_wave:'读数波长不符', unresolved:'预算未定', missing:'缺观测', conflict:'观测冲突', incomplete:'证据不完整', accept:'通过', review:'待复核', reject:'不通过',
  inherited:'证明继承', changed:'参数变化·须补测', unprovable:'证明不足·须补测', no_reading:'无旧读数可继承',
  endpoint_changed:'端点光模块变化', path_changed:'器件路径变化', wavelength_changed:'适用波长变化', wavelength_mismatch:'发送/接收波长不配', loss_profile_changed:'方向损耗谱变化', original_spectrum_missing:'原配置缺该方向谱', candidate_spectrum_missing:'候选缺该方向谱', no_old_pair:'原组无该方向读数',
  candidate_budget_wavelength:'候选波长不配', candidate_budget_outside:'候选预算超窗', candidate_budget_partial:'候选预算部分超界', remeasure_required:'要求补测'};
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
