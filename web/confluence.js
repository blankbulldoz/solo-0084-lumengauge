import {request} from './api.js';
import {$} from './controls.js';
import {element, badge, table, status} from './format.js';

const states = {merged:'合流完成', unverified:'交接件复算失败', incompatible:'内容不相容', conflict:'读数冲突'};
const shifts = {completed:'缺观测补全 → 完整验收', kept:'保持通过', pending:'仍不能确认'};
let receipts = [];

export function keepConfluenceFiles(files) {
  receipts = files || [];
  $('confluence-chosen').textContent = receipts.length ? `已选择 ${receipts.length} 份交接件` : '';
  $('confluence-result').replaceChildren();
}

export async function confluence() {
  if (receipts.length < 2) throw new Error('请选择至少两份独立交接件');
  const as_of = $('asof').valueAsNumber, max_skew = $('skew').valueAsNumber;
  if (!Number.isInteger(as_of) || !Number.isInteger(max_skew)) throw new Error('请输入整数刻度和允许时间差');
  const result = await request('confluence', {receipts, as_of, max_skew});
  showConfluence(result);
  if (result.state !== 'merged') throw new Error(`合流未通过：${states[result.state]}，详见合流复核结果`);
  return result;
}

function short(digest) { return digest.slice(0, 12); }

function sourceTable(sources) {
  return table(['来源', '清单', '配置标识', '光路', '读数', '复算'],
    sources.map(row => [short(row.digest), row.name, row.revision, row.channels, row.readings, '一致']));
}

function valueLines(values) {
  const box = element('div');
  values.forEach(row => box.append(element('p', `${short(row.source)} · ${JSON.stringify(row.value)}`, 'detail')));
  return box;
}

function readingLine(occurrence) {
  const row = occurrence.reading;
  return `${short(occurrence.source)} · ${row.id} · ${row.nm} nm · 刻度 ${row.tick} · 功率 ${row.power / 10} ± ${row.error / 10} dBm`;
}

function showConfluence(result) {
  const panel = $('confluence-result');
  panel.replaceChildren(element('p', states[result.state], 'mini'));
  if (result.state === 'unverified') {
    panel.append(table(['交接件', '复算失败原因'], result.failures.map(row => [`第 ${row.index} 份`, row.error])));
    return;
  }
  panel.append(element('h3', '来源交接件（均已独立复算）'), sourceTable(result.sources));
  if (result.state === 'incompatible') {
    panel.append(element('h3', '定义差异（按实际内容逐项核对）'),
      table(['类别', '对象', '字段', '各来源内容'],
        result.differences.map(row => [row.kind, row.id, row.field, valueLines(row.values)])));
    return;
  }
  if (result.duplicates.length)
    panel.append(element('p', `重复一致读数 ${result.duplicates.length} 条（${result.duplicates.map(row => row.id).join('、')}）：各来源内容相同，合并为一条。`, 'detail'));
  if (result.state === 'conflict') {
    panel.append(element('h3', '读数冲突（列出来源，不按导入顺序覆盖）'),
      table(['类型', '位置', '来源与观测内容'], result.conflicts.map(row => [
        row.kind,
        row.kind === '重复读数编号' ? `读数编号 ${row.id}`
          : `光路 ${row.position.channel} · 组 ${row.position.session} · ${row.position.endpoint} 端 · 刻度 ${row.position.tick}`,
        (() => { const box = element('div'); row.occurrences.forEach(item => box.append(element('p', readingLine(item), 'detail'))); return box; })()
      ])));
    return;
  }
  const headings = ['光路', ...result.sources.map((row, index) => `来源${index + 1} ${short(row.digest)}`), '合流后', '判定'];
  panel.append(element('h3', '同组双端判定对照'),
    table(headings, result.transitions.map(row => [
      row.channel,
      ...row.before.map(item => {
        const cell = element('div');
        cell.append(badge(item.state));
        if (item.evidence) cell.append(element('small', ' ' + status(item.evidence), 'detail'));
        return cell;
      }),
      badge(row.after.state),
      shifts[row.shift]
    ])));
  const download = element('button', '下载合流交接件');
  download.onclick = () => saveMerged(result.receipt);
  panel.append(element('h3', '合流交接件'),
    element('p', `新清单 ${result.portfolio.name} · ${result.portfolio.revision} · 摘要 ${short(result.receipt.digest)}，含 ${result.sources.length} 份来源身份，可在独立实例复算。`, 'detail'),
    download);
}

function saveMerged(receipt) {
  const blob = new Blob([JSON.stringify(receipt, null, 2)], {type: 'application/json'});
  const url = URL.createObjectURL(blob), link = document.createElement('a');
  link.href = url;
  link.download = 'lumengauge-confluence-' + receipt.digest.slice(0, 12) + '.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
