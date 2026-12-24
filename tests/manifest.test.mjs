import test from 'node:test';
import assert from 'node:assert/strict';
import {sampleManifest} from '../preview/manifest.mjs';

const manifest = {
  fps: 10, seed: 0,
  characters: [{id: 'a', position: [-1, 0, 0]}, {id: 'b', position: [1, 0, 0]}],
  shots: [{start_ms: 0, end_ms: 1000, position: [0, 1, 5], target: [0, 1, 0]}],
  beats: [{start_ms: 0, end_ms: 1000, speech_end_ms: 500, speaker: 'b', emotion: 'happy',
           action: 'idle', mouth: [0, 2, 1, 2, 0]}],
};

test('only the speaker talks, and only during speech', () => {
  const [a, b] = sampleManifest(manifest, 100).characters;
  assert.equal(b.mouth, 2);
  assert.equal(a.mouth, 0);
  assert.equal(b.expression, 'happy');
  assert.equal(sampleManifest(manifest, 700).characters[1].mouth, 0);
});

test('sampling is deterministic', () => {
  assert.deepEqual(sampleManifest(manifest, 333), sampleManifest(manifest, 333));
});
