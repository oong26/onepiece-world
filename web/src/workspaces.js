const builtinRuntimes = {claude:'Claude Code',codex:'Codex',opencode:'OpenCode'};
export const runtimes = Object.assign(Object.create(null),builtinRuntimes);
export const runtimeId = value => typeof value==='string' && /^[a-z][a-z0-9-]{1,39}$/.test(value) && !['constructor','prototype'].includes(value);
export function updateRuntimeCatalog(items){
 for(const id of Object.keys(runtimes))if(!Object.hasOwn(builtinRuntimes,id))delete runtimes[id];
 for(const item of items||[])if(item.enabled!==false && runtimeId(item.id) && !Object.hasOwn(runtimes,item.id))runtimes[item.id]=item.id;
}
export function rememberRuntimeIds(config){
 for(const w of Array.isArray(config?.spaces)?config.spaces:[])for(const id of Array.isArray(w?.allowed)?w.allowed:[])if(runtimeId(id)&&!Object.hasOwn(runtimes,id))runtimes[id]=id;
}
const names = ['Luffy','Zoro','Nami','Usopp','Sanji','Chopper','Robin','Franky','Brook','Jinbe'];
const roles = ['Captain','Architect','Business Analyst','QA Engineer','Frontend Engineer','Security Engineer','Researcher','Backend Engineer','Technical Writer','DevOps Engineer'];
export const KEY = 'opw-config-v2';
export const uid = () => crypto.randomUUID();
const clean = v => typeof v === 'string' ? v.trim() : '';
export function fresh(name='New workspace',allowed=['codex','opencode'],id=uid()) {
 return {id,name,description:'',icon:'⚓',color:'#d5b779',archived:false,persistHistory:false,autoDispatch:false,allowed:[...allowed],defaultRuntime:allowed[0],defaultModel:'',repositories:[],activeRepo:null,workers:names.map((name,i)=>({name,role:roles[i],instructions:i===0?'Discuss with Owner and plan delegation. Do not modify code.':'Work within assigned role.',runtime:allowed[0],model:'',enabled:true}))};
}
export function defaults(){
 return ['office','freelance','personal'].map((id,i)=>({...fresh(id[0].toUpperCase()+id.slice(1),i===0?Object.keys(builtinRuntimes):['codex','opencode'],id),icon:['🏢','💼','🏠'][i]}));
}
export function normalize(raw) {
 if(!raw || typeof raw!=='object' || !clean(raw.name)) throw Error('Workspace name is required.');
 const id=clean(raw.id)||uid();
 const allowed=[...new Set((Array.isArray(raw.allowed)?raw.allowed:[]).filter(x=>Object.hasOwn(runtimes,x)))];
 if(!allowed.length) throw Error('Choose at least one runtime.');
 const base=fresh(clean(raw.name),allowed,id);
 const repos=Array.isArray(raw.repositories)?raw.repositories:clean(raw.directory)?[{id:uid(),name:clean(raw.directory).split('/').filter(Boolean).at(-1)||'Repository',path:clean(raw.directory)}]:[];
 const repositories=repos.map(r=>({id:clean(r.id)||uid(),name:clean(r.name),path:clean(r.path)}));
 if(repositories.some(r=>!r.name||!r.path)) throw Error('Each repository needs a name and path.');
 if(new Set(repositories.map(r=>r.id)).size!==repositories.length) throw Error('Duplicate repository IDs.');
 if(new Set(repositories.map(r=>r.path)).size!==repositories.length) throw Error('Duplicate repository paths.');
 const defaultRuntime=allowed.includes(raw.defaultRuntime)?raw.defaultRuntime:allowed[0];
 const defaultModel=raw.defaultRuntime===defaultRuntime?clean(raw.defaultModel):'';
 const workers=base.workers.map((b,i)=>{
   const w=raw.workers?.[i]||b; const runtime=allowed.includes(w.runtime)?w.runtime:defaultRuntime;
   return {name:clean(w.name)||b.name,role:clean(w.role)||b.role,instructions:typeof w.instructions==='string'?w.instructions:b.instructions,skill:typeof w.skill==='string'?w.skill:'',runtime,model:runtime===w.runtime?clean(w.model):'',enabled:w.enabled!==false};
 });
 return {...base,description:clean(raw.description),icon:clean(raw.icon).slice(0,12)||'⚓',color:/^#[0-9a-f]{6}$/i.test(raw.color)?raw.color:base.color,archived:raw.archived===true,persistHistory:raw.persistHistory===true,autoDispatch:raw.persistHistory===true&&raw.autoDispatch===true&&!raw.archived,allowed,defaultRuntime,defaultModel,repositories,activeRepo:repositories.some(r=>r.id===raw.activeRepo)?raw.activeRepo:repositories[0]?.id??null,workers};
}
export function load(storage) {
 const saved=storage.getItem(KEY); const legacy=storage.getItem('opw-config');
 let source;
 try {source=saved!==null?JSON.parse(saved):legacy!==null?{spaces:JSON.parse(legacy)}:{spaces:defaults()};} catch {throw Error('Stored configuration is invalid. Original data was not overwritten.');}
 if(!Array.isArray(source.spaces)) throw Error('Stored workspace list is invalid.');
 rememberRuntimeIds(source);
 const spaces=source.spaces.map(normalize);
 if(new Set(spaces.map(w=>w.id)).size!==spaces.length) throw Error('Duplicate workspace IDs.');
 const active=spaces.filter(w=>!w.archived);
 const defaultId=active.some(w=>w.id===source.defaultId)?source.defaultId:active[0]?.id??null;
 return {spaces,defaultId,startupDefault:source.startupDefault===true,currentId:source.startupDefault===true?defaultId:active.some(w=>w.id===source.currentId)?source.currentId:defaultId};
}
export function save(storage,state){storage.setItem(KEY,JSON.stringify(state));}
export function duplicate(w,name=w.name+' copy'){
 const repositories=w.repositories.map(r=>({...r,id:uid()}));
 return normalize({...structuredClone(w),id:uid(),name,archived:false,autoDispatch:false,repositories,activeRepo:repositories[w.repositories.findIndex(r=>r.id===w.activeRepo)]?.id});
}
export function selectActive(state,id){return state.spaces.find(w=>w.id===id&&!w.archived)||state.spaces.find(w=>!w.archived)||null;}
export function resolveRepository(w){return w?.repositories.find(r=>r.id===w.activeRepo)||null;}
export function historyKey(w,repo,i){return JSON.stringify([w.id,repo?.id??null,i]);}
export function exportConfig(state){return {version:2,spaces:state.spaces.map(w=>({...structuredClone(w)}))};}
export function importConfig(raw){
 if(raw?.version!==2||!Array.isArray(raw.spaces)||raw.spaces.length===0) throw Error('Invalid workspace export.');
 return raw.spaces.map(w=>{const original=normalize(w);return {...duplicate(original,original.name),archived:original.archived};});
}
