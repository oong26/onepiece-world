import {renderRich} from './rich-chat.js';
import {claudeTurns} from './dialogue.js';
import {signatures} from './signatures.js';
import {crewActivity,needsAttention,activityLabels} from './activity.js';
import {TerminalView} from './terminal-view.js';
import {latestExcerpt,turnDelta,errorMessage,legacyMessages} from './dialogue.js';
import {createWorld,sprite,spritesReady} from './world.js';
import {setupChatScroll} from './chat-scroll.js';
import {setupMonitoring} from './monitoring.js';
import {handoverEligible, handoverPayload} from './runtime-settings.js';
import {runtimes,uid,fresh,normalize,load,save,duplicate,selectActive,resolveRepository,historyKey,exportConfig,importConfig,updateRuntimeCatalog,rememberRuntimeIds} from './workspaces.js';
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
const button=(text,action,cls)=>{const b=el('button',text,cls);b.type='button';b.onclick=action;return b;};
const field=(label,input)=>{const l=el('label',label);l.append(input);return l;};
const input=(value,placeholder='')=>{const i=el('input');i.value=value;i.placeholder=placeholder;return i;};
const select=(values,value)=>{const s=el('select');values.forEach(v=>s.add(new Option(runtimes[v]||v,v)));s.value=value;return s;};
let state;
let firstLaunch=false;
let storageFailed=false;
try{firstLaunch=localStorage.getItem('opw-config-v2')===null&&localStorage.getItem('opw-config')===null;state=load(localStorage);}catch(e){state={spaces:[],defaultId:null,currentId:null};storageFailed=true;notice(e.message);}
let ownerToken;
const api=async(path,data)=>{
 const headers={'X-OPW-Client':'1'};
 const options={headers};
 if(data!==undefined){
   ownerToken ||= window.prompt('Paste the Owner token from the credential file shown at server startup.')?.trim();
   if(!ownerToken)throw Error('Owner authentication required');
   headers.Authorization='Bearer '+ownerToken;
   headers['Content-Type']='application/json';options.method='POST';options.body=JSON.stringify(data);}
 const res=await fetch('/api/'+path,options);
 const body=await res.json().catch(()=>({error:'Invalid backend response'}));
 if(res.status===403)ownerToken=undefined;
 if(!res.ok)throw Error(errorMessage(body,res.status));
 return body;
};
let revision=0, configTail=Promise.resolve(), backendReady=false;
let runtimeInfo=[];
async function refreshRuntimeCatalog(){
 const rows=await api('runtimes?catalog=1');
 runtimeInfo=rows;updateRuntimeCatalog(rows);rememberRuntimeIds(state);
 $('status').textContent=rows.filter(x=>x.enabled!==false).map(x=>x.id+': '+(x.installed?'✓':'—')).join(' · ');
 return rows;
}
try{
 const remote=await api('state');
 revision=remote.revision;
 if(remote.config){
   const memory={getItem:k=>k==='opw-config-v2'?JSON.stringify(remote.config):null};
   state=load(memory); firstLaunch=false; storageFailed=false;
 }
 backendReady=true;
}catch(e){notice('Backend unavailable: '+e.message);}
function syncConfig(next){
 if(!backendReady)return;
 const snapshot=structuredClone(next);
 configTail=configTail.then(async()=>{
   if(!backendReady)throw Error('Backend unavailable; reload before retrying');
   const result=await api('state',{revision,config:snapshot});
   revision=result.revision;
 }).catch(e=>{backendReady=false;notice('Server configuration not saved: '+e.message+' — reload before executing agents. Browser backup retained.');});
}
async function ready(){await configTail;if(!backendReady)throw Error('Backend state is unavailable; reload before executing.');}
let selected=0;
const histories=new Map(),drafts=new Map(),running=new Map(),fileDrafts=new Map();
let editing=null,repoDraft=[],crewId=null;
const HISTORY='opw-dialogues-v2';
const CHAT='opw-chat-v3',messages=new Map();
try{
 for(const [k,v] of Object.entries(JSON.parse(localStorage.getItem(CHAT)||'{}'))){
  if(Array.isArray(v)&&state.spaces.some(w=>w.persistHistory&&w.id===JSON.parse(k)[0]))messages.set(k,v.filter(m=>!m.structured&&['owner','agent'].includes(m.role)&&typeof m.text==='string').slice(-200));
 }
}catch{}
function conversationMessages(k){
 if(!k)return [];if(!messages.has(k)){const prior=legacyMessages(histories.get(k));if(prior.length)messages.set(k,prior);}
 return messages.get(k)||[];
}
function addMessage(k,role,text){
 if(!k||!text?.trim())return;
 const list=messages.get(k)||[];list.push({role,text,at:Date.now()});messages.set(k,list.slice(-200));
}
function saveMessages(){
 try{localStorage.setItem(CHAT,JSON.stringify(Object.fromEntries([...messages].filter(([k])=>{const [wid,rid,i]=JSON.parse(k);return state.spaces.some(w=>w.persistHistory&&w.id===wid&&w.repositories.some(r=>r.id===rid)&&w.workers[i]);}).map(([k,v])=>[k,v.filter(m=>!m.structured).slice(-200)]))));}catch(e){notice('Could not save chat history: '+e.message);}
}
let displayedChat='';
const chatScroll=setupChatScroll($('chatScroll'),$('goLatest'));
function renderChat(k,view,intent){
 const saved=conversationMessages(k), recovered=claudeTurns(screens.get(k)||'');
 const list=recovered.length?[...saved,...recovered.filter(m=>!saved.some(x=>x.role==='agent'&&x.text.startsWith(m.id))).map(m=>({...m,role:'agent',recovered:true}))]:saved,area=$('chatMessages'),name=ws()?.workers[selected]?.name||'Crew';
 const signature=JSON.stringify([k,list,name]);const changed=signature!==displayedChat;const snap=chatScroll.before(k,changed||intent);if(changed){
  displayedChat=signature;area.replaceChildren();
  for(const m of list){
   const bubble=el('article',undefined,'chat-bubble '+m.role);
   const top=el('div',undefined,'bubble-meta');top.append(el('strong',m.role==='owner'?'Owner':name+(m.structured?' · Complete message':m.recovered?' · Recovered excerpt':' · Agent excerpt')),el('time',m.recovered?(m.at||''):m.at?new Date(m.at).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):m.legacy?'Imported':''));
   const body=el('div',undefined,'bubble-body');if(m.role==='agent')renderRich(body,m.text,(n,t)=>renderFileLinks(n,t,{workspace:ws()?.id,repo:repo()?.id}));else renderFileLinks(body,m.text,{workspace:ws()?.id,repo:repo()?.id});
   if(m.tools?.length){const d=el('details',undefined,'chat-tools-summary');d.append(el('summary','Tool activity'),el('div',m.tools.join('\n')));area.append(d);}
   const copy=el('button','Copy','bubble-copy');copy.type='button';copy.setAttribute('aria-label','Copy message');
   copy.onclick=async()=>{try{await navigator.clipboard.writeText(m.text);copy.textContent='Copied';setTimeout(()=>copy.textContent='Copy',1500);}catch{copy.textContent='Unavailable';}};
   top.append(copy);bubble.append(top,body);area.append(bubble);
  }
  area.hidden=!list.length;
 }
 const latest=list.at(-1);
 // Unverified screen output is never silently inserted as an AI response.
 $('liveReply').classList.toggle('agent-preview',!!view?.type.includes('AGENT EXCERPT'));
 $('liveReply').hidden=!!(recovered.length&&/EXCERPT|UNVERIFIED TURN/.test(view?.type||''))||!!(latest?.role==='agent'&&view?.text===latest.text&&/EXCERPT/.test(view.type));
 chatScroll.after(snap);
}
try{for(const [k,v] of Object.entries(JSON.parse(localStorage.getItem(HISTORY)||'{}')))if(typeof v==='string'&&state.spaces.some(w=>w.persistHistory&&w.id===JSON.parse(k)[0]))histories.set(k,v);}catch{notice('Could not load stored dialogue history.');}
function saveHistory(){
 saveMessages();
 try{localStorage.setItem(HISTORY,JSON.stringify(Object.fromEntries([...histories].filter(([k])=>state.spaces.some(w=>w.persistHistory&&w.id===JSON.parse(k)[0])))));}catch(e){notice('Dialogue history could not be saved: '+e.message);}
}
const ws=()=>selectActive(state,state.currentId);
const repo=()=>resolveRepository(ws());
const scope=()=>ws()?historyKey(ws(),repo(),selected):null;
const conversationByScope=new Map(), conversationLists=new Map(), views=new Map(), pending=new Map(), screens=new Map();
const activeAddress=()=>conversationByScope.get(scope())||null;
const key=()=>scope()?JSON.stringify([...JSON.parse(scope()),activeAddress()]):null;
const activeRun=w=>[...running.values()].some(r=>r.workspace===w.id);
const busy=(i)=>ws()&&[...running.values()].some(r=>r.scope===historyKey(ws(),repo(),i));
function notice(message){$('notice').textContent=message;$('notice').hidden=!message;}
function commit(next){
 if(storageFailed){notice('Configuration storage could not be loaded. Back up the original browser data before resetting it.');return false;}
 const active=next.spaces.filter(w=>!w.archived);
 if(!active.some(w=>w.id===next.currentId))next.currentId=active[0]?.id??null;
 if(!active.some(w=>w.id===next.defaultId))next.defaultId=next.currentId;
 try{save(localStorage,next);state=next;saveMessages();syncConfig(next);return true;}catch(e){notice('Could not save configuration: '+e.message);return false;}
}
function update(w){return commit({...state,spaces:state.spaces.map(s=>s.id===w.id?w:s)});}
function restoreDraft(){ $('prompt').value=drafts.get(key())||'';renderAttachments(); }
function choose(i){if(!ws()?.workers[i]?.enabled)return;selected=i;restoreDraft();render();if(route==='world'||route==='deck')showDialogue();else if(route==='conversations')loadConversations();}
function render(){
 const w=ws(),r=repo();
 if(w&&!w.workers[selected]?.enabled)selected=w.workers.findIndex(a=>a.enabled);
 if(terminalKey!==key()){leaveTerminal();terminalKey=key();keyPanelManual=false;$('rawAnswer').value='';$('keyFeedback').textContent='';$('terminalOutput').textContent='';$('terminalOutput').hidden=true;$('sessionChoices').replaceChildren();$('sessionStatus').textContent='Checking selected conversation…';$('advancedDialogue').open=false;}
 $('workspace').replaceChildren();state.spaces.filter(s=>!s.archived).forEach(s=>$('workspace').add(new Option(s.icon+' '+s.name,s.id)));
 if(!w)$('workspace').add(new Option('No active workspace',''));
 $('workspace').value=w?.id??'';$('workspace').disabled=!w;
 $('repository').replaceChildren();(w?.repositories||[]).forEach(p=>$('repository').add(new Option(p.name,p.id)));
 if(!r)$('repository').add(new Option('No repository',''));
 $('repository').value=r?.id??'';$('repository').disabled=!r;
 $('setup').disabled=!w||activeRun(w);
 $('location').textContent=w?w.icon+' '+w.name+' / '+(r?.name||'NO REPOSITORY'):'GRAND LINE / NO ACTIVE WORKSPACE';
 $('roster').replaceChildren();
 if(w&&!w.workers[selected]?.enabled)selected=w.workers.findIndex(a=>a.enabled);
 const a=w?.workers[selected];const isBusy=!!(a&&busy(selected));
 w?.workers.forEach((worker,i)=>{if(!worker.enabled)return;const b=button('',()=>selectWorldCrew(i),i===selected?'active':'');const icon=el('canvas');icon.width=36;icon.height=44;sprite(icon.getContext('2d'),i,2,5,2);b.dataset.worker=String(i);const label=el('span',worker.name),st=el('small','','roster-status');b.append(icon,label,st);$('roster').append(b);});
 $('identity').textContent=a?a.name+' — '+a.role+' / '+runtimes[a.runtime]:'No crew selected';
 const p=$('portrait').getContext('2d');p.clearRect(0,0,128,128);if(a)sprite(p,selected,32,40,4);
 $('activity').textContent=isBusy?'● Submitting':a?'● '+runtimes[a.runtime]+' · '+(a.model||((a.runtime===w.defaultRuntime)?w.defaultModel:'')||'Default model'):'Configure your workspace and crew';
 $('speakerRole').textContent=a?a.role.toUpperCase():'CREW DIALOGUE';
 renderDialogueControls();renderActivity();
 $('history').textContent=histories.get(key())||(!activeAddress()&&histories.get(scope())?'Previous local history:\n'+histories.get(scope()):'No saved prompts in this conversation.');
 $('history').scrollTop=$('history').scrollHeight;
 if(route==='deck')drawDeck();if(route==='crew')renderCrewOverview();if(route==='conversations')renderConversationCrew();if(route==='runtimes')renderRuntimes();if(route==='workspaces')renderManager();if(route==='setup')renderOnboarding();
}
function switchWorkspace(id){if(commit({...state,currentId:id})){selected=0;render();restoreDraft();if(!$('dialoguePanel').hidden)loadConversations();}}
$('workspace').onchange=e=>switchWorkspace(e.target.value);
function chooseProject(id){if(ws()?.repositories.some(r=>r.id===id)&&update({...ws(),activeRepo:id})){render();restoreDraft();if(!$('dialoguePanel').hidden)loadConversations();}}
$('repository').onchange=e=>chooseProject(e.target.value);
$('dialogProject').onchange=e=>chooseProject(e.target.value);
$('prompt').oninput=()=>drafts.set(key(),$('prompt').value);
function renderManager(){
 const list=$('workspaceList');list.replaceChildren();
 if(!state.spaces.length)list.append(el('p','No workspaces yet. Create one to get started.','muted'));
 for(const w of [...state.spaces].sort((a,b)=>Number(a.archived)-Number(b.archived))){
  const card=el('article',undefined,'ws-card');card.style.setProperty('--accent',w.color);
  const head=el('h3',w.icon+' '+w.name);card.append(head);
  if(w.description)card.append(el('p',w.description,'muted'));
  const tags=el('div');if(w.autoDispatch)tags.append(el('span','Automated dispatch','tag'));if(w.archived)tags.append(el('span','Archived','tag'));if(w.id===ws()?.id)tags.append(el('span','Active','tag'));if(w.id===state.defaultId)tags.append(el('span','Default','tag'));if(activeRun(w))tags.append(el('span','Mission running','tag'));card.append(tags);
  card.append(el('p',w.allowed.map(x=>runtimes[x]).join(' · ')+' | '+w.workers.filter(a=>a.enabled).length+' crew | '+w.repositories.length+' repositories','muted'));
  for(const r of w.repositories)card.append(el('p',r.name+' — '+r.path,'muted'));
  const controls=el('div',undefined,'toolbar');const add=(label,fn,disabled=false,cls='')=>{const b=button(label,fn,cls);b.disabled=disabled;controls.append(b);};
  if(!w.archived){add('Switch',()=>{switchWorkspace(w.id);},w.id===ws()?.id);add('Set as default',()=>{if(commit({...state,defaultId:w.id,currentId:w.id,startupDefault:true})){selected=0;render();restoreDraft();renderManager();}},w.id===state.defaultId);}
  add('Edit / Rename',()=>openEditor(w),activeRun(w));
  add('Duplicate',()=>{const copy=duplicate(w);if(commit({...state,spaces:[...state.spaces,copy],currentId:copy.id})){selected=0;render();restoreDraft();renderManager();}});
  add(w.archived?'Restore':'Archive',()=>{if(!w.archived&&!confirm('Archive '+w.name+'? Configuration and stored dialogue history will be retained. Non-persistent dialogue stays in this browser session.'))return;if(update({...w,archived:!w.archived,autoDispatch:false})){selected=0;render();restoreDraft();renderManager();}},activeRun(w));
  add('Delete',()=>{if(!confirm('Delete '+w.name+' configuration and its local dialogue history? Repository files will NOT be deleted.'))return;if(commit({...state,spaces:state.spaces.filter(s=>s.id!==w.id)})){for(const map of [histories,drafts])for(const k of map.keys())if(JSON.parse(k)[0]===w.id)map.delete(k);saveHistory();selected=0;render();restoreDraft();renderManager();}},activeRun(w),'danger');
  card.append(controls);list.append(card);
 }
}
$('manage').onclick=()=>{location.hash='/workspaces';};
$('create').onclick=()=>openEditor(null);
function openEditor(w){
 editing=w?structuredClone(w):fresh();
 $('editorTitle').textContent=w?'Edit workspace':'Create workspace';
 $('editName').value=w?.name||'';$('editDescription').value=editing.description;
 if(![...$('editIcon').options].some(o=>o.value===editing.icon))$('editIcon').add(new Option(editing.icon));
 $('persistHistory').checked=editing.persistHistory;$('autoDispatch').checked=editing.autoDispatch===true;$('autoDispatch').disabled=!editing.persistHistory;$('editIcon').value=editing.icon;$('editColor').value=editing.color;
 $('editError').textContent='';$('allowed').replaceChildren();
 for(const [id,name] of Object.entries(runtimes)){if(runtimeInfo.some(r=>r.id===id&&r.enabled===false)&&!editing.allowed.includes(id))continue;const c=el('input');c.type='checkbox';c.value=id;c.checked=editing.allowed.includes(id);c.onchange=()=>syncRuntime();$('allowed').append(field(name,c));}
 $('defaultModel').value=editing.defaultModel;syncRuntime(editing.defaultRuntime);repoDraft=structuredClone(editing.repositories);renderRepos();$('editor').showModal();
}
function allowedValues(){return [...$('allowed').querySelectorAll('input:checked')].map(c=>c.value);}
function syncRuntime(preferred=$('defaultRuntime').value){
 const s=$('defaultRuntime');s.replaceChildren();allowedValues().forEach(v=>s.add(new Option(runtimes[v],v)));s.value=allowedValues().includes(preferred)?preferred:allowedValues()[0]||'';if(preferred!==s.value)$('defaultModel').value='';
}
$('persistHistory').onchange=()=>{$('autoDispatch').disabled=!$('persistHistory').checked;if(!$('persistHistory').checked)$('autoDispatch').checked=false;};
$('defaultRuntime').onchange=()=>{$('defaultModel').value='';};
function renderRepos(){
 $('repos').replaceChildren();
 for(const r of repoDraft){
  const row=el('div',undefined,'repo-row'),name=input(r.name,'Project name'),path=input(r.path,'/Users/you/Projects/repository');name.required=path.required=true;name.oninput=()=>r.name=name.value;path.oninput=()=>r.path=path.value;
  row.append(field('Name',name),field('Directory',path),button('Remove',()=>{repoDraft=repoDraft.filter(p=>p.id!==r.id);renderRepos();},'danger'));$('repos').append(row);
 }
}
$('addRepo').onclick=()=>{repoDraft.push({id:uid(),name:'',path:''});renderRepos();};
$('workspaceForm').onsubmit=e=>{
 e.preventDefault();try{
  const existing=state.spaces.find(w=>w.id===editing.id);if(existing&&activeRun(existing))throw Error('Wait until running missions finish.');
  const allowed=allowedValues();if(repoDraft.some(r=>!r.path.trim().startsWith('/')))throw Error('Repository directories must be absolute paths.');
  const changed=existing?.workers.filter(a=>a.enabled&&!allowed.includes(a.runtime))||[];
  if(changed.length&&!confirm('Reassign '+changed.length+' crew member(s) to the default runtime and clear their old model selection?'))return;
  for(const r of repoDraft){const old=editing.repositories.find(x=>x.id===r.id);if(old&&old.path.trim()!==r.path.trim())r.id=uid();}
  if($('autoDispatch').checked&&!existing?.autoDispatch&&!confirm('Enable automatic worker launch approvals for this workspace? Agents can edit the configured checkout and incur provider usage. Sensitive and explicit Owner decisions remain manual.'))return;
  const next=normalize({...editing,autoDispatch:$('autoDispatch').checked,workers:existing?editing.workers:editing.workers.map(a=>({...a,runtime:$('defaultRuntime').value})),name:$('editName').value,description:$('editDescription').value,icon:$('editIcon').value,color:$('editColor').value,persistHistory:$('persistHistory').checked,allowed,defaultRuntime:$('defaultRuntime').value,defaultModel:$('defaultModel').value,repositories:repoDraft});
  const ok=existing?update(next):commit({...state,spaces:[...state.spaces,next],currentId:next.id});
  if(ok){saveHistory();$('editor').close();render();restoreDraft();renderManager();}else $('editError').textContent='Configuration was not saved.';
 }catch(e){$('editError').textContent=e.message;}
};
$('export').onclick=()=>{const blob=new Blob([JSON.stringify(exportConfig(state),null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=el('a');a.href=url;a.download='onepiece-world-workspaces.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$('import').onclick=()=>$('importFile').click();
$('importFile').onchange=async e=>{const file=e.target.files[0];if(!file)return;try{if(file.size>2e6)throw Error('File too large.');const items=importConfig(JSON.parse(await file.text()));if(commit({...state,spaces:[...state.spaces,...items]})){renderManager();render();restoreDraft();notice('Imported '+items.length+' workspace(s) as independent copies.');}}catch(e){notice('Import failed: '+e.message);alert('Import failed: '+e.message);}finally{e.target.value='';}};
function openCrewEditor(){
 const w=ws();if(!w||activeRun(w)){notice('Select a workspace and wait until prompt submission finishes.');return;}crewId=w.id;$('crewTitle').textContent=w.name+' — Crew builder';$('crewError').textContent='';$('workers').replaceChildren();
 w.workers.forEach((a,i)=>{
  const row=el('div',undefined,'crew-card');const top=el('div',undefined,'crew-heading');const icon=el('canvas');icon.width=36;icon.height=44;sprite(icon.getContext('2d'),i,2,5,2);const enabled=el('input');enabled.type='checkbox';enabled.checked=a.enabled;enabled.dataset.field='enabled';top.append(icon,field('Enable '+a.name,enabled));row.append(top);
  const grid=el('div',undefined,'crew-fields');for(const f of ['name','role','runtime','model','instructions']){
   const control=f==='runtime'?select(w.allowed,a[f]):f==='instructions'?el('textarea'):input(a[f]);control.value=a[f];control.dataset.field=f;grid.append(field(f[0].toUpperCase()+f.slice(1),control));if(f==='runtime')control.onchange=()=>{grid.querySelector('[data-field=model]').value='';};
  }
  const skill=el('textarea');
  skill.dataset.field='skill';
  skill.value=a.skill||'';
  skill.maxLength=12000;
  skill.placeholder='Optional SKILL.md content';
  const upload=el('input');
  upload.type='file';
  upload.accept='.md,text/markdown';
  upload.onchange=async()=>{
   try{
    const f=upload.files[0];
    if(!f)return;
    if(f.size>48000)throw Error('Skill too large');
    const value=await f.text();
    if(value.length>12000||value.includes('\0'))throw Error('Invalid skill (maximum 12000 characters)');
    skill.value=value;
   }catch(e){$('crewError').textContent=e.message;}
   finally{upload.value='';}
  };
  const skillBox=el('div',undefined,'crew-skill');
  skillBox.append(
   field('Upload SKILL.md (saved locally with crew configuration)',upload),
   button('Remove skill',()=>{skill.value='';}),
   field('Skill content',skill)
  );
  const readiness=el('p',undefined,'muted');
  const showReadiness=()=>{
   const id=grid.querySelector('[data-field=runtime]').value;
   readiness.textContent=runtimeStatus(id,i===0);
  };
  grid.querySelector('[data-field=runtime]').addEventListener('change',showReadiness);
  showReadiness();
  row.append(grid,readiness,skillBox);$('workers').append(row);
 });$('settings').showModal();
};
$('save').onclick=()=>{try{
 const w=state.spaces.find(x=>x.id===crewId);if(!w||activeRun(w))throw Error('Wait until active missions finish.');
 const workers=[...$('workers').children].map(row=>Object.fromEntries([...row.querySelectorAll('[data-field]')].map(c=>[c.dataset.field,c.type==='checkbox'?c.checked:c.value])));
 if(workers.some(a=>!a.name.trim()||!a.role.trim()))throw Error('Every crew member needs a name and role.');
 if(update(normalize({...w,workers}))){$('settings').close();render();restoreDraft();}
 }catch(e){$('crewError').textContent=e.message;}};
$('setup').onclick=openCrewEditor;
$('editCrew').onclick=openCrewEditor;
document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>$(b.dataset.close).close());
function renderAttachments(){
 const area=$('attachmentList'),k=key(),items=fileDrafts.get(k)||[];
 area.replaceChildren();area.hidden=!items.length;
 items.forEach((f,i)=>{const chip=el('span',undefined,'attachment-chip');chip.append(el('span',f.name+' · '+Math.ceil(f.size/1024)+' KB'),button('×',()=>{if(running.has(k))return;fileDrafts.set(k,items.filter((_,j)=>j!==i));renderAttachments();}));area.append(chip);});
}
let pickerScope=null;
$('attachFiles').onclick=()=>{pickerScope=key();$('chatFiles').click();};
$('chatFiles').onchange=e=>{
 const k=key(),files=[...(fileDrafts.get(k)||[]),...e.target.files];e.target.value='';
 if(!activeAddress()||pickerScope!==k)return;
 if(files.length>5||files.reduce((n,f)=>n+f.size,0)>5_000_000){notice('Attach up to five files, 5 MB total.');return;}
 fileDrafts.set(k,files);renderAttachments();
};
async function encodeFiles(files){return Promise.all(files.map(async f=>{const bytes=new Uint8Array(await f.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));return {name:f.name,data:btoa(binary)};}));}
$('chatTools').onclick=()=>{const menu=$('chatToolMenu');menu.hidden=!menu.hidden;$('chatTools').setAttribute('aria-expanded',String(!menu.hidden));};
$('toolKeys').onclick=()=>{$('chatToolMenu').hidden=true;$('chatTools').setAttribute('aria-expanded','false');$('toggleKeys').click();};
$('toolHelp').onclick=()=>{$('toolHelpText').hidden=!$('toolHelpText').hidden;};
$('toolCommands').onclick=()=>{switchMode(true);$('liveTerminalStatus').textContent='Connect, focus terminal and type /, or use / Commands after connecting.';};
$('toolGit').onclick=()=>{location.hash='#/shipyard';};
$('captainHistorySettings').onclick=()=>{if(ws())openEditor(ws());};
$('send').onclick=async()=>{
 const w=ws(),r=repo(),a=w?.workers[selected],i=selected,prompt=$('prompt').value.trim(),addr=activeAddress(),sc=scope(),k=key();
 if(!w||!r||!a?.enabled||!prompt||!addr||busy(i)||pending.has(k))return;
 if(i===0&&!w.persistHistory){notice('Enable history in workspace settings before sending Captain requests.');return;}
 const request={workspace:w.id,repo:r.id,worker:i,conversation:addr};
 const files=[...(fileDrafts.get(k)||[])];
 if(files.length&&!confirm('Copy '+files.length+' selected file(s) to the private local attachment directory and send their paths to this AI agent? Files may be read by the provider.'))return;
 running.set(k,{workspace:w.id,scope:sc});render();
 let submitted=false;
 try{
  await ready();
  // Read before sending; if the session cannot be verified, don't send.
  const baseline=await api('session',{...request,action:'read'});
  pending.set(k,{before:String(baseline.output||''),prompt,request,started:Date.now()});
  views.set(k,{type:'SUBMITTING',text:'Sending your instruction…'});
  submitted=true;
  const result=await api('session',{...request,action:'send',orchestrate:i===0&&!!baseline.managed,prompt,files:await encodeFiles(files)});
  if(result.managed){
   pending.delete(k);fileDrafts.delete(k);drafts.delete(k);
   if(k===key())$('prompt').value='';
   views.set(k,{type:'CAPTAIN',text:'Waiting for structured output…'});
   return;
  }
  const visible=prompt+(files.length?'\nAttachments: '+files.map(f=>f.name).join(', '):'');
  conversationMessages(k);addMessage(k,'owner',visible);histories.set(k,(histories.get(k)||'')+'\nOwner: '+visible+'\n');fileDrafts.delete(k);
  drafts.delete(k);if(k===key())$('prompt').value='';
  views.set(k,{type:'WAITING FOR AGENT',text:'Instruction submitted. Waiting for live terminal output…'});
 }catch(e){
  pending.delete(k);views.set(k,{type:'ERROR',text:e.message+(submitted?(activeStructured()?' — review Missions and the run log before resending.':' — check the terminal before resending.'):'')});
 }finally{
  running.delete(k);saveHistory();render();if(route==='workspaces')renderManager();
  if(k===key())statusSession(true);
 }
};
$('prompt').addEventListener('keydown',e=>{if((e.metaKey||e.ctrlKey)&&e.key==='Enter'&&!$('send').disabled){e.preventDefault();$('send').click();}});
let route='world';
const pages=['world','deck','workspaces','crew','runtimes','conversations','settings','setup','missions','shipyard','observatory'];
$('workspacePage').append($('manager'));
function renderCrewOverview(){
 const w=ws(),area=$('crewOverview');area.replaceChildren();area.className='crew-overview';$('editCrew').disabled=!w||activeRun(w);
 if(!w){area.append(el('p','Create or restore a workspace first.'));return;}
 w.workers.forEach((a,i)=>{const card=el('article',undefined,'ws-card crew-summary'),icon=el('canvas');icon.width=36;icon.height=44;sprite(icon.getContext('2d'),i,2,5,2);const details=el('div');details.append(el('h3',a.name),el('p',a.role,'muted'),el('p',runtimes[a.runtime]+' · '+(a.model||(a.runtime===w.defaultRuntime?w.defaultModel:'')||'Default model'),'muted'),el('p',signatures[i],'signature-name'));const toggle=button(a.enabled?'Enabled':'Disabled',async()=>{if(activeRun(w))return;if(a.enabled&&!confirm('Disable '+a.name+'? Existing terminals will continue running. Re-enable this crew member to access conversations.'))return;const current=state.spaces.find(x=>x.id===w.id);if(!current)return;const workers=current.workers.map((worker,j)=>j===i?{...worker,enabled:!worker.enabled}:worker);if(update({...current,workers})){await configTail;render();restoreDraft();refreshDeck(true);}},'crew-switch');toggle.setAttribute('role','switch');toggle.setAttribute('aria-checked',String(a.enabled));toggle.disabled=activeRun(w);details.append(toggle);card.classList.toggle('crew-disabled',!a.enabled);card.append(icon,details);area.append(card);});
}
function renderConversationCrew(){
 const area=$('conversationCrew');area.replaceChildren();ws()?.workers.forEach((a,i)=>{if(a.enabled)area.append(button(a.name,()=>choose(i),selected===i?'active':''));});
}
function runtimeStatus(id,captain){
 const info=runtimeInfo.find(r=>r.id===id);
 if(!info)return 'Detection unavailable';
 const role=captain?'Captain':'Crew';
 return [info.version,role+(info[captain?'captain':'worker']?' eligible':' unavailable'),info.reason].filter(Boolean).join(' · ');
}
let runtimeChangeBusy=false;
async function runtimeMutation(data){
 if(runtimeChangeBusy)return;
 runtimeChangeBusy=true;renderRuntimes();
 try{await ready();await api('runtimes',{...data,trusted:true});await refreshRuntimeCatalog();notice('Runtime catalog updated.');}
 catch(e){notice(e.message);}
 finally{runtimeChangeBusy=false;renderRuntimes();}
}
function renderRuntimes(){
 const area=$('runtimeOverview');area.replaceChildren();
 const rows=[...runtimeInfo,...Object.keys(runtimes).filter(id=>!runtimeInfo.some(r=>r.id===id)).map(id=>({id}))];
 for(const info of rows){
  const {id}=info;const card=el('article',undefined,'ws-card');
  card.append(el('h3',runtimes[id]||id),el('p',info.custom?'Custom · '+info.driver:'Built-in runtime','tag'),
   el('p',info.enabled===false?'Disabled by Owner':info.installed?'Installed on this device':'Unavailable / not detected','muted'),
   el('p',ws()?.allowed.includes(id)?'Allowed in current workspace':'Not allowed in current workspace','tag'));
  if(info.executable)card.append(el('p',info.executable,'muted'));
  card.append(el('p',runtimeStatus(id,true),'muted'),el('p',runtimeStatus(id,false),'muted'));
  const assigned=ws()?.workers.filter(a=>a.enabled&&a.runtime===id)||[];
  for(const a of assigned)card.append(el('p',a.name+' — '+(a.model||(id===ws().defaultRuntime?ws().defaultModel:'')||'Default model')));
  if(info.custom){
   const controls=el('div',undefined,'toolbar');
   for(const action of [info.enabled?'disable':'enable','remove']){
    const b=button(action[0].toUpperCase()+action.slice(1),()=>{if(confirm(action+' custom adapter '+id+'?'))runtimeMutation({action,id});},action==='remove'?'danger':undefined);b.disabled=runtimeChangeBusy;controls.append(b);
   }card.append(controls);
  }area.append(card);
 }
 const tools=el('div',undefined,'toolbar');
 const refresh=button('Refresh runtime status',async()=>{try{await refreshRuntimeCatalog();renderRuntimes();}catch(e){notice(e.message);}});
 const edit=button('Edit runtime policy',()=>{const w=ws();if(w)openEditor(w);});edit.disabled=!ws()||activeRun(ws());
 const add=button('+ Register adapter',()=>{$('adapterError').textContent='';$('adapterTrust').checked=false;$('adapterDialog').showModal();});
 add.disabled=runtimeChangeBusy;tools.append(refresh,edit,add);area.append(tools);
}
$('adapterForm').onsubmit=async e=>{
 e.preventDefault();if(runtimeChangeBusy)return;
 const driver=$('adapterDriver').value, captain=$('adapterCaptain').checked;
 const manifest={id:$('adapterId').value.trim(),manifestVersion:1,adapterApiVersion:'1.0',adapterVersion:'1.0.0',driver,
   permissions:captain?['list_crew']:[],roles:captain?['worker','captain']:['worker']};
 if(!$('adapterTrust').checked){$('adapterError').textContent='Explicit Owner trust is required.';return;}
 if(driver==='local-process'){
  manifest.executable=$('adapterExecutable').value.trim();
  manifest.sha256=$('adapterDigest').value.trim();
  manifest.permissions=captain?['crew']:[]; // expands only to host-owned scoped operations
 }
 runtimeChangeBusy=true;$('registerAdapter').disabled=true;$('adapterError').textContent='';
 try{await ready();await api('runtimes',{action:'register',trusted:true,manifest});await refreshRuntimeCatalog();$('adapterDialog').close();renderRuntimes();}
 catch(e){$('adapterError').textContent=e.message;}
 finally{runtimeChangeBusy=false;$('registerAdapter').disabled=false;}
};
$('adapterDriver').onchange=()=>{$('adapterExecutableFields').hidden=$('adapterDriver').value!=='local-process';};
function renderOnboarding(){
 const w=ws(),area=$('setupChecklist');area.replaceChildren();
 const steps=[['Workspace',!!w,'Choose or create a workspace.',()=>{location.hash='/workspaces';}],['Repository',!!repo(),'Add an absolute directory in workspace settings.',()=>{if(w)openEditor(w);else location.hash='/workspaces';}],['Crew',!!w?.workers.some(a=>a.enabled),'Review identities, roles and enabled crew.',()=>{location.hash='/crew';}],['Runtime',!!w?.allowed.some(id=>runtimeInfo.some(r=>r.id===id&&r.installed)),'Choose a detected runtime and review model assignments.',()=>{location.hash='/runtimes';}]];
 for(const [name,done,description,action] of steps){const card=el('article',undefined,'ws-card');card.append(el('h3',(done?'✓ ':'○ ')+name),el('p',description,'muted'),button('Configure',action));area.append(card);}
}
$('launchWorld').onclick=()=>{location.hash='/world';};
function setDialogueLayout(mode){
 const panel=$('dialoguePanel'),min=mode==='minimized',max=mode==='expanded';
 panel.dataset.layout=mode;
 $('minimizeDialogue').textContent=min?'＋':'−';
 $('minimizeDialogue').setAttribute('aria-expanded',String(!min));
 $('minimizeDialogue').setAttribute('aria-label',min?'Restore dialogue':'Minimize dialogue');
 $('minimizeDialogue').title=min?'Restore dialogue':'Minimize dialogue';
 $('maximizeDialogue').textContent=max?'↙':'⛶';
 $('maximizeDialogue').setAttribute('aria-pressed',String(max));
 $('maximizeDialogue').setAttribute('aria-label',max?'Restore dialogue size':'Expand dialogue');
 $('maximizeDialogue').title=max?'Restore dialogue size':'Expand dialogue';
 if(!min)requestAnimationFrame(()=>chatScroll.reveal());
}
$('minimizeDialogue').onclick=()=>setDialogueLayout($('dialoguePanel').dataset.layout==='minimized'?'normal':'minimized');
$('maximizeDialogue').onclick=()=>setDialogueLayout($('dialoguePanel').dataset.layout==='expanded'?'normal':'expanded');
function showDialogue(){if(!['world','deck'].includes(route))return;$(route==='deck'?'deckDialogueDock':'dialogueDock').append($('dialoguePanel'));$('dialoguePanel').hidden=false;if($('dialoguePanel').dataset.layout==='minimized')setDialogueLayout('normal');render();loadConversations();}
const missionPage=$('missionPage'),gameMissionDialog=$('gameMissionDialog');
const missionHome=document.createComment('mission board home');missionPage.before(missionHome);
function closeGameMissionBoard(){
 if(gameMissionDialog.open)gameMissionDialog.close();
 if(missionPage.parentNode===gameMissionDialog){missionHome.after(missionPage);missionPage.hidden=route!=='missions';$('closeGameMissions').hidden=true;}
}
gameMissionDialog.addEventListener('close',()=>{if(gameMissionDialog.open)return;closeGameMissionBoard();if(route==='world'&&document.body.classList.contains('game-mode'))$('gameMissions').focus();});
$('closeGameMissions').onclick=closeGameMissionBoard;
$('gameMissions').onclick=()=>{
 if(gameMissionDialog.open)return;
 gameMissionDialog.append(missionPage);missionPage.hidden=false;$('closeGameMissions').hidden=false;
 gameMissionDialog.showModal();renderMissions();
};
let gameCountGeneration=0,gameCountBusy=false;
async function refreshGameMissionCount(){
 if(gameCountBusy||route!=='world'||!document.body.classList.contains('game-mode'))return;
 const wid=ws()?.id,generation=++gameCountGeneration;gameCountBusy=true;
 try{await ready();if(!wid)throw Error('No workspace');const result=await api('mission-count?workspace='+encodeURIComponent(wid));
  if(generation===gameCountGeneration&&wid===ws()?.id){$('gameMissions').textContent='Mission Board · '+result.pending;$('gameMissions').classList.toggle('urgent',result.pending>0);}
 }catch{if(generation===gameCountGeneration){$('gameMissions').textContent='Mission Board · —';$('gameMissions').classList.remove('urgent');}}
 finally{gameCountBusy=false;}
}
function navigate(){
 closeGameMissionBoard();
 const requested=location.hash.slice(1).replace(/^\//,'');route=pages.includes(requested)?requested:'world';
 if(route!=='world')document.body.classList.remove('game-mode');
 for(const p of document.querySelectorAll('[data-page]'))p.hidden=p.dataset.page!==route;
 for(const a of document.querySelectorAll('[data-route]')){a.classList.toggle('active',a.dataset.route===route);if(a.dataset.route===route)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}
 leaveTerminal();$('dialoguePanel').hidden=true;setDialogueLayout('normal');
 if(route==='conversations'){$('conversationDock').append($('dialoguePanel'));$('dialoguePanel').hidden=false;}
 else if(route==='world')$('dialogueDock').append($('dialoguePanel'));
 else if(route==='deck')$('deckDialogueDock').append($('dialoguePanel'));
 render();restoreDraft();refreshDeck(true);if(route==='conversations')loadConversations();if(route==='missions')renderMissions();if(route==='shipyard'){clearGit();loadGit();};if(route==='observatory')renderHealth();if(route==='world')refreshGameMissionCount();
}
window.addEventListener('hashchange',navigate);
$('openDialogue').onclick=showDialogue;$('closeDialogue').onclick=()=>{leaveTerminal();$('dialoguePanel').hidden=true;setDialogueLayout('normal');};
$('collapseNav').onclick=()=>document.body.classList.toggle('nav-collapsed');
$('gameMode').onclick=()=>{document.body.classList.add('game-mode');location.hash='/world';refreshGameMissionCount();};
$('exitGame').onclick=()=>document.body.classList.remove('game-mode');
window.addEventListener('keydown',e=>{if(!terminalMode&&!e.defaultPrevented&&e.key==='Escape'&&!document.querySelector('dialog[open]')){if(!$('dialoguePanel').hidden&&$('dialoguePanel').dataset.layout==='expanded'){setDialogueLayout('normal');return;}document.body.classList.remove('game-mode');if(['world','deck'].includes(route))$('dialoguePanel').hidden=true;}});
function ctx(action,extra={}){
 const w=ws(),r=repo();if(!w||!r||selected<0)throw Error('Select a workspace, repository and worker first.');
 return {action,workspace:w.id,repo:r.id,worker:selected,...extra};
}
let terminalKey=null, polling=false, sessionBusy=false, requestGeneration=0, folderState=null;
let keyBusy=false,keyPanelManual=false,launchScope=null;
let terminalMode=false,runLogMode=false;
const runLogs=new Map();
function activeStructured(){
 const c=(conversationLists.get(scope())||[]).find(x=>x.address===activeAddress());
 return !!(c?.managed||c?.structured);
}
function renderRunLog(k,status){
 const log=$('runLog'),lines=runLogs.get(k)||[];
 const content=lines.join('\n')||'No structured events recorded yet.';
 if(log.textContent!==content){
  const bottom=log.scrollHeight-log.scrollTop-log.clientHeight<36;
  log.textContent=content;if(bottom)log.scrollTop=log.scrollHeight;
 }
 $('runLogStatus').textContent='Read-only · '+(status||'checking');
}
const terminalView=new TerminalView(api,ready,$('xtermHost'),$('liveTerminalStatus'),()=>renderDialogueControls());
function leaveTerminal(){terminalMode=false;runLogMode=false;if(terminalView.attached||terminalView.ended)terminalView.detach();$('chatPane').hidden=false;$('liveTerminalPane').hidden=true;$('runLogPane').hidden=true;}
function switchMode(on){
 if(on&&!activeAddress())return;
 runLogMode=on&&activeStructured();
 terminalMode=on;$('chatPane').hidden=on;$('liveTerminalPane').hidden=!on||runLogMode;
 $('runLogPane').hidden=!runLogMode;
 if(!on||runLogMode){terminalView.detach();statusSession(true);}
 renderDialogueControls();
}
const liveKeys={'ctrl+c':'\x03','ctrl+d':'\x04','ctrl+r':'\x12',up:'\x1b[A',down:'\x1b[B',left:'\x1b[D',right:'\x1b[C',pageup:'\x1b[5~',pagedown:'\x1b[6~',esc:'\x1b',tab:'\t',enter:'\r',backspace:'\x7f',slash:'/'};
$('liveKeyTools').querySelectorAll('button').forEach(b=>b.onclick=()=>{const k=b.dataset.byte;if(['ctrl+c','ctrl+d'].includes(k)&&!confirm('Send '+k+' to the live terminal? This may interrupt or exit work.'))return;terminalView.input(liveKeys[k]);});
$('chatMode').onclick=()=>switchMode(false);
$('terminalMode').onclick=()=>switchMode(true);
$('connectTerminal').onclick=()=>{if(activeAddress()&&!activeStructured())terminalView.connect(ctx('open',{conversation:activeAddress()}));};
$('disconnectTerminal').onclick=()=>terminalView.detach();
window.addEventListener('pagehide',()=>terminalView.detach());
function defaultModel(w,a,runtime){
 return runtime===a?.runtime?(a.model||(w.defaultRuntime===runtime?w.defaultModel:'')||''):(w.defaultRuntime===runtime?w.defaultModel:'');
}
function setRuntimeFields(w,a,selectId,modelId){
 const select=$(selectId);select.replaceChildren(...(w?.allowed||[]).map(r=>new Option(runtimes[r],r)));
 select.value=a?.runtime||w?.defaultRuntime||'';$(modelId).value=w&&a?defaultModel(w,a,select.value):'';
}
$('launchRuntime').onchange=()=>{if(ws())$('launchModel').value=defaultModel(ws(),ws().workers[selected],$('launchRuntime').value);renderDialogueControls();};
function updateOptions(select,options,value){
 const same=select.options.length===options.length&&options.every((o,i)=>select.options[i].value===o.value&&select.options[i].textContent===o.textContent);
 if(!same)select.replaceChildren(...options);
 if(select.value!==value)select.value=value;
}
function renderDialogueControls(){
 const w=ws(),r=repo(),sc=scope(),addr=activeAddress(),k=key(),list=conversationLists.get(sc)||[];
 const a=w?.workers[selected];if(sc!==launchScope){launchScope=sc;setRuntimeFields(w,a,'launchRuntime','launchModel');}
 const pr=$('dialogProject');updateOptions(pr,[new Option(w?.repositories.length?'Choose project':'No project yet',''),...(w?.repositories||[]).map(p=>new Option(p.name,p.id))],r?.id||'');
 pr.disabled=!w||sessionBusy;
 $('quickProject').disabled=!w||sessionBusy;
 const cp=$('conversationPicker');updateOptions(cp,[new Option('Select conversation',''),...list.map(c=>new Option(c.title+' · '+(runtimes[c.runtime]||'Unknown AI')+' · '+c.address+(c.status==='closed'?' (closed)':''),c.address))],addr||'');
 cp.disabled=!r||sessionBusy;
 $('launchSession').disabled=!r||!a?.enabled||selected<0||sessionBusy||terminalView.attached;
 $('launchRuntime').disabled=!w||sessionBusy;
 $('launchModel').disabled=!w||sessionBusy;
 const conversation=list.find(c=>c.address===addr);
 const managed=conversation?.managed||conversation?.structured;
 const info=runtimeInfo.find(x=>x.id===$('launchRuntime').value);
 if(selected===0&&info&&!info.captain)$('launchSession').disabled=true;
 const actualLabel=addr?(runtimes[conversation?.runtime]||'Runtime unknown')+' · '+(conversation?.model===null||conversation?.model===undefined?'Model unknown':conversation.model||'Runtime default')+' · '+addr:'No conversation selected';
 $('conversationRuntime').textContent=actualLabel+(addr&&selected===0?(conversation?.dispatcher?' · Crew dispatcher · Structured dialogue':conversation?.legacy?' · Legacy session · Create a new conversation for delegation':' · Crew dispatch unavailable for this session'):'');
 if(addr&&a){$('identity').textContent=a.name+' — '+a.role+' / '+(runtimes[conversation?.runtime]||'Unknown AI');$('activity').textContent=actualLabel;}
 $('chatMode').setAttribute('aria-pressed',String(!terminalMode));$('terminalMode').setAttribute('aria-pressed',String(terminalMode));
 if(!addr&&selected===0)$('conversationRuntime').textContent=runtimeStatus($('launchRuntime').value,true);
 if(conversation?.structured)$('conversationRuntime').textContent=actualLabel+' · Structured worker report';
 $('terminalMode').textContent=managed?'Live run log':'Live terminal';
 $('terminalMode').title=managed?'Read-only log of structured runtime events':'Connect to the interactive Herdr terminal';
 $('terminalMode').disabled=!addr||sessionBusy;
 if(runLogMode)renderRunLog(k,conversation?.status);
 $('connectTerminal').disabled=!addr||terminalView.attached||managed;
 $('disconnectTerminal').disabled=!terminalView.attached;
 const unavailable=list.find(c=>c.address===addr)?.status;
 $('activity').dataset.status=unavailable||'unassigned';if(addr)$('activity').textContent=(activityLabels[unavailable]||'Checking')+' · '+actualLabel;
 const blocked=unavailable==='blocked';
 const allowed=!!a?.enabled&&!!addr&&!!r&&!sessionBusy&&!['closed','directory changed','scope mismatch','unverified','forbidden'].includes(unavailable);
 const historyRequired=!!w&&selected===0&&!w.persistHistory;
 $('captainHistoryNotice').hidden=!historyRequired;
 $('captainHistorySettings').disabled=sessionBusy||!!(w&&activeRun(w));
 $('captainTerminalNotice').hidden=!(terminalMode&&!runLogMode&&selected===0&&conversation?.dispatcher);
 $('send').disabled=!allowed||conversation?.structured||conversation?.legacy||(managed&&unavailable==='working')||terminalMode||blocked||keyBusy||busy(selected)||pending.has(k)||historyRequired;
 $('prompt').placeholder=historyRequired?'Enable workspace history before sending a Captain request.':blocked?'Answer the terminal question using the controls above…':'Give your crew an instruction...';
 $('toggleKeys').disabled=!allowed||managed;
 $('terminalControls').hidden=managed||!allowed||!(blocked||keyPanelManual);
 $('toggleKeys').setAttribute('aria-expanded',String(!$('terminalControls').hidden));
 $('terminalControlTitle').textContent=blocked?'Needs your input':'Terminal controls';
 $('terminalWarning').hidden=!blocked;
 $('rawAnswerRow').hidden=!blocked;
 $('sendRaw').disabled=!allowed||!blocked||keyBusy||busy(selected);
 $('rawAnswer').disabled=$('sendRaw').disabled;
 $('terminalKeyboard').querySelectorAll('button').forEach(b=>b.disabled=!allowed||keyBusy||busy(selected));
 $('prompt').disabled=!w||selected<0;
 $('attachFiles').disabled=!allowed||blocked||busy(selected)||pending.has(k);
 $('toolCommands').disabled=!allowed||managed;
 $('toolKeys').disabled=!allowed||managed;
 $('liveKeyTools').querySelectorAll('button').forEach(b=>b.disabled=!terminalView.current?.term);
 renderAttachments();
 const view=views.get(k);
 const priorReply=$('reply').textContent;
 $('replyType').textContent=view?.type||'DIALOGUE';
 $('reply').textContent=view?.text||(addr?(managed?'Ready for a Captain request.':'Waiting for terminal output…'):r?'Start a new conversation or choose a previous session.':'Choose a project or use + Project to add one.');
 $('sessionStatus').textContent=addr?addr+' · '+(list.find(x=>x.address===addr)?.status||'checking'):'No active conversation';
 renderChat(k,view,priorReply!==$('reply').textContent);
}
function setActive(sc,addr){conversationByScope.set(sc,addr||null);if(sc===scope()){render();restoreDraft();}}
async function sessionAction(action,extra={}){
 const request=ctx(action,extra);await ready();return api('session',request);
}
async function loadConversations(preferred){
 const sc=scope(),generation=++requestGeneration;
 if(!repo()||selected<0){renderDialogueControls();return;}
 try{
  const data=await sessionAction('list');if(sc!==scope()||generation!==requestGeneration)return;
  conversationLists.set(sc,data.items);
  // RC.1 had one history per worker/project. Copy only to its migrated binding;
  // keep original history as a backup, never attach it to a fresh session.
  const migrated=data.items.find(c=>c.title==='Existing conversation');
  if(migrated&&histories.has(sc)){
   const mk=JSON.stringify([...JSON.parse(sc),migrated.address]);
   if(!histories.has(mk)){histories.set(mk,histories.get(sc));saveHistory();}
  }
  const addr=preferred===undefined?data.active:preferred;
  setActive(sc,addr&&data.items.some(c=>c.address===addr)?addr:null);
  if(data.warning)$('sessionStatus').textContent=data.warning;
  if(activeAddress())statusSession(true);
 }catch(e){if(sc===scope()&&generation===requestGeneration){views.set(key(),{type:'ERROR',text:e.message});renderDialogueControls();}}
}
function observeTurn(k,row,output){
 if(row.status==='blocked'){
  if(pending.has(k))pending.get(k).seenActive=true;
  views.set(k,{type:'NEEDS INPUT · TERMINAL',text:output.replace(/\s+$/,'').split('\n').slice(-28).join('\n')||'Read the terminal before responding.'});
  return; // Keep pending turn while Owner chooses. Never auto-approve.
 }
 const wait=pending.get(k);
 if(wait){
  if(row.status==='working'){wait.seenActive=true;if(views.get(k)?.type==='NEEDS INPUT · TERMINAL')views.set(k,{type:'WORKING',text:'Agent is working after your input…'});}
  const delta=turnDelta(wait.before,output,wait.prompt);
  const finished=row.status==='done'||(row.status==='idle'&&(wait.seenActive||Date.now()-wait.started>15000));
  if(delta){
   const ex=latestExcerpt(delta,true);
   if(ex.kind==='agent excerpt'&&ex.text&&ex.text!==latestExcerpt(wait.before).text){
    views.set(k,{type:'LIVE AGENT EXCERPT',text:ex.text});
    if(finished){conversationMessages(k);addMessage(k,'agent',ex.text);histories.set(k,(histories.get(k)||'')+'Agent excerpt: '+ex.text+'\n');pending.delete(k);saveHistory();}
   }else if(finished&&Date.now()-wait.started>3500){views.set(k,{type:'TERMINAL SCREEN · UNVERIFIED TURN',text:ex.text||'Read Live terminal for the actual result.'});pending.delete(k);}
  }else if(finished&&Date.now()-wait.started>5000){
   views.set(k,{type:'TERMINAL SCREEN · UNVERIFIED TURN',text:latestExcerpt(output).text||'No new response could be identified. Inspect Live terminal.'});pending.delete(k);
  }
 }else if(views.get(k)?.type!=='ERROR'){
  const ex=latestExcerpt(output);
  const last=(messages.get(k)||[]).at(-1);
  if(ex.text&&ex.text!==last?.text)views.set(k,{type:ex.kind==='agent excerpt'?'LATEST TERMINAL AGENT EXCERPT':'LIVE TERMINAL EXCERPT',text:ex.text});
  else if(last?.role==='agent')views.set(k,{type:'LATEST AGENT EXCERPT',text:last.text});
  else views.set(k,{type:'SESSION',text:'No readable new response. Open Live terminal for full output.'});
 }
}
const observing=new Set(),eventCursors=new Map();
async function replayManaged(k,request,row){
 let after=eventCursors.get(k)||0;
 const data=await api('session',{...request,action:'events',after});
 if(k!==key())return;
 const list=conversationMessages(k);
 for(const event of data.events){
  if(event.seq<=after)continue;
  after=event.seq;
  if(event.kind!=='owner'){
   const log=runLogs.get(k)||[];
   const when=new Date(event.created*1000).toLocaleTimeString();
   const body=event.body||'';
   const kind=event.kind==='message'?'ASSISTANT':event.kind.toUpperCase();
   log.push('['+when+'] '+kind+(body?' · '+body:''));
   runLogs.set(k,log.slice(-300));
  }
  if(event.kind==='owner'||event.kind==='message'){
   list.push({role:event.kind==='owner'?'owner':'agent',text:event.body,at:event.created*1000,structured:true});
  }
  if(event.kind==='error')views.set(k,{type:'ERROR',text:event.body});
  if(event.kind==='started')views.set(k,{type:'CAPTAIN',text:'Working…'});
  if(event.kind==='completed')views.set(k,{type:'CAPTAIN',text:'Turn complete. Continue in Dialogue if input is needed, or review the mission in Missions.'});
  if(event.kind==='canceled')views.set(k,{type:'CAPTAIN',text:'Turn canceled.'});
 }
 eventCursors.set(k,after);messages.set(k,list);
 if(row.error)views.set(k,{type:'ERROR',text:row.error});
 if(row.status==='closed')views.set(k,{type:'WORKER',text:'Recorded worker output'});
 renderDialogueControls();
}
async function statusSession(read=false){
 const sc=scope(),k=key(),addr=activeAddress();
 if(!repo()||!addr||sessionBusy||(terminalMode&&!runLogMode)||running.has(k)||observing.has(k))return;
 observing.add(k);
 const request=ctx('status',{conversation:addr});
 try{
  await ready();const row=await api('session',request);
  if(k!==key()||sc!==scope())return;
  const item=(conversationLists.get(sc)||[]).find(c=>c.address===addr);if(item)item.status=row.status;
  renderDialogueControls();
  if(row.managed||item?.structured){
   $('terminalOutput').hidden=true;
   await replayManaged(k,request,row);
   return;
  }
  if((!read&&row.status!=='blocked')||k!==key())return;
  const data=await api('session',{...request,action:'read'});if(k!==key())return;
  const output=String(data.output||'');screens.set(k,output);$('terminalOutput').hidden=false;$('terminalOutput').textContent=output;
  observeTurn(k,row,output);renderDialogueControls();
 }catch(e){if(k===key()){if(runLogMode)$('runLogStatus').textContent='Unavailable · '+e.message;const item=(conversationLists.get(sc)||[]).find(c=>c.address===addr);if(item)item.status='unverified';$('sessionStatus').textContent=e.message;$('send').disabled=true;$('toggleKeys').disabled=true;$('terminalKeyboard').querySelectorAll('button').forEach(b=>b.disabled=true);$('sendRaw').disabled=true;}}
 finally{observing.delete(k);}
}
$('conversationPicker').onchange=async e=>{
 const addr=e.target.value,sc=scope();if(!addr){setActive(sc,null);return;}
 try{await sessionAction('resume',{address:addr});setActive(sc,addr);await loadConversations(addr);}catch(error){views.set(key(),{type:'ERROR',text:error.message});renderDialogueControls();}
};
$('listSessions').onclick=async()=>{
 const sc=scope();try{await ready();const r=repo();if(!r)throw Error('Choose a project first.');
  const list=await api('sessions');if(sc!==scope())return;
  const choices=$('sessionChoices');choices.replaceChildren();
  const matching=list.filter(x=>x.cwd===r.path||x.cwd.replace(/\/$/,'')===r.path.replace(/\/$/,''));
  if(!matching.length)choices.append(el('p','No exact directory match. Launch a new conversation instead.','muted'));
  for(const x of matching)choices.append(button(x.address+' · '+x.program+' · '+x.status,async()=>{
   if(sc!==scope())return;try{await sessionAction('bind',{address:x.address});setActive(sc,x.address);await loadConversations(x.address);}catch(e){notice(e.message);}
  }));
 }catch(e){notice(e.message);}
};
$('launchSession').onclick=async()=>{
 const sc=scope(),w=ws(),r=repo(),a=w?.workers[selected];if(!a||!r||sessionBusy)return;
 const runtime=$('launchRuntime').value,model=$('launchModel').value.trim();
 const title=a.name+' · '+r.name+' · '+new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});
 sessionBusy=true;renderDialogueControls();
 try{
  const result=await sessionAction('new',{title:title.slice(0,100),runtime,model});
  setActive(sc,result.address);if(sc===scope())await loadConversations(result.address);
 }catch(e){if(sc===scope()){views.set(key(),{type:'ERROR',text:e.message+' — inspect existing terminals before retrying.'});}}
 finally{sessionBusy=false;renderDialogueControls();}
};
$('renameConversation').onclick=async()=>{
 const addr=activeAddress(),sc=scope();if(!addr)return;const title=prompt('Conversation name',(conversationLists.get(sc)||[]).find(x=>x.address===addr)?.title||'Conversation');if(!title?.trim())return;
 try{await sessionAction('rename',{address:addr,title:title.trim()});await loadConversations(addr);}catch(e){notice(e.message);}
};
$('forgetConversation').onclick=async()=>{
 const addr=activeAddress(),sc=scope();if(!addr||!confirm('Remove this conversation from Onepiece World? The live terminal is NOT stopped.'))return;
 try{await sessionAction('forget',{address:addr});setActive(sc,null);await loadConversations(null);}catch(e){notice(e.message);}
};
$('unbindSession').onclick=async()=>{const sc=scope();try{await sessionAction('unbind');setActive(sc,null);await loadConversations(null);}catch(e){notice(e.message);}};
$('readSession').onclick=()=>statusSession(true);
$('toggleKeys').onclick=()=>{keyPanelManual=!keyPanelManual;renderDialogueControls();if(!$('terminalControls').hidden)$('terminalKeyboard').focus();};
async function terminalInput(action,value){
 const addr=activeAddress(),k=key();
 if(!addr||keyBusy||sessionBusy||busy(selected))return;
 if(action==='key'&&value==='ctrl+c'&&!confirm('Send Ctrl+C to this terminal? This may interrupt running work.'))return;
 const request=ctx(action,{conversation:addr,...(action==='key'?{key:value}:{answer:value})});
 keyBusy=true;renderDialogueControls();$('keyFeedback').textContent='Sending…';
 try{
  await ready();await api('session',request);
  if(k===key()){$('keyFeedback').textContent='Input delivered. Read the updated terminal before confirming.';if(action==='answer')$('rawAnswer').value='';}
 }catch(e){if(k===key())$('keyFeedback').textContent=e.message+' — inspect the terminal before retrying.';}
 finally{try{if(k===key())await statusSession(true);}finally{keyBusy=false;renderDialogueControls();}}
}
$('terminalKeyboard').querySelectorAll('button[data-key]').forEach(b=>b.onclick=()=>terminalInput('key',b.dataset.key));
$('terminalKeyboard').onkeydown=e=>{
 if(e.target!==$('terminalKeyboard')||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.repeat)return;
 const mapped={ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right',Enter:'enter',Escape:'esc'}[e.key];
 if(mapped){e.preventDefault();e.stopPropagation();terminalInput('key',mapped);}
};
$('sendRaw').onclick=()=>{
 const answer=$('rawAnswer').value;
 if(answer.trim()&&!$('sendRaw').disabled&&confirm('Send this text followed by Enter to the selected terminal?'))terminalInput('answer',answer);
};
$('releaseWaiting').onclick=()=>{const k=key();if(pending.has(k)&&confirm('Clear the local waiting indicator? This does not stop or cancel the agent. Inspect the live terminal before sending again.')){pending.delete(k);views.set(k,{type:'DIALOGUE',text:'Waiting indicator cleared. Check the terminal before a new instruction.'});renderDialogueControls();}};
setInterval(async()=>{if(polling||document.hidden||$('dialoguePanel').hidden)return;polling=true;try{await statusSession($('liveSession').checked);}finally{polling=false;}},2500);
// Inline project picker: configure once without navigating away from the dialogue.
let quickWorkspace=null;
$('quickProject').onclick=()=>{quickWorkspace=ws()?.id;if(!quickWorkspace)return;$('quickProjectName').value='';$('quickProjectPath').value='';$('quickProjectError').textContent='';$('folderBrowser').hidden=true;$('projectDialog').showModal();};
async function browse(path){
 try{const data=await api('folders',{path});folderState=data;$('folderBrowser').hidden=false;$('folderPath').textContent=data.path;$('folderUp').disabled=!data.parent;
 const list=$('folderList');list.replaceChildren();for(const f of data.folders)list.append(button('▸ '+f.name,()=>browse(f.path)));
 }catch(e){$('quickProjectError').textContent=e.message;}
}
$('browseHome').onclick=()=>browse('');
$('folderUp').onclick=()=>{if(folderState?.parent)browse(folderState.parent);};
$('useFolder').onclick=()=>{if(folderState){$('quickProjectPath').value=folderState.path;$('quickProjectName').value=folderState.path.split('/').filter(Boolean).at(-1)||'Project';$('folderBrowser').hidden=true;}};
$('saveProject').onclick=async()=>{
 try{const w=ws();if(!w||w.id!==quickWorkspace)throw Error('Workspace changed; reopen project picker.');
 const raw=$('quickProjectPath').value.trim();if(!raw.startsWith('/'))throw Error('Choose an absolute directory.');
 const project=await api('project/validate',{path:raw});if(ws()?.id!==quickWorkspace||!$('projectDialog').open)return;const path=project.path;
 const name=$('quickProjectName').value.trim()||project.name;const existing=ws().repositories.find(r=>r.path===path);
 const r=existing||{id:uid(),name,path};
 if(update(normalize({...ws(),repositories:existing?ws().repositories:[...ws().repositories,r],activeRepo:r.id}))){
  $('projectDialog').close();render();restoreDraft();loadConversations();
 }
 }catch(e){$('quickProjectError').textContent=e.message;}
};
// Background capture is limited to explicitly submitted web turns, not every
// terminal on the machine. A page reload or closed tab ends capture.
let backgroundBusy=false;
async function backgroundTurns(){
 if(backgroundBusy||document.hidden)return;backgroundBusy=true;
 try{
  await ready();
  for(const [k,wait] of [...pending].slice(0,8)){
   if(!wait.request||running.has(k)||observing.has(k)||(k===key()&&(!$('dialoguePanel').hidden||terminalMode)))continue;
   const info=(deckSnapshot.rooms[wait.request.workspace]||[]).find(r=>r.address===wait.request.conversation);
   if(!info||['unknown','closed','scope mismatch','directory changed'].includes(info.status)){
    if(info?.status==='closed'){pending.delete(k);views.set(k,{type:'SESSION',text:'Session ended. Last response could not be verified.'});}
    continue;
   }
   observing.add(k);
   try{const data=await api('session',{...wait.request,action:'read'});if(pending.get(k)===wait)observeTurn(k,info,String(data.output||''));}catch{}finally{observing.delete(k);}
  }
 }catch{}finally{backgroundBusy=false;}
}
setInterval(backgroundTurns,3000);
// Command Deck is a visual projection of actual workspace/session metadata.
let deckSnapshot={rooms:{},warning:'',execution:false}, deckLoaded=false, deckPolling=false, deckSignature='', wizardMode=null,wizardWorkspace=null,folderBrowseData=null;
const berthColors={working:'#e5b563',blocked:'#ff8180',done:'#89dbad',idle:'#78c1db',closed:'#89929c',unknown:'#a0a6ab','directory changed':'#ff8180','scope mismatch':'#ff8180'};
function drawDeck(){
 const grid=$('roomGrid'),workspaces=state.spaces.filter(w=>!w.archived);
 const count=workspaces.reduce((n,w)=>n+(deckSnapshot.rooms[w.id]||[]).filter(a=>['working','blocked','idle','done'].includes(a.status)).length,0);
 $('deckSummary').textContent=(deckLoaded?(deckSnapshot.warning?'Status unavailable · ':count+' live · '):'')+workspaces.length+' rooms';
 $('deckWarning').hidden=!(deckSnapshot.warning||deckLoaded&&!deckSnapshot.execution);
 $('deckWarning').textContent=deckSnapshot.warning||'Execution disabled. Start with --enable-exec before launching a new agent.';
 grid.replaceChildren();
 for(const w of workspaces){
  const zone=el('section',undefined,'room-zone');zone.style.setProperty('--room-accent',w.color);
  const records=deckSnapshot.rooms[w.id]||[], live=records.filter(a=>['working','idle','done','blocked'].includes(a.status));
  const head=el('div',undefined,'room-head'),text=el('div');text.append(el('h3',w.icon+' '+w.name),el('p',(deckLoaded?(deckSnapshot.warning?records.length+' saved conversations':live.length+' live / '+records.length+' conversations'):'Loading conversations…')+' · '+w.repositories.length+' projects'));head.append(text,button('＋ Agent',()=>openRoomWizard('agent',w.id)));zone.append(head);
  const tags=el('div',undefined,'room-projects');for(const r of w.repositories)tags.append(el('span',r.name));if(!w.repositories.length)tags.append(el('span','No project — add one when launching'));zone.append(tags);
  const berths=el('div',undefined,'agent-berths');
  for(const c of records){
   const a=w.workers[c.worker],r=w.repositories.find(x=>x.id===c.repo);if(!a||!r)continue;
   const b=button('',()=>openDeckConversation(w.id,c.repo,c.worker,c.address,c.status),'agent-berth'+(c.active?' active':''));
   b.title=c.title+' · '+r.name+' · '+c.address;
   const portrait=el('canvas');portrait.width=64;portrait.height=64;sprite(portrait.getContext('2d'),c.worker,16,20,2);
   if(!a.enabled){b.disabled=true;b.title='Crew disabled — re-enable in Crew Members';}
   const st=el('span',c.status+(c.task?' · '+c.task.status+' · '+c.task.title+(c.task.changed?' · configuration updated':''):'')+(!a.enabled?' · disabled':''),'berth-status');st.style.setProperty('--status',berthColors[c.status]||berthColors.unknown);
   b.append(portrait,el('strong',a.name),el('small',(runtimes[c.runtime]||'Unknown AI')+' · '+r.name),el('small',c.title),st);berths.append(b);
  }
  const add=button('',()=>openRoomWizard('agent',w.id),'agent-berth add-agent');add.append(el('span','＋','plus'),el('strong','Launch agent'),el('small','Choose project & crew'));berths.append(add);zone.append(berths);grid.append(zone);
 }
 const room=button('',()=>openRoomWizard('room'),'room-add');room.append(el('span','＋','plus'),el('span','Add room'),el('small','New workspace'));grid.append(room);
}
async function refreshDeck(force=false){
 if(deckPolling)return;deckPolling=true;
 try{await ready();const data=await api('rooms');
   const sig=JSON.stringify(data);deckSnapshot=data;deckLoaded=true;if(force||sig!==deckSignature){deckSignature=sig;if(route==='deck')drawDeck();renderActivity();}
 }catch(e){deckSnapshot={rooms:{},warning:'Could not read session status: '+e.message,execution:false};deckLoaded=true;deckSignature='';renderActivity();if(route==='deck')drawDeck();}
 finally{deckPolling=false;}
}
$('refreshDeck').onclick=()=>refreshDeck(true);
$('addRoom').onclick=()=>openRoomWizard('room');
setInterval(()=>{if(!document.hidden){refreshDeck();if(route==='missions'||gameMissionDialog.open)renderMissions();refreshGameMissionCount();}},2500);
async function openDeckConversation(wid,rid,worker,addr,status){
 const w=state.spaces.find(x=>x.id===wid&&!x.archived);if(!w?.workers[worker]?.enabled||!w.repositories.some(r=>r.id===rid))return;
 if(!commit({...state,currentId:wid,spaces:state.spaces.map(x=>x.id===wid?{...x,activeRepo:rid}:x)}))return;
 selected=worker;const sc=scope();
 $(route==='world'?'dialogueDock':'deckDialogueDock').append($('dialoguePanel'));$('dialoguePanel').hidden=false;
 setActive(sc,addr);render();
 try{await ready();
   if(!['closed','directory changed','scope mismatch'].includes(status))await api('session',{action:'resume',workspace:wid,repo:rid,worker,address:addr});
   if(sc!==scope())return;await loadConversations(addr);
 }catch(e){if(sc===scope()){views.set(key(),{type:'SESSION',text:e.message+' — start a new conversation if this session is no longer live.'});renderDialogueControls();}}
}
function toggleRoomProjectFields(){
 const isNew=wizardMode==='room'||$('roomProject').value==='__new';
 $('roomPathLabel').hidden=!isNew;$('roomProjectNameLabel').hidden=!isNew;$('roomBrowserControls').hidden=!isNew;
 if(!isNew){$('roomFolderList').hidden=true;$('roomBrowserPath').hidden=true;}
}
function syncRoomWorker(){
 const w=state.spaces.find(x=>x.id===wizardWorkspace),a=w?.workers[Number($('roomWorker').value)];
 setRuntimeFields(w,a,'roomAgentRuntime','roomAgentModel');
 $('roomRuntime').textContent=a?a.role+' · Crew default: '+runtimes[a.runtime]+' · '+(a.model||(a.runtime===w.defaultRuntime?w.defaultModel:'')||'Default model'):'No enabled worker in this workspace.';
}
function openRoomWizard(mode,wid=null){
 wizardMode=mode;wizardWorkspace=wid;folderBrowseData=null;
 const w=state.spaces.find(x=>x.id===wid&&!x.archived);
 if(mode==='agent'&&!w)return;
 $('wizardTitle').textContent=mode==='room'?'Add workspace room':'Launch agent';
 $('wizardContext').textContent=mode==='room'?'COMMAND DECK · THIS COMPUTER':w.name+' · THIS COMPUTER';
 $('roomFields').hidden=mode!=='room';$('agentFields').hidden=mode!=='agent';$('roomProjectSelectLabel').hidden=mode==='room';
 $('roomName').value='';$('roomPolicy').value='personal';$('roomPath').value='';$('roomProjectName').value='';$('roomConversation').value='';$('roomWizardError').textContent='';
 $('roomBrowserPath').hidden=true;$('roomFolderList').hidden=true;$('roomBrowseUp').hidden=true;$('roomBrowseUse').hidden=true;
 $('roomWorker').replaceChildren();w?.workers.forEach((a,i)=>{if(a.enabled)$('roomWorker').add(new Option(a.name+' — '+a.role,i));});
 $('roomProject').replaceChildren();for(const r of w?.repositories||[])$('roomProject').add(new Option(r.name,r.id));$('roomProject').add(new Option('＋ Add project folder','__new'));
 if(w?.activeRepo&&w.repositories.some(r=>r.id===w.activeRepo))$('roomProject').value=w.activeRepo;
 $('roomSubmit').textContent=mode==='room'?'Create room':'Launch conversation';$('roomSubmit').disabled=mode==='agent'&&!$('roomWorker').options.length;
 syncRoomWorker();toggleRoomProjectFields();$('roomWizard').showModal();
}
$('roomWorker').onchange=syncRoomWorker;$('roomAgentRuntime').onchange=()=>{const w=state.spaces.find(x=>x.id===wizardWorkspace);if(w)$('roomAgentModel').value=defaultModel(w,w.workers[Number($('roomWorker').value)],$('roomAgentRuntime').value);};$('roomProject').onchange=toggleRoomProjectFields;
async function roomBrowse(path){
 try{const data=await api('folders',{path});if(!$('roomWizard').open)return;folderBrowseData=data;
   $('roomBrowserPath').hidden=false;$('roomBrowserPath').textContent=data.path;$('roomFolderList').hidden=false;
   $('roomBrowseUp').hidden=false;$('roomBrowseUp').disabled=!data.parent;$('roomBrowseUse').hidden=false;
   const list=$('roomFolderList');list.replaceChildren();for(const f of data.folders)list.append(button('▸ '+f.name,()=>roomBrowse(f.path)));
 }catch(e){$('roomWizardError').textContent=e.message;}
}
$('roomBrowse').onclick=()=>roomBrowse('');
$('roomBrowseUp').onclick=()=>{if(folderBrowseData?.parent)roomBrowse(folderBrowseData.parent);};
$('roomBrowseUse').onclick=()=>{if(folderBrowseData){$('roomPath').value=folderBrowseData.path;$('roomProjectName').value=folderBrowseData.path.split('/').filter(Boolean).at(-1)||'Project';$('roomFolderList').hidden=true;}};
$('roomForm').onsubmit=async(e)=>{
 e.preventDefault();const submit=$('roomSubmit');if(submit.disabled)return;submit.disabled=true;$('roomWizardError').textContent='';
 const mode=wizardMode,wid=wizardWorkspace,worker=Number($('roomWorker').value),projectId=$('roomProject').value,runtime=$('roomAgentRuntime').value,model=$('roomAgentModel').value.trim();
 try{
   await ready();let project=null;
   if(mode==='room'||projectId==='__new'){
    const path=$('roomPath').value.trim();
    if(path){const p=await api('project/validate',{path});project={id:uid(),name:$('roomProjectName').value.trim()||p.name,path:p.path};}
    else if(mode==='agent')throw Error('Choose a project folder first.');
   }
   if(!$('roomWizard').open)return;
   if(mode==='room'){
    const name=$('roomName').value.trim();if(!name)throw Error('Room name is required.');
    const allowed=$('roomPolicy').value==='office'?['claude']:$('roomPolicy').value==='all'?['claude','codex','opencode']:['codex','opencode'];
    const w=normalize({...fresh(name,allowed),repositories:project?[project]:[],activeRepo:project?.id||null});
    if(!commit({...state,spaces:[...state.spaces,w]}))throw Error('Room was not saved');
    await ready();$('roomWizard').close();drawDeck();await refreshDeck(true);return;
   }
   const w=state.spaces.find(x=>x.id===wid&&!x.archived);if(!w?.workers[worker]?.enabled)throw Error('Worker is unavailable');
   if(project){project=w.repositories.find(r=>r.path===project.path)||project;if(!w.repositories.some(r=>r.id===project.id)){if(!update(normalize({...w,repositories:[...w.repositories,project]})))throw Error('Project was not saved');await ready();}}
   else project=w.repositories.find(r=>r.id===projectId);
   if(!project)throw Error('Project not found');
   const a=w.workers[worker],title=$('roomConversation').value.trim()||(a.name+' · '+project.name+' · '+new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})).slice(0,100);
   const created=await api('session',{action:'new',workspace:wid,repo:project.id,worker,title,runtime,model});
   $('roomWizard').close();await refreshDeck(true);await openDeckConversation(wid,project.id,worker,created.address,'launched');
 }catch(error){$('roomWizardError').textContent=error.message+(mode==='agent'?' — if launch was uncertain, inspect existing sessions before retrying.':'');}
 finally{submit.disabled=false;}
};
let handoverState=null;
function handoverControls(){
 const hs=handoverState;
 $('previewHandover').disabled=!hs||hs.busy||!!hs.ticket||!$('handoverRuntime').value;
 $('confirmHandover').disabled=!hs?.ticket||hs.busy;
 $('handoverRuntime').disabled=!!hs?.ticket||!!hs?.busy;
 $('handoverModel').disabled=!!hs?.ticket||!!hs?.busy;
 $('cancelHandover').disabled=!!hs?.canceling;
}
async function openHandover(w,m,rows){
 if($('handoverDialog').open)return;
 handoverState={scope:{workspace:w.id,repo:m.repo,id:m.id,source:m.address,epoch:m.epoch},busy:true};
 $('handoverSource').textContent=w.name+' · '+m.title+' · '+(runtimes[m.runtime]||m.runtime||'Current Captain')+' · epoch '+m.epoch;
 $('handoverSummary').textContent='Checking runtime eligibility…';$('handoverError').textContent='';
 $('handoverContext').hidden=true;$('handoverContext').open=false;$('handoverSnapshot').textContent='';
 $('handoverRuntime').replaceChildren();$('handoverDialog').showModal();handoverControls();
 try{
  await refreshRuntimeCatalog();
  const eligible=handoverEligible(w,runtimeInfo);
  $('handoverRuntime').replaceChildren(...eligible.map(r=>new Option(runtimes[r.id]||r.id,r.id)));
  const preferred=eligible.find(r=>r.id!==m.runtime)||eligible[0];
  $('handoverRuntime').value=preferred?.id||'';
  $('handoverModel').value=preferred?defaultModel(w,w.workers[0],preferred.id)||'':'';
  const children=rows.filter(x=>x.parent===m.id);
  $('handoverSummary').textContent=eligible.length
   ? children.filter(x=>['running','dispatching'].includes(x.status)).length+' active workers · '+children.filter(x=>x.status==='approval').length+' pending worker approvals. Preview checks the mission state. Confirming may incur provider usage.'
   : 'No eligible Captain runtime in this workspace. Check Runtime Settings and enable execution.';
 }catch(e){$('handoverError').textContent=e.message;}
 finally{if(handoverState){handoverState.busy=false;handoverControls();}}
}
$('handoverRuntime').onchange=()=>{const w=state.spaces.find(w=>w.id===handoverState?.scope.workspace);if(w)$('handoverModel').value=defaultModel(w,w.workers[0],$('handoverRuntime').value)||'';};
$('previewHandover').onclick=async()=>{
 const hs=handoverState;if(!hs||hs.busy||hs.ticket)return;hs.busy=true;handoverControls();$('handoverError').textContent='';
 try{await ready();const target={runtime:$('handoverRuntime').value,model:$('handoverModel').value.trim()};
  const res=await api('missions',handoverPayload(hs.scope,target,'handover_preview'));
  hs.target={runtime:res.runtime,model:res.model};hs.ticket=res.ticket;
  $('handoverSnapshot').textContent=JSON.stringify(res.context,null,2);$('handoverContext').hidden=false;
  $('handoverSummary').textContent='Preview ready. Review the snapshot and confirm within five minutes. Old authority is fenced only when confirmation starts; workers continue. Changes may require a new preview.';
 }catch(e){$('handoverError').textContent=e.message;}
 finally{hs.busy=false;handoverControls();}
};
$('confirmHandover').onclick=async()=>{
 const hs=handoverState;if(!hs?.ticket||hs.busy)return;
 hs.busy=true;handoverControls();$('handoverError').textContent='';$('handoverSummary').textContent='Preparing target Captain. Waiting for acknowledgement and atomic authority transfer…';
 try{
  const result=await api('missions',handoverPayload(hs.scope,hs.target,'handover_confirm',hs.ticket));
  if(result.status==='committed'&&result.address){
   if(handoverState!==hs){await renderMissions();return;}
   handoverState=null;$('handoverDialog').close();notice('Captain handover completed · epoch '+result.epoch);
   await renderMissions();
   if(ws()?.id===hs.scope.workspace){history.pushState(null,'','#/world');navigate();await openDeckConversation(hs.scope.workspace,hs.scope.repo,0,result.address,'launched');}
  }else if(handoverState===hs){$('handoverError').textContent='Transfer '+result.status+'. Refresh mission state before retrying.';}
 }catch(e){if(handoverState===hs)$('handoverError').textContent=e.message+' — check transfer history before retrying.';}
 finally{hs.busy=false;handoverControls();await renderMissions();}
};
async function cancelHandover(){
 const hs=handoverState;if(!hs||hs.canceling)return;
 // A preview in flight may create a ticket, so wait for the response before closing.
 if(hs.busy&&!hs.ticket)return;
 hs.canceling=true;handoverControls();
 try{if(hs.ticket){
  const res=await api('missions',handoverPayload(hs.scope,hs.target,'handover_cancel',hs.ticket));
  if(res.status!=='canceled'&&res.status!=='failed'&&res.status!=='interrupted'){ $('handoverError').textContent='Transfer '+res.status+'. Check mission history.';return;}
 }
 handoverState=null;$('handoverDialog').close();await renderMissions();
 }catch(e){$('handoverError').textContent=e.message;}
 finally{hs.canceling=false;handoverControls();}
}
$('cancelHandover').onclick=cancelHandover;$('handoverClose').onclick=cancelHandover;
$('handoverDialog').oncancel=e=>{e.preventDefault();cancelHandover();};
let missionGeneration=0,missionFormWorkspace=null;
async function renderMissions(){
 const w=ws();const area=$('missionList');const generation=++missionGeneration;
 $('missionPolicy').textContent=w?.autoDispatch?'Automated dispatch enabled for this workspace · routine worker launches may be queued automatically; explicit decisions remain manual.':'Manual dispatch approval enabled · approve managed worker assignments before launch.';
 $('missionProject').value=repo()?.name||'Select a repository';$('missionHint').textContent=w?.persistHistory?'Missions are saved locally.':'Enable history persistence in workspace settings to save missions.';$('createMission').disabled=!repo()||!w?.persistHistory||!w?.workers.some(a=>a.enabled);
 const priorWorker=missionFormWorkspace===w?.id?$('missionWorker').value:String(selected);missionFormWorkspace=w?.id;
 updateOptions($('missionWorker'),(w?.workers||[]).flatMap((a,i)=>a.enabled?[new Option(a.name+' — '+a.role,i)]:[]),priorWorker);
 if(!w){area.textContent='Select a workspace';return;}
 try{await ready();const rows=await api('missions?workspace='+encodeURIComponent(w.id));if(generation!==missionGeneration||w.id!==ws()?.id)return;
   area.replaceChildren();const columns=[['Queued',['queued','blocked','approval']],['Dispatched',['sent','uncertain','dispatching','coordinating','waiting','reviewing','running','needs_input','review']],['Closed',['completed','canceled','failed']]].map(([title,statuses])=>{const lane=el('section',undefined,'mission-lane');lane.append(el('h3',title+' · '+rows.filter(m=>statuses.includes(m.status)).length));area.append(lane);return {lane,statuses};});
   for(const m of rows){
     const card=el('article',undefined,'ws-card');card.append(el('h3',m.title),el('span',m.status,'tag'),el('p',w.workers[m.worker]?.name+' · '+(w.repositories.find(r=>r.id===m.repo)?.name||'Removed repository'),'muted'),el('p',m.prompt),el('p',m.note,'muted'));
     const act=async(action)=>{if(action==='dispatch'&&!confirm('Send this mission to its bound live agent?'))return;
       try{await ready();await api('missions',{action,id:m.id,workspace:w.id,repo:m.repo,
         epoch:m.parent?rows.find(root=>root.id===m.parent)?.epoch:m.epoch,decision:m.decisions?.find(d=>d.status==='pending')?.id});await renderMissions();refreshGameMissionCount();}catch(e){notice(e.message);await renderMissions();refreshGameMissionCount();}};
     if(m.status==='approval'){
      const decision=m.decisions?.find(d=>d.status==='pending');
      if(decision?.action==='worker_launch'){
       const scope=JSON.parse(decision.scope);
       card.append(el('p','Worker can write to this checkout. Git metadata is protected.','muted'));
       card.append(el('p','Attempt '+scope.attempt+' · '+scope.directory),el('p','Acceptance criteria · '+m.criteria));
      }
      card.append(button('Approve',()=>act('approve')),button('Deny',()=>act('deny'),'danger'));
     }
     if(m.status==='uncertain'&&m.kind==='request')card.append(button('Reconcile',()=>{
      if(confirm('Have you inspected the mission and confirmed delivery? Continue by sending new instructions in Dialogue.'))act('reconcile');
     }));
     for(const decision of m.decisions||[]){
      if(decision.status!=='pending')card.append(el('p',decision.action+' · '+(decision.status==='auto_approve'?'Automatically approved (workspace policy)':decision.status==='auto_revoked'?'Automatic approval revoked':decision.status),'muted'));
     }
     const root=m.parent?rows.find(x=>x.id===m.parent):m;
     if(root?.kind==='request'){
      card.append(el('p','Active Captain · '+(runtimes[root.runtime]||root.runtime||'Unknown runtime')+' · epoch '+root.epoch,'muted'));
      if(!m.parent){
       for(const t of m.transfers||[])card.append(el('p','Handover · '+(runtimes[t.runtime]||t.runtime)+' · '+t.status+' · epoch '+t.epoch,'muted'));
       if(['coordinating','waiting','reviewing','needs_input','approval'].includes(m.status)){
        const preparing=m.transfers?.find(t=>t.status==='preparing');
        const b=button('Handover Captain',()=>openHandover(w,m,rows));b.disabled=!!preparing;card.append(b);
        if(preparing)card.append(el('p','Handover in progress','muted'));
        for(const t of (m.transfers||[]).filter(t=>['pending','preparing'].includes(t.status))){
         card.append(button('Cancel transfer '+t.id.slice(0,8),async()=>{
          if(!confirm('Cancel this transfer?'))return;
          try{await ready();const r=await api('missions',{action:'handover_cancel',workspace:w.id,repo:m.repo,id:m.id,source:t.source,epoch:t.epoch,runtime:t.runtime,model:t.model,ticket:t.id});notice('Transfer '+r.status);await renderMissions();}catch(e){notice(e.message);}
         },'danger'));
        }
       }
      }
     }
     if(m.parent)card.append(el('p','Captain request · '+m.parent.slice(0,8)+(m.address?' · '+m.address:''),'muted'));
     if(m.events?.length)card.append(el('p',m.events.map(e=>e.status).join(' → '),'muted'));
     if(m.kind&&!['completed','failed','canceled'].includes(m.status))card.append(button('Cancel',()=>act('cancel'),'danger'));
     if(!m.kind&&m.status==='queued')card.append(button('Dispatch',()=>act('dispatch')),button('Cancel',()=>act('cancel'),'danger'));
     if(!m.kind&&['sent','uncertain','dispatching'].includes(m.status))card.append(button('Mark complete',()=>act('complete')));
     card.classList.add('mission-card');(columns.find(x=>x.statuses.includes(m.status))||columns[2]).lane.append(card);
   }
 }catch(e){if(generation===missionGeneration)area.textContent=e.message;}
}
$('refreshMissions').onclick=renderMissions;
$('createMission').onclick=async()=>{
 if($('createMission').disabled)return;
 const w=ws()?.id,r=repo()?.id;const request=ctx('create',{worker:Number($('missionWorker').value),title:$('missionTitle').value,prompt:$('missionPrompt').value});
 if(!request.title.trim()||!request.prompt.trim()){notice('Enter a mission name and instruction.');return;}
 $('createMission').disabled=true;
 try{await ready();await api('missions',request);if(w===ws()?.id&&r===repo()?.id){$('missionTitle').value=$('missionPrompt').value='';}await renderMissions();}
 catch(e){notice(e.message);await renderMissions();}
};
let gitGeneration=0,gitResult=null;
function clearGit(){gitGeneration++;gitResult=null;$('gitWorktree').replaceChildren();$('gitFiles').replaceChildren();$('gitDiff').replaceChildren();$('gitFileTitle').textContent='Select a changed file';$('useWorktree').disabled=true;$('newWorktree').disabled=true;$('gitInfo').textContent='Select Read Git status to inspect repository.';}
async function loadGit(worktree=null,file=null){
 const gen=++gitGeneration,w=ws()?.id,r=repo()?.id;$('gitInfo').textContent='Reading Git…';$('newWorktree').disabled=true;$('useWorktree').disabled=true;
 try{await ready();if(!w||!r)throw Error('Select a workspace and repository.');const g=await api('git',{action:'inspect',workspace:w,repo:r,worktree,file});if(gen!==gitGeneration||w!==ws()?.id||r!==repo()?.id)return;gitResult=g;
 $('gitInfo').textContent=(g.branch||'Detached HEAD')+' · '+g.total+' changed files · '+g.selected+(g.total>500?' · first 500 shown':'');
 updateOptions($('gitWorktree'),g.worktrees.filter(t=>!t.bare&&!t.prunable).map(t=>new Option((t.branch||'Detached')+' — '+t.path,t.path)),g.selected);
 $('useWorktree').disabled=false;$('newWorktree').disabled=false;
 const list=$('gitFiles');list.replaceChildren();if(!g.files.length)list.append(el('p','Working tree clean.','muted'));
 for(const f of g.files){const b=button(f.code+'  '+f.path,()=>loadGit(g.selected,f.path),'git-file');b.classList.toggle('active',f.path===file);list.append(b);}
 $('gitDiff').replaceChildren();$('gitFileTitle').textContent=file||'Select a changed file';
 if(g.diff){for(const [name,value] of Object.entries(g.diff)){if(name==='truncated'||!value)continue;const pre=el('pre',undefined,'git-patch');for(const line of value.split('\n')){const row=el('span',line+'\n',line.startsWith('+')?'diff-add':line.startsWith('-')?'diff-del':line.startsWith('@@')?'diff-hunk':'');pre.append(row);} $('gitDiff').append(el('h4',name),pre);}if(g.diff.truncated)$('gitDiff').append(el('p','Preview truncated.','muted'));}
 }catch(e){if(gen===gitGeneration){clearGit();$('gitInfo').textContent=e.message;}}
}
$('refreshGit').onclick=()=>loadGit(gitResult?.selected);
$('gitWorktree').onchange=e=>loadGit(e.target.value);
$('newWorktree').onclick=async()=>{if(!gitResult||$('newWorktree').disabled)return;const branch=prompt('New branch name (from configured project HEAD):','opw/');if(!branch?.trim()||!confirm('Create a new Git worktree and branch '+branch+'? The current checkout will not be switched.'))return;const w=ws()?.id,r=repo()?.id;$('newWorktree').disabled=true;try{await ready();const result=await api('git',{action:'create',workspace:w,repo:r,branch:branch.trim()});if(w===ws()?.id&&r===repo()?.id)await loadGit(result.path);else notice('Worktree created: '+result.path);}catch(e){notice(e.message);if(w===ws()?.id&&r===repo()?.id)$('newWorktree').disabled=false;}};
$('useWorktree').onclick=()=>{if(!gitResult||!ws())return;const w=ws(),p=gitResult.selected,existing=w.repositories.find(r=>r.path===p),r=existing||{id:uid(),name:(gitResult.branch||'Worktree')+' · '+p.split('/').at(-1),path:p};if(update(normalize({...w,repositories:existing?w.repositories:[...w.repositories,r],activeRepo:r.id}))){clearGit();render();restoreDraft();loadGit();}};
const monitoring=setupMonitoring({api,ws,ready,notice});
async function renderHealth(){monitoring.refresh();try{const h=await api('health');$('healthInfo').textContent='Herdr Core: '+(h.hc?'detected':'not installed / PATH missing')+' · Agent execution: '+(h.execution?'enabled':'disabled')+' · '+h.version;}catch(e){$('healthInfo').textContent=e.message;}}
$('refreshHealth').onclick=renderHealth;
$('workspace').addEventListener('change',()=>{if(route==='missions')renderMissions();if(route==='observatory')renderHealth();if(route==='shipyard'){clearGit();loadGit();}});
$('repository').addEventListener('change',()=>{if(route==='missions')renderMissions();if(route==='shipyard'){clearGit();loadGit();};});
let activityCache={snapshot:null,workspace:null,values:[]};
function currentActivity(i){
 const wid=ws()?.id;
 if(activityCache.snapshot!==deckSnapshot||activityCache.workspace!==wid){
  const rows=deckSnapshot.rooms[wid]||[],unknown=!deckLoaded||!!deckSnapshot.warning;
  activityCache={snapshot:deckSnapshot,workspace:wid,values:Array.from({length:10},(_,j)=>crewActivity(rows,j,unknown))};
 }
 return activityCache.values[i];
}
function openAttention(){renderActivity();if(!$('attentionDialog').open)$('attentionDialog').showModal();}
$('attentionButton').onclick=openAttention;$('gameAttention').onclick=openAttention;
function renderActivity(){
 const w=ws(),all=deckSnapshot.rooms[w?.id]||[],blocked=needsAttention(deckSnapshot.rooms).filter(c=>state.spaces.some(w=>w.id===c.workspace&&!w.archived&&w.workers[c.worker]&&w.repositories.some(r=>r.id===c.repo))),unknown=!deckLoaded||!!deckSnapshot.warning;
 const crew=w?.workers.map((worker,i)=>worker.enabled?currentActivity(i).status:null).filter(Boolean)||[];
 const counts={working:crew.filter(s=>s==='working').length,blocked:crew.filter(s=>s==='blocked').length,idle:crew.filter(s=>s==='idle'||s==='unassigned').length,done:crew.filter(s=>s==='done').length};
 const bar=$('worldActivity');const summary=JSON.stringify([unknown,counts,w?.id,deckSnapshot.warning]);
 if(bar.dataset.summary!==summary){bar.dataset.summary=summary;bar.replaceChildren();if(unknown)bar.textContent=deckSnapshot.warning||'Checking live crew status…';else for(const [key,label] of [['working','Working'],['blocked','Needs you'],['idle','Idle'],['done','Done']]){const chip=button(counts[key]+' '+label,()=>{const selectedZone=worldView.focusZone(key);for(const b of bar.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.zone===selectedZone));if(key==='blocked'&&counts.blocked>0)openAttention();},'world-chip');chip.dataset.zone=key;chip.setAttribute('aria-pressed',String(worldView.focusedZone===key));bar.append(chip);}if(!unknown)bar.append(button('Reset camera',()=>{worldView.resetCamera();for(const b of bar.querySelectorAll('[data-zone]'))b.setAttribute('aria-pressed','false');},'world-chip'));}
 $('attentionButton').textContent=unknown?'Captain’s Call · ?':'Captain’s Call · '+blocked.length;
 $('attentionButton').classList.toggle('urgent',!unknown&&blocked.length>0);$('gameAttention').textContent=$('attentionButton').textContent;$('gameAttention').classList.toggle('urgent',!unknown&&blocked.length>0);
 for(const b of $('roster').querySelectorAll('[data-worker]')){
  const info=currentActivity(Number(b.dataset.worker)),s=b.querySelector('.roster-status');
  if(s){s.textContent=(info.status==='working'?signatures[Number(b.dataset.worker)]:(activityLabels[info.status]||'Unknown'))+(info.count>1?' · '+info.count+' sessions':'');s.dataset.status=info.status;}
 }
 const area=$('attentionList'),sig=JSON.stringify([unknown,blocked.map(c=>[c.address,c.workspace,c.repo,c.worker,c.runtime,c.title]),state.spaces.map(w=>[w.id,w.name,w.repositories.map(r=>[r.id,r.name]),w.workers.map(a=>[a.name,a.enabled])])]);
 if(area.dataset.signature===sig)return;area.dataset.signature=sig;area.replaceChildren();
 if(unknown){area.append(el('p','Live status unavailable. Refresh before making a decision.','muted'));return;}
 if(!blocked.length){area.append(el('p','No crew members are waiting for your response.','muted'));return;}
 for(const c of blocked){
  const w=state.spaces.find(w=>w.id===c.workspace),a=w?.workers[c.worker],r=w?.repositories.find(r=>r.id===c.repo);if(!w||!a||!r)continue;
  const card=button('',()=>{if(!a.enabled){if(!confirm('Re-enable '+a.name+' to review this blocked conversation?'))return;if(!update({...w,workers:w.workers.map((worker,i)=>i===c.worker?{...worker,enabled:true}:worker)}))return;}if($('attentionDialog').open)$('attentionDialog').close();if(!['world','deck'].includes(route)){history.replaceState(null,'','#/world');navigate();}openDeckConversation(w.id,r.id,c.worker,c.address,c.status);},'attention-card');
  const icon=el('canvas');icon.width=36;icon.height=44;sprite(icon.getContext('2d'),c.worker,2,5,2);
  const title=el('div');title.append(el('strong',a.name+' · '+a.role),el('small',w.name+' / '+r.name),el('small',(runtimes[c.runtime]||'Unknown AI')+' · '+c.address+' · '+c.title));
  card.append(icon,title,el('span',a.enabled?'Review →':'Enable & review','review'));area.append(card);
 }
}
function selectWorldCrew(i){
 const info=currentActivity(i),c=info.record;
 if(c&&['blocked','working','done','idle'].includes(c.status)){openDeckConversation(c.workspace,c.repo,i,c.address,c.status);return;}
 choose(i);
}
const worldView=createWorld($('world'),selectWorldCrew,()=>ws()?.workers||[],()=>selected,i=>currentActivity(i),name=>{$('shipName').textContent=name;},openAttention);
setInterval(()=>$('clock').textContent=new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}),1000);
refreshRuntimeCatalog().then(()=>{if(route==='runtimes')renderRuntimes();if(route==='setup')renderOnboarding();renderDialogueControls();}).catch(()=>{$('status').textContent='Runtime detection unavailable';});
if(!storageFailed)commit(state);if(firstLaunch&&!location.hash)history.replaceState(null,'','#/setup');navigate();spritesReady.then(()=>{$('attentionList').dataset.signature='';render();});

