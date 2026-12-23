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
