import {test} from 'node:test';
import assert from 'node:assert/strict';
import {sampleActor} from '../preview/timeline.mjs';
const actor={x:.5,actions:[{type:'walk',start:0,end:2},{type:'jump',start:2,end:3},{type:'wave',start:3,end:4}]};
test('walk persists after action',()=>assert.equal(sampleActor(actor,4).x,1.5));
test('jump reaches peak',()=>assert.ok(Math.abs(sampleActor(actor,2.5).jump-1.2)<1e-9));
test('jump lands',()=>assert.equal(sampleActor(actor,3).jump,0));
test('wave returns to rest',()=>assert.equal(sampleActor(actor,4).wave,0));
test('timeline deterministic',()=>assert.deepEqual(sampleActor(actor,1),sampleActor(actor,1)));
