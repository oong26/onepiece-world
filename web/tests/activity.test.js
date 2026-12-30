import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {crewActivity,needsAttention} from '../src/activity.js';
import {makeNavigation,lineWalkable} from '../src/navigation.js';
import {defaultMap,walkable} from '../src/ship.js';
const sunny=JSON.parse(readFileSync(new URL('../assets/world-map.json',import.meta.url))).layout;
test('multiple sessions aggregate blocked first, then working, done and idle',()=>{
 const records=[{worker:0,status:'idle',address:'t1'},{worker:0,status:'working',address:'t2'},{worker:0,status:'blocked',address:'t3'},{worker:1,status:'blocked',address:'t4'}];
 assert.equal(crewActivity(records,0).record.address,'t3');
 assert.equal(crewActivity(records.slice(0,2),0).status,'working');
 assert.equal(crewActivity(records,0).count,3);
 assert.equal(crewActivity(records,2).status,'unassigned');
 assert.equal(crewActivity(records,0,true).status,'unknown');
});
test('attention includes each blocked conversation across workspaces, no idle or closed',()=>{
 const rows=needsAttention({a:[{workspace:'a',worker:0,address:'t1',status:'blocked'},{workspace:'a',worker:0,address:'t2',status:'blocked'}],b:[{workspace:'b',worker:1,address:'t3',status:'idle'},{workspace:'b',worker:2,address:'t4',status:'blocked'}]});
 assert.deepEqual(rows.map(r=>r.address),['t1','t2','t4']);
});
for(const map of [sunny,defaultMap])test(map.name+' staff paths between desks, lounge and attention avoid obstacles',()=>{
 const nav=makeNavigation(map),enabled=Array(10).fill(true),states=Array(10).fill('working');
 let previous=nav.targets(states,enabled);
 for(const state of ['blocked','idle','done','working']){
  const next=nav.targets(Array(10).fill(state),enabled);
  assert.equal(new Set(next.map(p=>p.x+','+p.y)).size,10);
  next.forEach((p,i)=>{
   assert(walkable(map,p.x,p.y));const route=nav.path(previous[i],p);assert(route.length>0);
   let a=previous[i];for(const b of route){assert(lineWalkable(map,a,b));a=b;}
   assert.deepEqual(a,p);
  });previous=next;
 }
});
