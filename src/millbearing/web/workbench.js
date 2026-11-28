import {draw} from './plot.js';

const $ = id => document.getElementById(id);
const statusLabels = {scheduled:'已排入',manual:'人工复核',waiting:'等待容量',monitor:'持续观测',held:'分区暂停'};
const reasonLabels = {AREA_UNAVAILABLE:'分区暂停',CAPACITY_SHORTFALL:'容量不足',BELOW_ACTION_THRESHOLD:'低于处置阈值',
  CAPACITY_RESERVED:'已预留容量',OUTSIDE_READING_ENVELOPE:'读数超出适用范围',AREA_WITHOUT_HISTORY:'分区缺少历史',
  OUTSIDE_TRAINING_SUPPORT:'超出训练支持',CALIBRATION_REVIEW:'校准样本不足',
  DEADLINE_INFEASIBLE:'处置窗口内无法完工',UNCERTAINTY_OUT_OF_SCOPE:'误差角点全部超出模型适用范围'};
const marginFields = ['rms_band','oil_heat','strip_speed','run_hours'];
const numbers = new Intl.NumberFormat('zh-CN',{maximumFractionDigits:2});
let catalog, active, selected = '', revision = 0, serial = 0, operatorKey = '', ready = false;

function node(tag, content, type) {
  const out = document.createElement(tag);
  if (content !== undefined) out.textContent = content;
  if (type) out.className = type;
  return out;
}
function say(message, error = false) {
  $('feedback').textContent = message;
  $('feedback').toggleAttribute('data-error', error);
}
async function request(path, options) {
  const response = await fetch(path, options);
  let value;
  try { value = await response.json(); } catch { throw new Error(`服务响应异常（${response.status}）`); }
  if (!response.ok) throw new Error(typeof value.detail === 'string' ? value.detail : `服务拒绝请求（${response.status}）`);
  return value;
}
const post = (path, value) => request(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
const formatted = value => value == null ? '—' : numbers.format(value);
const forecast = value => catalog.unit === '概率' ? `${formatted(value*100)}%` : formatted(value);
const margins = () => Object.fromEntries(marginFields.map(field => [field, Number($('margin-'+field).value) || 0]));
const inputs = () => ({capacity:Number($('capacity').value),unavailable:$('unavailable').value ? [$('unavailable').value] : [],
  uncertainty:margins()});

function metrics() {
  const {summary,evidence} = active;
  const markers = [[catalog.capacity_label,summary.used + ' / ' + summary.capacity],
    ['排入 / 待复核',(summary.states.scheduled||0)+' / '+(summary.states.manual||0)],
    ['入选稳健风险和',forecast(summary.objective)],
    ['留出 '+evidence.validation.metric,formatted(evidence.validation.model)],
    ['交付隔离',evidence.source.rejected+' 筆']];
  $('metrics').replaceChildren(...markers.map(([label,value])=>{
    const item=node('article',undefined,'metric');
    item.append(node('small',label),node('strong',String(value))); return item;
  }));
  $('data-stamp').textContent=`数据截至 ${new Date(evidence.as_of).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})} · 单据 ${summary.total} · 签发 v${revision}`;
}
function table(headers, values) {
  const result=node('table',undefined,'details-table');
  const heading=node('tr');
  headers.forEach(label=>{const h=node('th',label);h.scope='col';heading.append(h);});
  const thead=node('thead');thead.append(heading);result.append(thead);
  const body=node('tbody');
  for(const row of values){ const line=node('tr');row.forEach(value=>line.append(node('td',String(value))));body.append(line); }
  result.append(body);return result;
}
function renderModel() {
  const {evidence}=active;
  const {validation,calibration,shift}=evidence;
  $('model-contents').replaceChildren(
    node('p',`${evidence.model.estimator} · 训练 ${evidence.model.training_count} 笔 · 校准 ${calibration.samples} 笔 · 留出 ${validation.count} 笔`),
    node('p',`历史基线 ${formatted(validation.baseline)} · 区间覆盖 ${validation.covered} / ${validation.count} · 分布外 ${shift.outside}`),
    table(['分区','留出','误差'],validation.strata.map(item=>[item.area,item.n,formatted(item.loss)])),
    table(['漂移特征','PSI','待办'],shift.features.slice(0,4).map(item=>[item.feature,formatted(item.psi),item.live_count])));
}
function renderRows() {
  if(!active)return;
  const subset=active.queue.filter(item=>(!$('area').value||item.area===$('area').value)&&(!$('state').value||item.state===$('state').value));
  $('row-count').textContent=`${subset.length} / ${active.queue.length}`;
  $('rows').replaceChildren(...subset.map(item=>{
    const button=node('button',undefined,'row');
    button.type='button';button.dataset.reference=item.reference;button.setAttribute('aria-pressed',String(item.reference===selected));
    const key=node('span',item.reference);key.append(node('small',item.area));
    button.append(key,node('span',forecast(item.prediction),'number'),node('span',String(item.units),'number'),
      node('span',statusLabels[item.state],'state '+item.state));
    return button;
  }));
  if(!subset.length){$('rows').append(node('p','当前筛选下没有单据。'));}
}
async function inspect(reference){
  if(!reference)return;
  selected=reference;
  for(const button of $('rows').querySelectorAll('button'))button.setAttribute('aria-pressed',String(button.dataset.reference===selected));
  const entry=active.queue.find(item=>item.reference===reference);
  $('detail-area').textContent=entry.area;
  const record=$('record');
  const title=node('h3',reference);
  const reasons=entry.resolution.map(code=>reasonLabels[code]||code).join(' · ');
  record.replaceChildren(title,node('p',`${statusLabels[entry.state]} · ${reasons}`));
  const evidence=node('dl',undefined,'evidence-grid');
  for(const [term,measure] of [[catalog.outcome,forecast(entry.prediction)],['最低超限概率（稳健风险）',forecast(entry.robust_risk)],
    ['适用区间',entry.band.map(forecast).join('–')],
    ['请求 / 预留',`${entry.request} / ${entry.units}`],['处置窗口',`${entry.deadline} 分钟`]]){
    const group=node('div');group.append(node('dt',term),node('dd',measure));evidence.append(group);
  }
  record.append(evidence);
  const requestNumber=++serial;
  try {
    const params=new URLSearchParams(margins());
    const item=await request('/api/records/'+encodeURIComponent(reference)+'?'+params);
    if(requestNumber!==serial)return;
    const fields=node('details');fields.append(node('summary','实测与本单模型响应'));
    fields.append(table(['读数','原始值','局部响应'],item.signals.map((field,pos)=>[
      field.field,formatted(field.raw),formatted(item.sensitivity[pos].difference)])));
    if(item.uncertainty_audit){
      const audit=node('details');
      audit.append(node('summary',`误差角点试算（${item.uncertainty_audit.supported_count}/${item.uncertainty_audit.corner_count} 个角点在适用范围内）`));
      audit.append(table(['角点方向','偏移后读数','超限概率','适用范围'],item.uncertainty_audit.corners.map(corner=>[
        corner.directions.map(step=>step>0?'+':'−').join(''),
        corner.readings.join(' / '),
        forecast(corner.probability),
        corner.in_support?'在内':(corner.support_reasons.join(' · ')||'零界截断')])));
      record.append(audit);
    }
    const revisions=node('details');revisions.append(node('summary',`单据修订链（${item.revisions.length}）`));
    revisions.append(table(['版本','状态','到达'],item.revisions.map(rev=>[rev.revision,rev.state,rev.received])));
    record.append(fields,revisions);
  }catch(error){if(requestNumber===serial)record.append(node('p',error.message));}
}
function charts(){
  if(!active)return;
  draw($('chart'),active,catalog);
  $('chart-text').textContent=catalog.areas.map(name=>`${name} ${active.summary.by_area[name]} 已预留`).join(' · ');
  $('chart-legend').textContent=catalog.unit==='概率'?'风险概率与分区':'预测区间与分区';
}
function render(report){
  active=report;ready=true;operatorKey='';
  $('issue').disabled=false;$('export').disabled=false;
  $('capacity').value=report.scenario.capacity;$('unavailable').value=report.scenario.unavailable[0]||'';
  for(const field of marginFields)$('margin-'+field).value=report.scenario.uncertainty[field] ?? 0;
  metrics();renderRows();renderModel();charts();
  inspect(report.queue.some(row=>row.reference===selected)?selected:report.queue[0]?.reference);
}
function dirty(){ ready=false;$('issue').disabled=true;$('export').disabled=true;say('容量、分区或误差范围已变更，请重算方案。'); }
$('capacity').addEventListener('input',dirty);
$('unavailable').addEventListener('change',dirty);
for(const field of marginFields)$('margin-'+field).addEventListener('input',dirty);
for(const id of ['area','state'])$(id).addEventListener('change',renderRows);
$('rows').addEventListener('click',event=>inspect(event.target.closest('button')?.dataset.reference));
$('controls').addEventListener('submit',async event=>{
  event.preventDefault();const button=$('preview');button.disabled=true;
  $('capacity').disabled=true;$('unavailable').disabled=true;
  try{const {report,comparison}=await post('/api/preview',inputs());render(report);say(`已重算 · ${comparison.changed.length} 笔变更`);}
  catch(error){say(error.message,true);}finally{button.disabled=false;$('capacity').disabled=false;$('unavailable').disabled=false;}
});
$('export').addEventListener('click',()=>{
  if(!ready)return;
  const query=new URLSearchParams({capacity:active.scenario.capacity});
  active.scenario.unavailable.forEach(area=>query.append('unavailable',area));
  for(const [field,value] of Object.entries(active.scenario.uncertainty))query.set(field,value);
  const link=node('a');link.href='/api/export?'+query;link.download='';document.body.append(link);link.click();link.remove();
});
$('issue').addEventListener('click',()=>{
  if(!ready)return;
  $('sign-summary').textContent=`共 ${active.summary.total} 笔，预留 ${active.summary.used}，预计下一版 v${revision+1}。`;
  $('sign-error').textContent='';$('sign-dialog').showModal();
});
$('cancel').addEventListener('click',()=>$('sign-dialog').close());
$('sign-form').addEventListener('submit',async event=>{
  event.preventDefault();const operator=$('operator').value.trim();
  if(!operator){$('sign-error').textContent='请输入签发人。';return;}
  if(!operatorKey)operatorKey=crypto.randomUUID?crypto.randomUUID():`${Date.now()}-${crypto.getRandomValues(new Uint32Array(2)).join('-')}`;
  $('confirm').disabled=true;
  try{const receipt=await post('/api/issue',{...active.scenario,fingerprint:active.fingerprint,operator,key:operatorKey,expected_revision:revision});
    revision=receipt.revision;metrics();$('sign-dialog').close();say(`已签发 v${revision} · ${receipt.fingerprint.slice(0,10)}`);$('issue').disabled=true;
  }catch(error){$('sign-error').textContent=error.message;try{revision=(await request('/api/plan')).revision;metrics();}catch{}}
  finally{$('confirm').disabled=false;}
});
new ResizeObserver(charts).observe($('chart'));
try{
  const result=await Promise.all([request('/api/catalog'),request('/api/plan')]);
  catalog=result[0];revision=result[1].revision;
  for(const area of catalog.areas){for(const id of ['area','unavailable']){const option=node('option',area);option.value=area;$(id).append(option);}}
  render(result[1].report);say(`已载入 ${active.summary.total} 笔待办`);
}catch(error){say(error.message,true);$('preview').disabled=true;$('export').disabled=true;}
