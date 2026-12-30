import test from 'node:test';
import assert from 'node:assert/strict';
import {defaultMap,validateMap,walkable} from '../src/ship.js';
test('default map has ten valid crew stations and walkable owner spawn',()=>{assert.equal(validateMap(defaultMap),defaultMap);assert.equal(defaultMap.stations.length,10);assert(walkable(defaultMap,defaultMap.spawn.x,defaultMap.spawn.y));});
test('ocean, rail outside and solid stations are not walkable',()=>{assert(!walkable(defaultMap,10,10));assert(!walkable(defaultMap,95,93));assert(!walkable(defaultMap,240,130));assert(!walkable(defaultMap,480,240));assert(walkable(defaultMap,390,245));});
test('malformed and out-of-bounds custom maps rejected',()=>{assert.throws(()=>validateMap({}));assert.throws(()=>validateMap({...defaultMap,spawn:{x:20,y:20}}));assert.throws(()=>validateMap({...defaultMap,stations:[]}));assert.throws(()=>validateMap({...defaultMap,deck:[[0,0],[1000,0],[0,480]]}));});
import {readFileSync} from 'node:fs';
test('Sunny isometric scene has valid map, stations, obstacles and spawn',()=>{
 const {layout,image}=JSON.parse(readFileSync(new URL('../assets/world-map.json',import.meta.url)));
 assert.equal(layout.height,540);assert.equal(image,'sunny-isometric.png');assert.equal(validateMap(layout),layout);
 assert(!walkable(layout,100,480));assert(!walkable(layout,365,264));
});
