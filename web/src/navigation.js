import {walkable} from './ship.js';
const STEP=6;
const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
const id=p=>p.x+','+p.y;
export function lineWalkable(map,a,b){
 const n=Math.max(1,Math.ceil(dist(a,b)/3));
 for(let j=0;j<=n;j++){const t=j/n;if(!walkable(map,a.x+(b.x-a.x)*t,a.y+(b.y-a.y)*t))return false;}
 return true;
}
export function makeNavigation(map){
 const nodes=new Map();
 for(let y=STEP;y<map.height;y+=STEP)for(let x=STEP;x<map.width;x+=STEP)if(walkable(map,x,y))nodes.set(id({x,y}),{x,y});
 const seed=[...nodes.values()].sort((a,b)=>dist(a,map.spawn)-dist(b,map.spawn))[0];
 const reachable=new Set(seed?[id(seed)]:[]),queue=seed?[seed]:[];for(let j=0;j<queue.length;j++){const v=queue[j];for(const [dx,dy] of [[STEP,0],[-STEP,0],[0,STEP],[0,-STEP]]){const n=nodes.get(id({x:v.x+dx,y:v.y+dy}));if(n&&!reachable.has(id(n))&&lineWalkable(map,v,n)){reachable.add(id(n));queue.push(n);}}}
 const points=queue;
 const nearest=(p,connect=false)=>{let best=null,d=Infinity;for(const q of points){const n=dist(p,q);if(n<d&&(!connect||lineWalkable(map,p,q))){best=q;d=n;}}return best;};
 function path(a,b){
  if(lineWalkable(map,a,b))return [b];
  const start=nearest(a,true),end=nearest(b,true);if(!start||!end)return [];
  const q=[start],prev=new Map([[id(start),null]]);let found=false;
  for(let i=0;i<q.length;i++){const v=q[i];if(id(v)===id(end)){found=true;break;}
   for(const [dx,dy] of [[STEP,0],[-STEP,0],[0,STEP],[0,-STEP]]){const next=nodes.get(id({x:v.x+dx,y:v.y+dy}));if(next&&!prev.has(id(next))&&lineWalkable(map,v,next)){prev.set(id(next),v);q.push(next);}}
  }
  if(!found)return [];
  const route=[];for(let v=end;v;v=prev.get(id(v)))route.unshift(v);route.push(b);
  // Shortcut only across verified walkable segments.
  const result=[];let current=a;
  for(let j=0;j<route.length;){let end=j;while(end+1<route.length&&lineWalkable(map,current,route[end+1]))end++;result.push(route[end]);current=route[end];j=end+1;}
  return result;
 }
 const sc=map.spriteScale||2;
 const homes=map.stations.map(s=>({x:s.x+8*sc,y:s.y+19*sc}));
 const custom=map.name==='Thousand Sunny';
 const zones=custom?{blocked:{x:240,y:314},working:{x:430,y:230},idle:{x:405,y:342},done:map.upperDock||{x:615,y:250}}:{blocked:{x:190,y:240},working:{x:350,y:170},idle:{x:350,y:300},done:{x:680,y:240}};
 const group=s=>s==='blocked'||s==='needs_confirmation'?'blocked':s==='working'?'working':s==='done'?'done':'idle';
 const candidates=Object.fromEntries(Object.entries(zones).map(([k,v])=>[k,[...points].sort((a,b)=>dist(a,v)-dist(b,v))]));
 // Artwork-authored anchors are used exactly; deck grid points absorb overflow.
 const preferred=Object.fromEntries(Object.entries(map.zoneSlots||{}).map(([k,slots])=>[k,slots.map(([x,y])=>({x,y}))]));
 let reservations=new Map();
 function targets(statuses,enabled){
  const result=homes.map(p=>({...p})),occupied=[],next=new Map();
  const free=(p,gap)=>occupied.every(q=>dist(p,q)>=gap);
  for(const k of ['blocked','working','idle','done']){
   const ids=homes.map((_,i)=>i).filter(i=>enabled[i]&&group(statuses[i])===k);
   // Reservation lock: an agent staying in its zone keeps its slot.
   for(const i of ids){const old=reservations.get(i);if(old?.group===k&&free(old,24)){result[i]={x:old.x,y:old.y};occupied.push(old);next.set(i,old);}}
   for(const i of ids){if(next.has(i))continue;
    const p=(preferred[k]||[]).find(p=>free(p,24))||candidates[k].find(p=>free(p,34))||candidates[k].find(p=>free(p,22));
    if(!p)continue;result[i]={...p};occupied.push(p);next.set(i,{...p,group:k});
   }
  }
  reservations=next;return result;
 }
 function patrol(p,anchor,occupied=[]){return points.filter(q=>dist(q,anchor)>=12&&dist(q,anchor)<=22&&occupied.every(o=>dist(q,o)>=24)&&lineWalkable(map,p,q));}
 return {path,targets,homes,zones,patrol};
}
