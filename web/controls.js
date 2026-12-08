export const $ = id => document.getElementById(id);
export function parameters(id) {
  if (!id) throw new Error('请先载入清单');
  const as_of = $('asof').valueAsNumber, max_skew = $('skew').valueAsNumber;
  const freshness = $('freshness').valueAsNumber, max_error = $('maxerror').valueAsNumber;
  const mode = $('mode').value;
  if (!Number.isInteger(as_of) || !Number.isInteger(max_skew)) throw new Error('请输入整数刻度和允许时间差');
  if (mode === 'evidence' && (!Number.isInteger(freshness) || !Number.isInteger(max_error))) {
    throw new Error('请输入整数新鲜期和仪表误差界');
  }
  const params = {id, as_of, max_skew, mode};
  if (mode === 'evidence') Object.assign(params, {freshness, max_error});
  return params;
}
export function selectOptions(node, rows, getKey, getLabel, selected) {
  node.replaceChildren();
  rows.forEach(row => {const option = document.createElement('option'); option.value=getKey(row);option.textContent=getLabel(row);node.append(option);});
  if (selected && [...node.options].some(x => x.value === selected)) node.value = selected;
}
export function announce(text, error = false) {
  $('message').textContent=text; $('message').classList.toggle('error',error);
}
