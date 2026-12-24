import test from 'node:test';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';

const vendored = existsSync(new URL('../preview/vendor/three.module.js', import.meta.url));

test('every expression has a distinct face', {skip: !vendored}, async () => {
  const {facePixels} = await import('../preview/textures.mjs');
  const faces = ['neutral', 'happy', 'angry', 'shocked', 'sad'].map(e => facePixels(e).join());
  assert.equal(new Set(faces).size, 5);
});
