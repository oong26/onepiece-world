// Presentation only: no agent execution or approval decisions are made here.
export function oceanSparkles(c,map,t){
 c.save();c.globalAlpha=.36;c.fillStyle='#bcebf2';
 for(let i=0;i<32;i++){const x=(i*137+t*.018)%map.width,y=12+(i*79)%(map.height-24);if(x>map.width*.12&&x<map.width*.88&&y>map.height*.10&&y<map.height*.90)continue;const w=5+i%9;c.fillRect(Math.round(x),y,w,1);c.fillRect(Math.round(x+3),y+2,w*.5,1);}
 c.restore();
}
export function doneOverflow(states,enabled,capacity=10){return Math.max(0,states.filter((s,i)=>enabled[i]&&s==='done').length-capacity);}
export function createCrewPopover(canvas,getWorkers,getActivity,onSelect,onAttention){
 const panel=document.createElement('section');panel.className='world-crew-popover';panel.hidden=true;panel.setAttribute('aria-label','Crew details');canvas.parentElement.append(panel);let current=-1;
 const node=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;};
 function close(){current=-1;panel.hidden=true;}
 function show(i){const w=getWorkers()[i];if(!w?.enabled)return close();current=i;const a=getActivity(i)||{},r=a.record||{};panel.replaceChildren();const heading=node('strong',w.name+' · '+w.role);const dismiss=node('button','×');dismiss.type='button';dismiss.setAttribute('aria-label','Close crew details');dismiss.onclick=close;const header=node('header','');header.append(heading,dismiss);panel.append(header,node('p',a.status==='blocked'?'Needs your confirmation':a.status||'Unknown'),node('p',r.title||'No active task'),node('small',r.created?'Started '+new Date(r.created).toLocaleString():''),node('small',a.count?`${a.count} conversation(s)`:'No conversation'));const actions=node('div','');actions.className='world-popover-actions';const inspect=node('button','Open dialogue / inspect');inspect.type='button';inspect.onclick=()=>{close();onSelect(i);};actions.append(inspect);if(a.status==='blocked'||a.status==='needs_confirmation'){const review=node('button','Review approval');review.type='button';review.onclick=()=>{close();onAttention();};actions.append(review);}panel.append(actions);panel.hidden=false;}
 canvas.addEventListener('keydown',e=>{if(e.key==='Escape')close();});panel.addEventListener('keydown',e=>{if(e.key==='Escape'){close();canvas.focus();}});window.addEventListener('hashchange',close);return {show,close,get current(){return current;}};
}
