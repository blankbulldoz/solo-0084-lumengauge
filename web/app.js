import {request, readFile} from './api.js';
import {$, parameters, selectOptions, announce} from './controls.js';
import {showList,showInspection} from './views.js';
import {setSegments,showTrial} from './trial.js';
import {saveReceipt,showReceipt} from './receipt.js';
import {buildTemplate,showPlan,showDemo} from './field.js';
let identity=null, portfolio=null, channel=null, serial=0;
function run(operation){return async()=>{try{await operation();}catch(error){announce(error.message,true);}};}
async function load(id,data){identity=id;portfolio=data;channel=data.channels[0].id;setSegments(data);
  const list=await request('portfolios');selectOptions($('portfolio'),list,p=>p.id,p=>`${p.name} · ${p.revision}`,id);await refresh();}
async function refresh(){const sequence=++serial;const params=parameters(identity);const selected=channel;const summary=await request('summary',params);if(sequence!==serial)return;
  const detail=summary.results.find(r=>r.channel===selected);showList(portfolio,summary,selected,id=>{channel=id;run(refresh)();});showInspection(detail,portfolio.channels.find(c=>c.id===selected));announce('已复核 '+portfolio.name+' · '+portfolio.revision);}
$('example').onclick=run(async()=>{const result=await request('example',{});await load(result.id,result.portfolio);});
$('import').onchange=run(async()=>{const data=await readFile($('import'));if(data){const result=await request('import',data);await load(result.id,result.portfolio);}});
$('portfolio').onchange=run(async()=>{const id=$('portfolio').value;await load(id,await request('open',{id}));});
$('refresh').onclick=run(refresh);
$('trial').onclick=run(async()=>{const result=await request('trial',{...parameters(identity),target:$('target').value,candidate:JSON.parse($('candidate').value)});showTrial(result);announce('已完成器件替换演练');});
$('receipt').onclick=run(async()=>{saveReceipt(await request('receipt',parameters(identity)));announce('已封存验收交接件');});
$('verify').onchange=run(async()=>{const data=await readFile($('verify'));if(data){showReceipt(await request('verify',data));announce('交接件独立复算一致');}});
function switchTab(name){
  const field=name==='field';
  $('view-review').classList.toggle('hidden',field);
  $('view-field').classList.toggle('hidden',!field);
  $('tab-review').classList.toggle('active',!field);
  $('tab-field').classList.toggle('active',field);
}
$('tab-review').onclick=()=>switchTab('review');
$('tab-field').onclick=()=>switchTab('field');
$('field-template').onclick=run(async()=>{if(!identity)throw new Error('请先载入清单');$('field-input').value=JSON.stringify(buildTemplate(portfolio),null,2);$('field-message').textContent='已按当前清单生成方案模板，请补充优先级、位置与工窗。';});
$('field-run').onclick=run(async()=>{if(!identity)throw new Error('请先载入清单');const plan=JSON.parse($('field-input').value);showPlan(await request('field-plan',{id:identity,plan}));});
$('field-demo').onclick=run(async()=>{if(!identity)throw new Error('请先载入演示清单');showDemo(await request('field-demo',{id:identity}));switchTab('field');announce('已生成争用窗口对照案例');});
run(async()=>{const list=await request('portfolios');selectOptions($('portfolio'),list,p=>p.id,p=>p.name);if(list.length)await load(list[0].id,await request('open',{id:list[0].id}));else {const result=await request('example',{});await load(result.id,result.portfolio);}})();
