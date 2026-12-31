import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import {fresh,normalize,duplicate,exportConfig,importConfig} from '../src/workspaces.js';
import {nearLatest,scrollIntent,setupChatScroll} from '../src/chat-scroll.js';
if(!globalThis.crypto)globalThis.crypto=webcrypto;
test('automated dispatch requires opt-in and history, does not carry to copies or imports',()=>{
 const w=fresh('Office',['codex'],'office');
 assert.equal(w.autoDispatch,false);
 assert.equal(normalize({...w,autoDispatch:true}).autoDispatch,false);
 const enabled=normalize({...w,persistHistory:true,autoDispatch:true});
 assert.equal(enabled.autoDispatch,true);
 assert.equal(normalize({...enabled,autoDispatch:'true'}).autoDispatch,false);
 assert.equal(duplicate(enabled).autoDispatch,false);
 assert.equal(importConfig(exportConfig({spaces:[enabled]}))[0].autoDispatch,false);
});
test('chat near-latest tolerance and conversation switch',()=>{
 assert.equal(nearLatest({scrollHeight:500,scrollTop:380,clientHeight:100}),true);
 assert.equal(nearLatest({scrollHeight:500,scrollTop:200,clientHeight:100}),false);
 assert.equal(scrollIntent({previousKey:'a',key:'b',visible:true,pinned:false,changed:true,top:200}).follow,true);
 const old=scrollIntent({previousKey:'a',key:'a',visible:true,pinned:false,changed:true,top:200});
 assert.equal(old.follow,false);assert.equal(old.top,200);assert.equal(old.newMessages,true);
});
test('go-to-latest preserves reading position and follows after explicit click',()=>{
 const events={};const buttonEvents={};
 const scroll={scrollHeight:600,clientHeight:100,scrollTop:0,addEventListener:(k,v)=>events[k]=v,focus(){}};
 // The native scrollTop setter clamps to scrollHeight-clientHeight.
 let pos=0;Object.defineProperty(scroll,'scrollTop',{get:()=>pos,set:v=>{pos=Math.min(v,scroll.scrollHeight-scroll.clientHeight);}});
 const button={addEventListener:(k,v)=>buttonEvents[k]=v,hidden:true,textContent:''};
 const previous=globalThis.requestAnimationFrame;globalThis.requestAnimationFrame=fn=>fn();
 try{
  const ctrl=setupChatScroll(scroll,button);
  ctrl.after(ctrl.before('a',true));assert.equal(scroll.scrollTop,500);assert.equal(button.hidden,true);
  scroll.scrollTop=150;events.scroll();
  const snap=ctrl.before('a',true);scroll.scrollHeight=750;ctrl.after(snap);
  assert.equal(scroll.scrollTop,150);assert.equal(button.hidden,false);assert.match(button.textContent,/New messages/);
  buttonEvents.click();assert.equal(scroll.scrollTop,650);assert.equal(button.hidden,true);
  const next=ctrl.before('a',true);scroll.scrollHeight=900;ctrl.after(next);assert.equal(scroll.scrollTop,800);
 }finally{globalThis.requestAnimationFrame=previous;}
});
