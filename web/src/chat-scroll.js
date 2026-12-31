// Keep the user's reading position across message rerenders.
export function nearLatest({scrollHeight,scrollTop,clientHeight}, tolerance=60){
 return scrollHeight-scrollTop-clientHeight<=tolerance;
}
export function scrollIntent({previousKey,key,visible,pinned,changed,top}){
 if(!visible)return {follow:false,top,reset:previousKey!==key,newMessages:changed&&previousKey===key&&!pinned};
 return {follow:previousKey!==key||pinned,top,reset:previousKey!==key,newMessages:changed&&previousKey===key&&!pinned};
}
export function setupChatScroll(scroll,button){
 let key=null,pinned=true,unread=false,position=0,version=0;
 const visible=()=>scroll.clientHeight>0;
 const paint=()=>{
  button.hidden=!visible()||pinned||scroll.scrollHeight-scroll.clientHeight<=60;
  button.textContent=unread?'↓ New messages · Go to latest':'↓ Go to latest';
 };
 const latest=()=>{pinned=true;unread=false;if(visible())scroll.scrollTop=scroll.scrollHeight;position=scroll.scrollTop;paint();};
 scroll.addEventListener('scroll',()=>{
  if(!visible())return;
  position=scroll.scrollTop;pinned=nearLatest(scroll);if(pinned)unread=false;paint();
 });
 button.addEventListener('click',()=>{++version;latest();scroll.focus({preventScroll:true});});
 return {
  before(nextKey,changed){
   const intent=scrollIntent({previousKey:key,key:nextKey,visible:visible(),pinned,changed,top:visible()?scroll.scrollTop:position});
   key=nextKey;if(intent.reset){pinned=true;unread=false;position=0;}else if(intent.newMessages)unread=true;
   return {follow:pinned,top:intent.reset?0:intent.top,version:++version};
  },
  after(intent){
   if(!visible()){paint();return;}
   if(intent.follow)latest();else{scroll.scrollTop=intent.top;position=scroll.scrollTop;paint();}
   // Layout may settle after revealing / expanding a dialogue.
   requestAnimationFrame(()=>{if(intent.version===version&&visible()&&intent.follow&&pinned)latest();});
  },
  reveal(){if(!visible())return;if(pinned)latest();else{scroll.scrollTop=position;paint();}}
 };
}
