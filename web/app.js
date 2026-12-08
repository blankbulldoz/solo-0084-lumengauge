import {request, readFile} from './api.js';
import {$, parameters, selectOptions, announce} from './controls.js';
import {showList,showInspection} from './views.js';
import {setSegments,showTrial} from './trial.js';
import {setSelection,fillSelectionTemplate,showSelection} from './selection.js';
import {saveReceipt,showReceipt} from './receipt.js';
let identity=null, portfolio=null, channel=null, serial=0;
function run(operation){return async()=>{try{await operation();}catch(error){announce(error.message,true);}};}
async function load(id,data){identity=id;portfolio=data;channel=data.channels[0].id;setSegments(data);setSelection(data);
  const list=await request('portfolios');selectOptions($('portfolio'),list,p=>p.id,p=>`${p.name} · ${p.revision}`,id);await refresh();}
async function refresh(){const sequence=++serial;const params=parameters(identity);const selected=channel;const summary=await request('summary',params);if(sequence!==serial)return;
  const detail=summary.results.find(r=>r.channel===selected);showList(portfolio,summary,selected,id=>{channel=id;run(refresh)();});showInspection(detail,portfolio.channels.find(c=>c.id===selected));announce('已复核 '+portfolio.name+' · '+portfolio.revision);}
$('example').onclick=run(async()=>{const result=await request('example',{});await load(result.id,result.portfolio);});
$('import').onchange=run(async()=>{const data=await readFile($('import'));if(data){const result=await request('import',data);await load(result.id,result.portfolio);}});
$('portfolio').onchange=run(async()=>{const id=$('portfolio').value;await load(id,await request('open',{id}));});
$('refresh').onclick=run(refresh);
$('trial').onclick=run(async()=>{const result=await request('trial',{...parameters(identity),target:$('target').value,candidate:JSON.parse($('candidate').value)});showTrial(result);announce('已完成器件替换演练');});
$('select-template').onclick=run(async()=>{fillSelectionTemplate();announce('已按当前清单生成选型模板');});
$('select-run').onclick=run(async()=>{const body=JSON.parse($('select-request').value);const result=await request('select',{...body,id:identity});showSelection(result);announce(result.status==='feasible'?'已找到最低费用可行组合':'无可行组合，已列出最接近候选',result.status!=='feasible');});
$('receipt').onclick=run(async()=>{saveReceipt(await request('receipt',parameters(identity)));announce('已封存验收交接件');});
$('verify').onchange=run(async()=>{const data=await readFile($('verify'));if(data){showReceipt(await request('verify',data));announce('交接件独立复算一致');}});
run(async()=>{const list=await request('portfolios');selectOptions($('portfolio'),list,p=>p.id,p=>p.name);if(list.length)await load(list[0].id,await request('open',{id:list[0].id}));else {const result=await request('example',{});await load(result.id,result.portfolio);}})();
