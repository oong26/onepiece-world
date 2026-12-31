import {shipMotion,drawWaterMotion,drawFlag,actorMotion,drawBeacon,advanceRoute} from './world-motion.js';
import {placeLabels} from './labels.js';
import {oceanSparkles,doneOverflow,createCrewPopover} from './world-experience.js';
import {signatures,signatureIcons,drawSignature,drawOwner,drawWorkstation} from './signatures.js';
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
 const popover=createCrewPopover(canvas,getWorkers,getActivity,onSelect,onAttention);canvas.tabIndex=0;
 const c=canvas.getContext('2d');c.imageSmoothingEnabled=false;
 let map=defaultMap,asset=null,nav=makeNavigation(map),positions=nav.homes.map(p=>({...p,route:[]})),player={...map.spawn},targetSignature='';
 const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');let focus=null,zoom=1,panX=0,panY=0,hover=-1;let labels=[]; const keys=new Set(),rect=(x,y,w,h,color)=>{c.fillStyle=color;c.fillRect(Math.round(x),Math.round(y),w,h)};
 const label=(text,x,y,color='#fff1c8',priority=1)=>{c.font='bold 11px monospace';labels.push({text,x,y,color,priority,w:Math.min(190,Math.ceil(c.measureText(text).width)+10)});};
 // Drawn after every actor, limited to what the camera can currently see.
 const flushLabels=()=>{c.font='bold 11px monospace';c.textAlign='center';for(const l of placeLabels(labels,{x:-panX/zoom,y:-panY/zoom,w:map.width/zoom,h:map.height/zoom})){const {x,y,w,h}=l.box;rect(x,y,w,h,'#15262ee8');rect(x,y+h-2,w,2,l.color);c.fillStyle=l.color;c.fillText(l.text,x+w/2,y+11,w-6);}};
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
 let previous=0,bob=0;
 function draw(t){
  if(previous&&t-previous<15){requestAnimationFrame(draw);return;}const dt=Math.min(40,t-previous||16);previous=t;
  if(!canvas.closest('[hidden]')){

   const workers=getWorkers(),states=positions.map((_,i)=>getActivity(i)?.status||'unknown'),enabled=positions.map((_,i)=>!!workers[i]?.enabled);
   const active=states.filter((s,i)=>enabled[i]&&['working','blocked','done'].includes(s)).length;
   const desired=focus?1.35:active>5?.94:1;
   const sign=focus&&map.zoneSigns?.[focus],anchor=sign?{x:(nav.zones[focus].x+sign[0])/2,y:(nav.zones[focus].y+sign[1])/2}:focus&&nav.zones[focus];const fit=(v,size)=>desired>1?Math.min(0,Math.max(size*(1-desired),v)):size*(1-desired)/2;const tx=fit(anchor?map.width/2-anchor.x*desired:map.width*(1-desired)/2,map.width),ty=fit(anchor?map.height/2-anchor.y*desired:map.height*(1-desired)/2,map.height);
   const easing=reduced.matches?1:Math.min(1,dt/180);zoom+=(desired-zoom)*easing;panX+=(tx-panX)*easing;panY+=(ty-panY)*easing;
   c.fillStyle='#216b8b';c.fillRect(0,0,map.width,map.height);c.save();c.translate(panX,panY);c.scale(zoom,zoom);labels=[];bob=reduced.matches?0:shipMotion(t);
   if(asset){if(zoom<1){c.save();c.translate(-panX/zoom,-panY/zoom);c.scale(1/zoom,1/zoom);c.drawImage(asset,0,0,1,asset.height,0,0,map.width,map.height);c.restore();}c.drawImage(asset,0,0,map.width,map.height);if(!reduced.matches)drawWaterMotion(c,map,t);c.translate(0,bob);c.drawImage(asset,0,0,map.width,map.height);if(!reduced.matches){drawFlag(c,asset,map,t);drawWaterMotion(c,map,t);}}else {bob=0;drawOcean(c,reduced.matches?0:t);drawShip(c,map);}
   const sig=JSON.stringify([states,enabled]);
   if(sig!==targetSignature){
    targetSignature=sig;
    const targets=nav.targets(states,enabled);
    positions.forEach((p,i)=>{p.anchor=targets[i];p.patrolAt=t+3000+i*370;p.route=enabled[i]?nav.path(p,targets[i]):[];});
   }
   const sc=map.spriteScale||2;
   for(let i=0;i<positions.length;i++){
    if(!enabled[i])continue;
    const p=positions[i];
    if(!reduced.matches&&!p.route.length&&p.anchor&& !["working","blocked","needs_confirmation","done"].includes(states[i])&&t>p.patrolAt){const options=nav.patrol(p,p.anchor,positions.filter((q,j)=>j!==i&&enabled[j]).flatMap(q=>[q,q.anchor||q,...q.route]));const destination=Math.hypot(p.x-p.anchor.x,p.y-p.anchor.y)>5?p.anchor:options[(Math.floor(t/1000)+i)%options.length];if(destination&&positions.every((q,j)=>j===i||!enabled[j]||Math.hypot(destination.x-q.x,destination.y-q.y)>=24))p.route=nav.path(p,destination);p.patrolAt=t+3500+i*190;}
    if(reduced.matches&&p.route.length){Object.assign(p,p.route.at(-1));p.route=[];}else advanceRoute(p,dt);
   }
   const statusColors={working:'#ffe18f',blocked:'#ff967b',done:'#98e5ae',idle:'#a6d3dc',unknown:'#b5b8bf',unassigned:'#d0cbb8',closed:'#b5b8bf'};
   // Draw in depth order. The compact original pixel workstation appears only
   // while the agent is at its working position.
   const actors=positions.map((p,i)=>({p,i})).filter(({i})=>enabled[i]);actors.push({p:player,i:-1});actors.sort((a,b)=>a.p.y-b.p.y);
   for(const {p,i} of actors){
    if(i===-1){drawOwner(c,p.x-8*sc,p.y-19*sc,sc,!reduced.matches&&keys.size?Math.floor(t/150)%2:0);label('YOU',p.x,p.y-19*sc-4,'#9de6ef',3);continue;}
    const status=states[i]==='needs_confirmation'?'blocked':states[i],moving=p.route.length>0,working=status==='working';
    const x=p.x-8*sc,y=p.y-19*sc,color=statusColors[status]||'#b5b8bf';
    if(i===getSelected())rect(x,p.y-2,16*sc,3,'#ffe19a');
    if(working&&!moving)drawWorkstation(c,i,p.x,p.y,reduced.matches?0:t,sc);
    sprite(c,i,x,y+(reduced.matches?0:actorMotion(status,moving,t,i)),sc,!reduced.matches&&(moving||working)?Math.floor(t/(working?180:130))%2:0);
    
    if(working&&!moving){drawSignature(c,i,p.x,p.y,reduced.matches?400:t,sc*.95);}
    if(status==='blocked'&&!reduced.matches)drawBeacon(c,p.x,p.y,t);
    if(status==='blocked'){c.strokeStyle='#ffce70';c.lineWidth=2;c.beginPath();c.ellipse(p.x,p.y,12+(reduced.matches?0:3*Math.sin(t/220)),6,0,0,Math.PI*2);c.stroke();}
    const group=status==='blocked'||status==='working'||status==='done'?status:'idle';
    const short=workers[i].name.split(' ').at(-1);
    const text=hover===i?workers[i].name+' · '+(working?signatures[i]:activityLabels[status]||status):group==='blocked'?'! '+short+' · CONFIRM':group==='done'?'✓ '+short:group==='working'?signatureIcons[i]+' '+short:short;
    if(!focus||group===focus||hover===i)label(text,p.x,y-4,color,hover===i?9:{blocked:6,working:5,done:4,idle:2}[group]);
    // Thin indeterminate indicator: activity is known, percentage is not.
    if(hover===i&&working){rect(p.x-14,p.y+4,28,3,'#15262e');rect(p.x-14+(reduced.matches?9:(t/40)%19),p.y+4,9,3,color);}
   }
   const count=k=>states.filter((s,i)=>enabled[i]&&(s==='needs_confirmation'?'blocked':['blocked','working','done'].includes(s)?s:'idle')===k).length;
   const overflow=doneOverflow(states,enabled);
   for(const [k,title,color] of [['blocked','! APPROVAL','#ffcf50'],['working','WORKSTATIONS','#ffe18f'],['idle','IDLE LAWN','#c9eef5'],['done','✓ DONE DOCK','#98e5ae']]){const at=map.zoneSigns?.[k];if(at)label(title+' · '+count(k)+(k==='done'&&overflow?' (+'+overflow+' DONE)':''),at[0],at[1],color,8);}
   flushLabels();
   const dx=Number(keys.has('arrowright')||keys.has('d'))-Number(keys.has('arrowleft')||keys.has('a')),dy=Number(keys.has('arrowdown')||keys.has('s'))-Number(keys.has('arrowup')||keys.has('w'));
   const speed=dt*.13/(dx&&dy?Math.SQRT2:1);
   if(walkable(map,player.x+dx*speed,player.y))player.x+=dx*speed;
   if(walkable(map,player.x,player.y+dy*speed))player.y+=dy*speed;
   c.restore();
  }
  requestAnimationFrame(draw);
 }
 canvas.addEventListener('click',e=>{const b=canvas.getBoundingClientRect(),scale=Math.min(b.width/map.width,b.height/map.height),x=((e.clientX-b.left-(b.width-map.width*scale)/2)/scale-panX)/zoom,y=((e.clientY-b.top-(b.height-map.height*scale)/2)/scale-panY)/zoom-bob;const sc=map.spriteScale||2;let hit=-1,nearest=Infinity;positions.forEach((p,i)=>{if(!getWorkers()[i]?.enabled)return;const dx=x-p.x,dy=y-p.y+10*sc;if(Math.abs(dx)<15*sc&&Math.abs(dy)<18*sc){const d=dx*dx+dy*dy;if(d<nearest){nearest=d;hit=i;}}});if(hit>=0)popover.show(hit);else {popover.close();if(Math.hypot(x-nav.zones.blocked.x,y-nav.zones.blocked.y)<40)onAttention();}});
 canvas.addEventListener('mousemove',e=>{const b=canvas.getBoundingClientRect(),scale=Math.min(b.width/map.width,b.height/map.height),x=((e.clientX-b.left-(b.width-map.width*scale)/2)/scale-panX)/zoom,y=((e.clientY-b.top-(b.height-map.height*scale)/2)/scale-panY)/zoom-bob;hover=positions.findIndex((p,i)=>getWorkers()[i]?.enabled&&Math.abs(x-p.x)<18&&Math.abs(y-p.y+15)<25);const w=getWorkers()[hover],a=getActivity(hover);canvas.title=w?`${w.name} · ${w.role} · ${activityLabels[a?.status]||a?.status||''} · ${a?.record?.title||''}`:'';});
 canvas.addEventListener('mouseleave',()=>{hover=-1;canvas.title='';});
 window.addEventListener('keydown',e=>{if(e.defaultPrevented||e.target.closest?.('#terminalKeyboard,#liveTerminalPane,#chatScroll')||canvas.closest('[hidden]')||/INPUT|TEXTAREA|SELECT|BUTTON/.test(e.target.tagName)||document.querySelector('dialog[open]'))return;if(['a','s','d','w','arrowup','arrowdown','arrowleft','arrowright'].includes(e.key.toLowerCase())){e.preventDefault();keys.add(e.key.toLowerCase());}});
 window.addEventListener('keyup',e=>keys.delete(e.key.toLowerCase()));window.addEventListener('blur',()=>keys.clear());window.addEventListener('hashchange',()=>keys.clear());requestAnimationFrame(draw);
 return {focusZone(zone){popover.close();focus=focus===zone?null:zone;return focus;},resetCamera(){focus=null;popover.close();},get focusedZone(){return focus;}};
}
