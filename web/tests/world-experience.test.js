import test from 'node:test';import assert from 'node:assert/strict';import {doneOverflow,oceanSparkles} from '../src/world-experience.js';
test('done overflow counts only enabled completed crew',()=>{assert.equal(doneOverflow(['done','done','working'],[true,false,true],0),1);assert.equal(doneOverflow(Array(12).fill('done'),Array(12).fill(true)),2);});
test('ocean effects preserve canvas state',()=>{let saved=0,drawn=0;const c={save(){saved++},restore(){saved--},fillRect(){drawn++}};oceanSparkles(c,{width:960,height:540},1000);assert.equal(saved,0);assert.ok(drawn>0);});
