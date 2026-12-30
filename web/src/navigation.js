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
 const points=[...nodes.values()];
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
 const zones={blocked:custom?{x:362,y:268}:{x:370,y:242},idle:custom?{x:565,y:257}:{x:650,y:242}};
 const candidates=Object.fromEntries(Object.entries(zones).map(([k,v])=>[k,[...points].sort((a,b)=>dist(a,v)-dist(b,v))]));
 function targets(statuses,enabled){
  const result=homes.map(p=>({...p})),occupied=[];
  for(let i=0;i<homes.length;i++)if(enabled[i]&&!['blocked','done','idle'].includes(statuses[i]))occupied.push(result[i]);
  for(const group of ['blocked','idle']){
   for(let i=0;i<homes.length;i++){
    if(!enabled[i]||(group==='blocked'?statuses[i]!=='blocked':!['idle','done'].includes(statuses[i])))continue;
    const p=candidates[group].find(p=>occupied.every(q=>dist(p,q)>=24))||candidates[group].find(p=>occupied.every(q=>dist(p,q)>=12))||homes[i];
    result[i]={...p};occupied.push(p);
   }
  }
  return result;
 }
 return {path,targets,homes,zones};
}
