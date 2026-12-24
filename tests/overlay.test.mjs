import test from 'node:test';
import assert from 'node:assert/strict';
import {cueAt} from '../preview/overlay.mjs';

test('cue boundaries are start-inclusive and end-exclusive', () => {
  const cues = [{start_ms: 0, end_ms: 500, text: 'a'}, {start_ms: 500, end_ms: 900, text: 'b'}];
  assert.equal(cueAt(cues, 0).text, 'a');
  assert.equal(cueAt(cues, 500).text, 'b');
  assert.equal(cueAt(cues, 900), undefined);
});
