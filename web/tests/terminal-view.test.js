import test from 'node:test';
import assert from 'node:assert/strict';
import {TerminalView} from '../src/terminal-view.js';
class FakeTerm{
 constructor(){this.options={};this.output=[];FakeTerm.last=this;}
 open(){} focus(){} dispose(){this.disposed=true;} onData(fn){this.input=fn;} write(bytes){this.output.push(...bytes);}
}
globalThis.Terminal=FakeTerm;
const pause=()=>new Promise(r=>setTimeout(r,20));
function fixture(){
 const calls=[];const host={clientWidth:640,replaceChildren(){}},status={textContent:''};
 const api=async(path,q)=>{calls.push(q);if(q.action==='open')return {token:'token'};if(q.action==='read')return {data:'UkVBRFk=',closed:false};return {ok:true};};
 return {calls,status,view:new TerminalView(api,async()=>{},host,status,()=>{})};
}
test('terminal sends input to explicit attachment, keeps raw keys without role prefix and detaches',async()=>{
 const {calls,view}=fixture();
 await view.connect({workspace:'w',repo:'r',worker:1,conversation:'t1'});
 await pause();assert.deepEqual(FakeTerm.last.output,[82,69,65,68,89]);
 FakeTerm.last.input('\x1b[B');FakeTerm.last.input('\r');await pause();
 assert.deepEqual(calls.filter(q=>q.action==='input').map(q=>[q.conversation,q.token,q.data]),[['t1','token','\x1b[B'],['t1','token','\r']]);
 view.detach();await pause();assert.equal(calls.at(-1).action,'close');assert.equal(view.attached,false);
});
test('closing during open releases late token and never attaches to a different conversation',async()=>{
 let resolve;const calls=[];
 const view=new TerminalView(async(_,q)=>{calls.push(q);if(q.action==='open')return new Promise(r=>resolve=r);return {};},async()=>{},{clientWidth:640,replaceChildren(){}},{},()=>{});
 const opening=view.connect({workspace:'a',repo:'b',worker:0,conversation:'t5'});
 await pause();view.detach();resolve({token:'late'});await opening;
 assert.equal(calls.at(-1).action,'close');assert.equal(calls.at(-1).conversation,'t5');assert.equal(view.attached,false);
});
