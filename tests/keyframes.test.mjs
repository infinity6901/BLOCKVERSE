import test from 'node:test';
import assert from 'node:assert/strict';
import {sampleKeyframes} from '../preview/keyframes.mjs';

const keys=[{time:0,position:[0,0,0],target:[0,0,0],jump:4},{time:2,position:[2,4,6],target:[2,2,2]}];
test('interpolates position and camera target',()=>{
 const v=sampleKeyframes(keys,1);
 assert.deepEqual(v.position,[1,2,3]);
 assert.deepEqual(v.target,[1,1,1]);
 assert.equal(v.jump,4);
});
test('clamps outside the timeline',()=>{
 assert.equal(sampleKeyframes(keys,-1),keys[0]);
 assert.equal(sampleKeyframes(keys,3),keys[1]);
});
test('supports single keyframe',()=>{
 assert.equal(sampleKeyframes([keys[0]],10),keys[0]);
});
test('rejects missing keys and invalid time',()=>{
 assert.throws(()=>sampleKeyframes([],0));
 assert.throws(()=>sampleKeyframes(keys,NaN));
});
