import test from 'node:test';
import assert from 'node:assert/strict';
import {signatures,drawSignature,drawOwner} from '../src/signatures.js';
function canvas(){
 const calls=[];const ctx=new Proxy({}, {get(_,k){return (...a)=>calls.push([k,...a]);},set(_,k,v){calls.push([k,v]);return true;}});
 return {calls,ctx};
}
test('all ten named animations use distinct drawing effects and change over time',()=>{
 assert.equal(new Set(signatures).size,10);
 const frames=signatures.map((s,i)=>{const a=canvas(),b=canvas();drawSignature(a.ctx,i,100,100,0);drawSignature(b.ctx,i,100,100,425);assert.notDeepEqual(a.calls,b.calls,s);return JSON.stringify(a.calls);});
 assert.equal(new Set(frames).size,10);
});
test('owner pixel avatar animates between walking frames',()=>{const a=canvas(),b=canvas();drawOwner(a.ctx,0,0,2,0);drawOwner(b.ctx,0,0,2,1);assert.notDeepEqual(a.calls,b.calls);});
