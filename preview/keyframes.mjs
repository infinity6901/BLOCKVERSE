/** Deterministic linear keyframe sampling. */
export function sampleKeyframes(keys, time) {
  if (!Array.isArray(keys) || keys.length === 0) throw new Error('Keyframes required');
  if (!Number.isFinite(time)) throw new Error('Finite time required');
  if (time <= keys[0].time) return keys[0];
  for (let i = 1; i < keys.length; i++) {
    const a = keys[i - 1], b = keys[i];
    if (time <= b.time) {
      const p = (time - a.time) / (b.time - a.time);
      const blend = (x, y) => x.map((v, j) => v + (y[j] - v) * p);
      return {
        position: blend(a.position, b.position),
        target: a.target && b.target ? blend(a.target, b.target) : undefined,
        jump: Math.sin(Math.PI * p) * (a.jump || 0)
      };
    }
  }
  return keys.at(-1);
}

/** Sample semantic performance cues at an exact timestamp, including shot boundaries. */
export function samplePerformance(actions, time) {
  const cue = (actions || []).find(a => time >= a.start && time < a.end);
  if (!cue) return {wave:0, stride:0, bounce:0, expression:'neutral'};
  const elapsed = time - cue.start;
  const moving = cue.type === 'walk' || cue.type === 'run';
  const rate = cue.type === 'run' ? 14 : 8;
  return {
    wave: cue.type === 'wave' ? Math.sin(elapsed * 9) * .9 : 0,
    stride: moving ? Math.sin(elapsed * rate) * (cue.type === 'run' ? .9 : .55) : 0,
    bounce: cue.type === 'run' ? Math.abs(Math.sin(elapsed * 7)) * .16 : 0,
    expression: cue.expression || 'neutral'
  };
}
