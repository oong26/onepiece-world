import test from 'node:test';
import assert from 'node:assert/strict';
import {fresh,load,runtimes,updateRuntimeCatalog,rememberRuntimeIds,KEY} from '../src/workspaces.js';
import {handoverEligible,handoverPayload} from '../src/runtime-settings.js';

test('custom runtime persists across reload without becoming a default runtime',()=>{
 const w=fresh('Fixture',['codex','custom-agent'],'workspace');
 w.workers[0].runtime='custom-agent';
 updateRuntimeCatalog([]);
 const stored=JSON.stringify({spaces:[w]});
 const state=load({getItem:k=>k===KEY?stored:null});
 assert.equal(state.spaces[0].workers[0].runtime,'custom-agent');
 assert.equal(runtimes['custom-agent'],'custom-agent');
 updateRuntimeCatalog([{id:'custom-agent',enabled:false}]);
 assert.equal(Object.hasOwn(runtimes,'custom-agent'),false);
 rememberRuntimeIds(state);
 assert.equal(runtimes['custom-agent'],'custom-agent');
 updateRuntimeCatalog([]);
});

test('handover offers only enabled and capability-verified policy targets',()=>{
 const ready={captain:true,tools:true,structured:true,isolation:true,cancellation:true};
 const rows=[{id:'codex',...ready},{id:'claude',...ready,tools:false},
  {id:'opencode',...ready,enabled:false},{id:'outside',...ready},{id:'custom',...ready}];
 assert.deepEqual(handoverEligible({allowed:['codex','claude','opencode','custom']},rows).map(r=>r.id),['codex','custom']);
});

test('handover confirmation uses the exact preview scope and ticket',()=>{
 const scope={workspace:'office',repo:'repo',id:'mission',source:'captain-old',epoch:2};
 const target={runtime:'codex',model:''};
 assert.deepEqual(handoverPayload(scope,target,'handover_confirm','ticket'),
  {...scope,...target,action:'handover_confirm',ticket:'ticket',confirm:true});
 assert.throws(()=>handoverPayload(scope,target,'handover_confirm'),/Preview/);
 assert.throws(()=>handoverPayload({...scope,epoch:'2'},target,'handover_preview'),/Invalid/);
 assert.equal(handoverPayload(scope,target,'handover_cancel','ticket').confirm,undefined);
});
