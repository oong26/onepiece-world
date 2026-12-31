import test from 'node:test';
import assert from 'node:assert/strict';
import {latestExcerpt,newScreen,turnDelta,errorMessage} from '../src/dialogue.js';
test('Codex bullet excerpt uses actual terminal text, not prompt or timings',()=>{
 const data='› Role: Captain\nTask: hello\n\n• Hello, Owner.\n  What next?\n\nWorked for 2s • 16:39\n';
 assert.deepEqual(latestExcerpt(data),{kind:'agent excerpt',text:'Hello, Owner.\nWhat next?'});
});
test('unstructured terminal output explicitly labeled',()=>{
 assert.equal(latestExcerpt('waiting for approval').kind,'terminal excerpt');
});
test('rolling terminal delta never treats unchanged output as fresh',()=>{
 assert.equal(newScreen('old\nprevious','old\nprevious'),'');
 assert.equal(newScreen('old\nprevious','previous\n• next'),'• next');
 assert.equal(newScreen('old','redrawn'),null);
});
test('task echo locates new reply even during screen redraw',()=>{
 assert.equal(turnDelta('old\nTask: hello\n• previous','redrawn\nTask: hello\n• previous\nTask: hello\n• actual','hello'),'• actual');
});
test('structured errors remain readable',()=>assert.equal(errorMessage({error:{message:'bad'}},400),'{"message":"bad"}'));
import {legacyMessages} from '../src/dialogue.js';
test('terminal borders and permission status footer do not become chat responses',()=>{
 assert.deepEqual(latestExcerpt('────────────\n▸▸ auto mode on (shift+tab to cycle)\n[hc] incomplete: older output may be missing'),{kind:'terminal excerpt',text:''});
});
test('legacy history migrates known markers without treating send acknowledgements as replies',()=>{
 const entries=legacyMessages('Owner: hello\nAgent: Input sent to Herdr\nOwner: check tests\nAgent excerpt: Tests passed');
 assert.deepEqual(entries.map(x=>[x.role,x.text]),[['owner','hello'],['owner','check tests'],['agent','Tests passed']]);
 assert(entries.every(x=>x.legacy&&x.at===null));
});

test('long unstructured excerpt preserves its beginning',()=>{
 const raw=Array.from({length:80},(_,i)=>`line ${i} ${'x'.repeat(100)}`).join('\n');
 assert.equal(latestExcerpt(raw).text,raw);
});
test('long agent excerpt and multiple blocks preserve response text',()=>{
 const long='x'.repeat(7000);
 assert.equal(latestExcerpt('• '+long).text,long);
 assert.equal(latestExcerpt('• first\n• second',true).text,'first\n\nsecond');
});
