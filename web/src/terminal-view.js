// Actual byte stream from an hc attach client in a server-side PTY.
// Dependencies are installed locally by scripts/install-terminal.sh.
let assets;
function loadTerminal(){
 if(globalThis.Terminal)return Promise.resolve(globalThis.Terminal);
 if(!assets)assets=new Promise((resolve,reject)=>{
  const css=document.createElement('link');css.rel='stylesheet';css.href='/vendor/xterm.css';document.head.append(css);
  const script=document.createElement('script');script.src='/vendor/xterm.js';
  script.onload=()=>globalThis.Terminal?resolve(globalThis.Terminal):reject(Error('Terminal library did not initialize.'));
  script.onerror=()=>{script.remove();css.remove();reject(Error('Install terminal support: bash scripts/install-terminal.sh, then reload.'));};
  document.head.append(script);
 }).catch(e=>{assets=null;throw e;});
 return assets;
}
export class TerminalView{
 constructor(api,ready,host,status,changed){Object.assign(this,{api,ready,host,status,changed});this.current=null;this.ended=null;}
 get attached(){return !!this.current;}
 async connect(request){
  if(this.current)return;
  this.ended?.dispose();this.ended=null;this.host.replaceChildren();
  const state={request,token:null,term:null,queue:Promise.resolve()};this.current=state;this.status.textContent='Connecting…';this.changed();
  try{
   const Terminal=await loadTerminal();await this.ready();
   if(this.current!==state)return;
   const cols=Math.max(40,Math.min(100,Math.floor(this.host.clientWidth/8.5))),rows=26;
   const result=await this.api('terminal',{...request,action:'open',cols,rows});state.token=result.token;
   if(this.current!==state){await this.closeToken(state);return;}
   const term=new Terminal({cols,rows,fontFamily:'Menlo, Monaco, monospace',fontSize:13,scrollback:2500,cursorBlink:true,theme:{background:'#101620',foreground:'#e8e2cf',cursor:'#e5bd78'}});
   state.term=term;this.host.replaceChildren();term.open(this.host);term.focus();
   term.onData(data=>this.input(data));
   this.status.textContent=request.conversation+' · Connected';this.changed();
   const read=async()=>{
    if(this.current!==state)return;
    try{
     const result=await this.api('terminal',{...request,token:state.token,action:'read'});
     if(this.current!==state)return;
     if(result.data)term.write(Uint8Array.from(atob(result.data),c=>c.charCodeAt(0)));
     if(result.closed){this.fail(state,Error(result.reason||'Terminal detached'));return;}
     state.timer=setTimeout(read,result.data?80:250);
    }catch(e){this.fail(state,e);}
   };read();
  }catch(e){if(this.current===state)this.fail(state,e);}
 }
 input(data){
  const state=this.current;if(!state?.term||!state.token)return;
  state.queue=state.queue.then(async()=>{
   if(this.current!==state)return;
   const chars=Array.from(data);
   for(let i=0;i<chars.length;i+=1000){
    if(this.current!==state)return;
    await this.api('terminal',{...state.request,token:state.token,action:'input',data:chars.slice(i,i+1000).join('')});
   }
  }).catch(e=>this.fail(state,e));
 }
 async closeToken(state){if(state.token){try{await this.api('terminal',{...state.request,token:state.token,action:'close'});}catch{}}}
 fail(state,e){
  if(this.current!==state)return;
  this.current=null;clearTimeout(state.timer);
  if(state.term){state.term.options.disableStdin=true;this.ended=state.term;}
  this.closeToken(state);this.status.textContent=e.message;this.changed();
 }
 detach(message='Detached — agent remains in Herdr.'){
  const state=this.current;this.current=null;this.ended?.dispose();this.ended=null;this.host.replaceChildren();
  if(state){clearTimeout(state.timer);state.term?.dispose();this.host.replaceChildren();this.closeToken(state);}
  this.status.textContent=message;this.changed();
 }
}
