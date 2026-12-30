import {signatures,drawSignature,drawOwner} from './signatures.js';
import {makeNavigation} from './navigation.js';
import {activityLabels} from './activity.js';
import {defaultMap,validateMap,walkable,drawOcean,drawShip} from './ship.js';
const colors=[['#e13b32','#315a9c','#181c22'],['#f4f1d6','#315b43','#56a64e'],['#f3b74e','#3979aa','#ef8737'],['#d6ad61','#6e5332','#33251e'],['#243347','#26354a','#f4d15d'],['#ef829e','#864a35','#86583b'],['#7455a4','#282f49','#22202c'],['#c73c39','#376ba0','#55b9d7'],['#242431','#22232d','#17171d'],['#e9a64c','#6e3d43','#233d60']];
function fallbackSprite(c,i,x,y,s=2,step=0){const [shirt,pants,hair]=colors[i%10];const r=(a,b,w,h,k)=>{c.fillStyle=k;c.fillRect(Math.round(x+a*s),Math.round(y+b*s),w*s,h*s)};r(2,17,12,3,'#14252b');r(4,13,3,5+(step?1:0),pants);r(9,13,3,5+(step?0:1),pants);r(3,7,10,7,shirt);r(1,8,2,5,'#d99b69');r(13,8,2,5,'#d99b69');r(4,1,8,7,'#efb783');r(3,0,10,3,hair);r(5,4,1,1,'#20222b');r(10,4,1,1,'#20222b');if(i===0){r(2,0,12,2,'#e3bc64');r(4,-2,8,3,'#e3bc64');r(4,0,8,1,'#b83832')}if(i===5){r(2,-1,12,4,'#e98da7');r(7,0,2,2,'#fff3e0')}if(i===8){r(2,-2,12,5,'#20212b');r(4,3,8,5,'#f5ebcf')}if(i===9)r(3,1,10,7,'#69b6cc');}
const crewAtlas = new Image();
export const spritesReady = new Promise(resolve => { crewAtlas.onload = resolve; crewAtlas.onerror = resolve; });
crewAtlas.src = new URL('../assets/mugiwara.png', import.meta.url).href;
export function sprite(c,i,x,y,s=2,step=0){
  if(i<0 || !crewAtlas.complete || !crewAtlas.naturalWidth){fallbackSprite(c,i<0?3:i,x,y,s,step);return;}
  c.imageSmoothingEnabled=false;
  c.drawImage(crewAtlas,(step?1:0)*32,(i%10)*32,32,32,Math.round(x-8*s),Math.round(y-10*s),32*s,32*s);
}
export function createWorld(canvas,onSelect,getWorkers,getSelected,getActivity,onMapReady=()=>{},onAttention=()=>{}){
 const c=canvas.getContext('2d');c.imageSmoothingEnabled=false;
 let map=defaultMap,asset=null,nav=makeNavigation(map),positions=nav.homes.map(p=>({...p,route:[]})),player={...map.spawn},targetSignature='';
 const keys=new Set(),rect=(x,y,w,h,color)=>{c.fillStyle=color;c.fillRect(Math.round(x),Math.round(y),w,h)};
 const label=(text,x,y,color='#fff1c8')=>{c.font='bold 12px monospace';c.textAlign='center';const w=Math.min(190,c.measureText(text).width+10);rect(x-w/2,y-12,w,16,'#15262e');c.fillStyle=color;c.fillText(text,x,y,w-5);};
 function useMap(next,image){map=next;asset=image;canvas.width=map.width;canvas.height=map.height;c.imageSmoothingEnabled=false;nav=makeNavigation(map);positions=nav.homes.map(p=>({...p,route:[]}));targetSignature='';player={...map.spawn};onMapReady(map.name||'Custom ship');}
 // Optional local artwork supplied by the user; default remains available if malformed.
 fetch(new URL('../assets/world-map.json',import.meta.url)).then(r=>{if(!r.ok)throw Error('Map config unavailable');return r.json()}).then(async cfg=>{
   if(!cfg.image)return;
   if(!/^[a-zA-Z0-9][a-zA-Z0-9_.-]*\.(png|webp)$/i.test(cfg.image))throw Error('Use an image filename in web/assets.');
   const next=validateMap(cfg.layout||defaultMap);const img=new Image();
   await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=reject;img.src=new URL('../assets/'+cfg.image,import.meta.url).href;});
   if(Math.abs(img.width/img.height-next.width/next.height)>0.025)throw Error('Ship image aspect ratio must match layout.');
   useMap(next,img);
 }).catch(e=>{console.warn('Using original ship:',e);});
 let previous=0;
 function draw(t){
  const dt=Math.min(40,t-previous||16);previous=t;
  if(!canvas.closest('[hidden]')){
   if(asset)c.drawImage(asset,0,0,map.width,map.height);else {drawOcean(c,t);drawShip(c,map);}
   const workers=getWorkers(),states=positions.map((_,i)=>getActivity(i)?.status||'unknown'),enabled=positions.map((_,i)=>!!workers[i]?.enabled);
   const sig=JSON.stringify([states,enabled]);
   if(sig!==targetSignature){
    targetSignature=sig;
    const targets=nav.targets(states,enabled);
    positions.forEach((p,i)=>{p.route=enabled[i]?nav.path(p,targets[i]):[];});
   }
   // Two destinations sit beside the existing deck tables. No new copyrighted
   // artwork is generated; the original map and user-provided sprites remain.
   if(states.some(s=>s==='blocked'))label('! CAPTAIN’S CALL',nav.zones.blocked.x,nav.zones.blocked.y-44,'#ffc28c');
   if(states.some(s=>['idle','done'].includes(s)))label('CREW LOUNGE',nav.zones.idle.x,nav.zones.idle.y-44,'#a9e9cb');
   const sc=map.spriteScale||2;
   for(let i=0;i<positions.length;i++){
    if(!enabled[i])continue;
    const p=positions[i],goal=p.route[0];
    if(goal){const dx=goal.x-p.x,dy=goal.y-p.y,d=Math.hypot(dx,dy),speed=dt*.085;if(d<=speed){p.x=goal.x;p.y=goal.y;p.route.shift();}else{p.x+=dx/d*speed;p.y+=dy/d*speed;}}
   }
   const statusColors={working:'#ffe18f',blocked:'#ff967b',done:'#98e5ae',idle:'#a6d3dc',unknown:'#b5b8bf',unassigned:'#d0cbb8',closed:'#b5b8bf'};
   // Draw in depth order. The compact original pixel workstation appears only
   // while the agent is at its working position.
   const actors=positions.map((p,i)=>({p,i})).filter(({i})=>enabled[i]).sort((a,b)=>a.p.y-b.p.y);
   for(const {p,i} of actors){
    const status=states[i],moving=p.route.length>0,working=status==='working';
    const x=p.x-8*sc,y=p.y-19*sc,color=statusColors[status]||'#b5b8bf';
    if(i===getSelected())rect(x,p.y-2,16*sc,3,'#ffe19a');
    sprite(c,i,x,y+(moving?Math.floor(t/150)%2:working?Math.floor(t/200)%2:0),sc,moving||working?Math.floor(t/(working?180:130))%2:0);
    if(working&&!moving)drawSignature(c,i,p.x,p.y,t,sc*.8);
    label(workers[i].name,p.x,y-7,color);
    if(status==='working')label(moving?'TO STATION':i===getSelected()?signatures[i]:'WORKING',p.x,y-24,color);
    else if(status==='blocked')label('! NEEDS YOU',p.x,y-24,color);
    else if(status==='done')label('✓ DONE',p.x,y-24,color);
    else if(status==='idle')label('IDLE',p.x,y-24,color);
    else if(status==='unknown')label('?',p.x,y-24,color);
   }
   const dx=Number(keys.has('arrowright')||keys.has('d'))-Number(keys.has('arrowleft')||keys.has('a')),dy=Number(keys.has('arrowdown')||keys.has('s'))-Number(keys.has('arrowup')||keys.has('w'));
   const speed=dt*.13/(dx&&dy?Math.SQRT2:1);
   if(walkable(map,player.x+dx*speed,player.y))player.x+=dx*speed;
   if(walkable(map,player.x,player.y+dy*speed))player.y+=dy*speed;
   drawOwner(c,player.x-8*(map.spriteScale||2),player.y-19*(map.spriteScale||2),map.spriteScale||2,keys.size?Math.floor(t/150)%2:0);label('Shanks · YOU',player.x,player.y-19*(map.spriteScale||2)-7,'#9de6ef');
  }
  requestAnimationFrame(draw);
 }
 canvas.addEventListener('click',e=>{const b=canvas.getBoundingClientRect(),scale=Math.min(b.width/map.width,b.height/map.height),x=(e.clientX-b.left-(b.width-map.width*scale)/2)/scale,y=(e.clientY-b.top-(b.height-map.height*scale)/2)/scale;const sc=map.spriteScale||2;let hit=-1,nearest=Infinity;positions.forEach((p,i)=>{if(!getWorkers()[i]?.enabled)return;const dx=x-p.x,dy=y-p.y+10*sc;if(Math.abs(dx)<15*sc&&Math.abs(dy)<18*sc){const d=dx*dx+dy*dy;if(d<nearest){nearest=d;hit=i;}}});if(hit>=0)onSelect(hit);else if(Math.hypot(x-nav.zones.blocked.x,y-nav.zones.blocked.y)<40)onAttention();});
 window.addEventListener('keydown',e=>{if(e.defaultPrevented||e.target.closest?.('#terminalKeyboard,#liveTerminalPane')||canvas.closest('[hidden]')||/INPUT|TEXTAREA|SELECT|BUTTON/.test(e.target.tagName)||document.querySelector('dialog[open]'))return;if(['a','s','d','w','arrowup','arrowdown','arrowleft','arrowright'].includes(e.key.toLowerCase())){e.preventDefault();keys.add(e.key.toLowerCase());}});
 window.addEventListener('keyup',e=>keys.delete(e.key.toLowerCase()));window.addEventListener('blur',()=>keys.clear());window.addEventListener('hashchange',()=>keys.clear());requestAnimationFrame(draw);
}
