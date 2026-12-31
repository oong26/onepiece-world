// All server-provided data is rendered as text, never HTML.
const $=id=>document.getElementById(id);
const node=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
const unknown=v=>v===null||v===undefined?'Unknown':String(v);
function table(title,headers,rows){
 const card=node('section');card.className='ws-card';card.append(node('h3',title));
 if(!rows.length){card.append(node('p','No records in this scope.'));return card;}
 const wrap=node('div');wrap.className='monitor-table';const t=node('table'), head=node('thead'),tr=node('tr');
 for(const h of headers){const cell=node('th',h);cell.scope='col';tr.append(cell);}head.append(tr);t.append(head);
 const body=node('tbody');for(const row of rows){const r=node('tr');for(const v of row)r.append(node('td',unknown(v)));body.append(r);}t.append(body);wrap.append(t);card.append(wrap);return card;
}
function download(value,name,type){
 const url=URL.createObjectURL(new Blob([value],{type}));const anchor=node('a');anchor.href=url;anchor.download=name;anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
// Resolve local wall-clock midnight in the selected timezone without treating browser zone as report zone.
export function reportMidnight(date,zone){
 if(!date)return undefined;
 const target=Date.parse(date+'T00:00:00Z');if(!Number.isFinite(target))throw Error('Invalid date');
 const fmt=new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
 let candidate=target;
 for(let i=0;i<4;i++){const p=Object.fromEntries(fmt.formatToParts(new Date(candidate)).map(x=>[x.type,x.value]));const actual=Date.UTC(+p.year,+p.month-1,+p.day,+p.hour,+p.minute,+p.second);if(actual===target)return candidate/1000;candidate+=target-actual;}
 throw Error('Midnight is unavailable in this timezone; use UTC.');
}
export function setupMonitoring({api,ws,ready,notice}){
 let generation=0,offset=0;
 const status=$('monitorStatus');
 const filters=(format)=>{
  const workspace=ws()?.id;if(!workspace)throw Error('Select a workspace');
  const timezone=$('monitorZone').value.trim()||'UTC';
  const q=new URLSearchParams({workspace,timezone,group:$('monitorGroup').value,offset:String(offset)});
  const from=reportMidnight($('monitorFrom').value,timezone);if(from!==undefined)q.set('start',from);
  const through=$('monitorTo').value;if(through){const next=new Date(Date.parse(through+'T00:00:00Z')+86400000).toISOString().slice(0,10);q.set('end',reportMidnight(next,timezone));}
  if($('monitorMission').value.trim())q.set('mission',$('monitorMission').value.trim());if(format)q.set('format',format);
  return 'monitoring?'+q;
 };
 function draw(d){
  const area=$('monitorContent');area.replaceChildren();
  const date=v=>v==null?'Unknown':new Intl.DateTimeFormat('en-GB',{timeZone:d.timezone,dateStyle:'short',timeStyle:'medium'}).format(v*1000);
  const overview=node('section');overview.className='ws-card';overview.append(node('h3','Coverage and estimated cost'),node('p',d.coverage.records+' reported records · '+d.coverage.observedRuns+' observed runs · '+d.coverage.recentRunsWithoutUsage+' recent runs without matched usage. Coverage is partial; actual billed cost is unknown.'),node('p',Object.entries(d.costs).map(([k,v])=>k+': '+v+' (known subtotal)').join(' · ')||'Estimated cost: unknown'),node('p',d.statuses.map(s=>s.status+': '+s.count).join(' · ')||'No missions'),node('p','Projection: '+d.projection+(d.coverage.truncated?' · report truncated':'')));
  area.append(overview,table('Runtime readiness',['Runtime','Version','Readiness','Reason'],(d.health||[]).map(r=>[r.id,r.version,!r.installed?'Unavailable':r.auth==='required'?'Auth required':r.worker||r.captain?'Local checks passed; provider unverified':'Not ready',r.reason])),
  table('Current sessions',['Session','Member','Runtime','Configured model','Observed state'],(d.sessions||[]).map(r=>[r.address,r.worker,r.runtime,r.model,r.status])),
  table('Recent runtime observations',['Runtime','Member','Run','Last event ('+d.timezone+')','Observed status','Duration (s)'],d.runs.map(r=>[r.runtime,r.member,r.run,date(r.lastEvent),r.failed?'Failed':r.ended!=null?'Terminal event':'No terminal event (possibly stale)',r.duration])),
  table('Reported token subtotals',['Group','Records','Input','Output','Cached input','Cache write','Reasoning','Total'],d.groups.map(r=>[r.key,r.records,...['input','output','cachedInput','cacheWrite','reasoning','total'].map(k=>unknown(r.tokens[k])+(r.missing[k]?' · '+r.missing[k]+' missing':''))])),
  table('Usage records',['Time ('+d.timezone+')','Mission','Task','Member','Runtime','Reported model','Source / event','Input','Output','Total','Cost estimate','Rate revision'],d.usage.map(r=>[date(r.observed),r.mission,r.task,r.member,r.runtime,r.sample.model,r.sample.source+' / '+r.event,r.sample.tokens.input,r.sample.tokens.output,r.sample.tokens.total,r.estimate.amount==null?'Unknown':r.estimate.amount+' '+r.estimate.currency+' · '+r.estimate.status,r.estimate.rateCardId])),
  table('Task / mission timing (seconds)',['Task / mission','Status','Attempts','Queue','Run','Review','Approval','Mission elapsed'],d.timings.map(r=>[r.id,r.status,r.attempt,r.queueSeconds,r.runSeconds,r.reviewSeconds,r.approvalWait,r.missionElapsed])),
  table('Mission timeline',['Time ('+d.timezone+')','Kind','Status','Mission','Task','Member','Runtime','Run'],d.timeline.map(r=>[date(r.at),r.kind,r.status,r.mission,r.task,r.member,r.runtime,r.run])),
  table('Local rate revisions',['ID','Provider','Model','Currency','Mode','Effective from','Prices per million'],d.rates.map(r=>[r.id,r.provider,r.model,r.currency,r.mode,date(r.effectiveFrom),JSON.stringify(r.prices)])));
  const pages=node('div');pages.className='toolbar';for(const [label,delta,disabled] of [['Previous page',-100,offset===0],['Next page',100,!d.moreUsage&&!d.moreTimeline]]){const b=node('button',label);b.disabled=disabled;b.onclick=()=>{offset+=delta;refresh(false);};pages.append(b);}area.append(pages);
 }
 async function refresh(reset=true){
  if(reset)offset=0;const current=++generation,wid=ws()?.id;
  status.textContent='Loading local monitoring…';
  try{await ready();const d=await api(filters());if(current!==generation||wid!==ws()?.id)return;
   $('analyticsEnabled').checked=d.settings.enabled;$('analyticsDays').value=d.settings.days;draw(d);status.textContent='Page '+(offset/100+1)+' · '+d.timezone;
  }catch(e){if(current===generation){$('monitorContent').replaceChildren();status.textContent=e.message;}}
 }
 $('monitorApply').onclick=()=>refresh();
 $('saveAnalytics').onclick=async()=>{try{const enabled=$('analyticsEnabled').checked;let existing='keep';if(!enabled){if(!confirm('Disable optional usage capture?'))return;existing=confirm('Delete previously collected usage records? Cancel retains existing records.')?'delete':'keep';}
  await api('monitoring',{action:'settings',workspace:ws()?.id,enabled,days:Number($('analyticsDays').value),existing});await refresh();
 }catch(e){notice(e.message);}};
 $('saveRate').onclick=async()=>{try{
  const prices={};for(const [k,id] of Object.entries({uncachedInput:'rateUncached',cachedInput:'rateCached',cacheWrite:'rateWrite',output:'rateOutput'})){if($(id).value!=='')prices[k]=$(id).value;}
  const rate={id:$('rateId').value,provider:$('rateProvider').value,model:$('rateModel').value,currency:$('rateCurrency').value.toUpperCase(),effectiveFrom:reportMidnight($('rateFrom').value,'UTC'),effectiveTo:reportMidnight($('rateTo').value,'UTC')??null,mode:$('rateMode').value,prices};
  await api('monitoring',{action:'rate',workspace:ws()?.id,rate});await refresh();
 }catch(e){notice(e.message);}};
 for(const format of ['JSON','CSV'])$('monitor'+format).onclick=async()=>{try{const data=await api(filters(format.toLowerCase()));download(format==='JSON'?JSON.stringify(data,null,2):data.csv,'opw-monitoring-page-'+(offset/100+1)+'.'+format.toLowerCase(),format==='JSON'?'application/json':'text/csv');}catch(e){notice(e.message);}};
 return {refresh};
}
