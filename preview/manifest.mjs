/** Pure sampling of a v2 scene manifest: state depends only on the manifest and ms. */
const find = (items, ms) => items.find(i => ms >= i.start_ms && ms < i.end_ms) ?? items.at(-1);

export function sampleManifest(manifest, ms) {
  const beat = find(manifest.beats, ms);
  const t = (ms - beat.start_ms) / 1000;
  const speaking = ms >= beat.start_ms && ms < beat.speech_end_ms;
  const speaker = manifest.characters.find(c => c.id === beat.speaker);
  const characters = manifest.characters.map((c, index) => {
    const active = c.id === beat.speaker;
    const phase = ms / 1000 + index * 1.3 + (manifest.seed % 10) * .1;
    const talking = active && speaking;
    // Everyone angles 20 degrees inwards; listeners also turn their head to the speaker.
    const x = c.position[0];
    const look = speaker && !active ? Math.sign(speaker.position[0] - x) * .35 * Math.min(1, t * 4) : 0;
    return {
      yaw: -Math.sign(x) * .35,
      headYaw: look,
      position: [c.position[0],
        c.position[1] + (active && beat.action === 'jump' && t < .6 ? Math.sin(Math.PI * t / .6) * .7 : 0),
        c.position[2]],
      // Right arm raises outwards and swings while waving.
      wave: active && beat.action === 'wave' ? Math.min(1, t * 5) * (2.4 + Math.sin(t * 9) * .35) : 0,
      mouth: talking ? beat.mouth[Math.floor(t * manifest.fps + 1e-6)] ?? 0 : 0,
      expression: active ? beat.emotion : 'neutral',
      blink: phase % 3.7 < .12,
      breathe: Math.sin(phase * 2) * .012,
    };
  });
  return {camera: find(manifest.shots, ms), characters};
}
