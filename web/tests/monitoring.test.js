import test from 'node:test';
import assert from 'node:assert/strict';
import {reportMidnight} from '../src/monitoring.js';
test('report dates use explicit timezone rather than browser timezone',()=>{
 assert.equal(reportMidnight('2027-01-01','Asia/Jakarta'),Date.parse('2026-12-31T17:00:00Z')/1000);
 assert.equal(reportMidnight('2027-01-01','UTC'),Date.parse('2027-01-01T00:00:00Z')/1000);
 assert.equal(reportMidnight('2027-07-01','America/New_York'),Date.parse('2027-07-01T04:00:00Z')/1000);
 assert.throws(()=>reportMidnight('2027-01-01','invalid'));
});