let previewScope=null,previewText='',previewSource=false,previewGeneration=0;
function renderFileLinks(node,value,scope){
 const re=/(?:`([^`\n]+)`|\[([^\]\n]+)\]\(([^)\n]+)\)|([\w./-]+\.(?:md|txt|go|py|js|ts|tsx|jsx|css|html|json|yaml|yml|sql|rs|java|php|sh|toml)\b))/gi;
 let last=0;for(const match of value.matchAll(re)){node.append(document.createTextNode(value.slice(last,match.index)));const path=match[3]||match[1]||match[4];if(/^[\w./-]+\.[a-z0-9]+$/i.test(path)&&!path.startsWith('/')&&scope.repo){const link=button(match[2]||path,()=>openFile(scope,path),'file-link');node.append(link);}else node.append(document.createTextNode(match[0]));last=match.index+match[0].length;}node.append(document.createTextNode(value.slice(last)));
}
async function openFile(scope,path){previewScope={...scope,file:path};previewSource=false;if(!$('filePreview').open)$('filePreview').showModal();await refreshPreview();}
async function refreshPreview(){const generation=++previewGeneration;previewText='';$('previewTitle').textContent=previewScope.file.split('/').at(-1);$('previewPath').textContent=previewScope.file;$('previewContent').textContent='Loading…';try{const data=await api('project/file',previewScope);if(generation!==previewGeneration)return;previewText=data.content;$('previewPath').textContent=data.path;drawPreview();}catch(e){if(generation===previewGeneration)$('previewContent').textContent=e.message;}}
function drawPreview(){const area=$('previewContent');area.replaceChildren();if(previewSource||!previewScope.file.endsWith('.md')){area.append(el('pre',previewText));return;}for(const line of previewText.split('\n')){const heading=line.match(/^(#{1,6}) (.*)$/);const item=el(heading?'h'+heading[1].length:'div');item.textContent=heading?heading[2]:line.replace(/^[-*] /,'• ');area.append(item);}}
$('previewRefresh').onclick=refreshPreview;$('previewToggle').onclick=()=>{previewSource=!previewSource;drawPreview();};$('previewCopy').onclick=()=>navigator.clipboard.writeText(previewText).catch(()=>notice('Clipboard unavailable'));
