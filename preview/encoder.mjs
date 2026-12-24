/** Single-pass WebCodecs H.264 encoding of a canvas, one chunk per frame. */
export const encoderConfig = (width, height, fps, hardwareAcceleration) => ({
  codec: width * height > 720 * 1280 ? 'avc1.42E028' : 'avc1.42E01F',
  width, height, framerate: fps, hardwareAcceleration,
  bitrate: width * height > 720 * 1280 ? 10_000_000 : 5_000_000,
  latencyMode: 'quality', avc: {format: 'annexb'},
});

export async function chooseEncoder(width, height, fps, allowSoftware) {
  if (typeof VideoEncoder === 'undefined') throw new Error('WebCodecs unavailable');
  const modes = allowSoftware ? ['prefer-hardware', 'prefer-software'] : ['prefer-hardware'];
  for (const mode of modes) {
    const config = encoderConfig(width, height, fps, mode);
    if ((await VideoEncoder.isConfigSupported(config)).supported) return config;
  }
  throw new Error('No supported H.264 encoder' + (allowSoftware ? '' : ' in hardware'));
}

/** draw(i) must paint frame i on canvas. Returns the Annex B stream as a Blob. */
export async function encodeFrames(canvas, config, frames, draw) {
  const chunks = [];
  let failure = null;
  const encoder = new VideoEncoder({
    output: chunk => { const b = new Uint8Array(chunk.byteLength); chunk.copyTo(b); chunks.push(b); },
    error: e => { failure = e; },
  });
  encoder.configure(config);
  const fps = config.framerate;
  for (let i = 0; i < frames && !failure; i++) {
    draw(i);
    const frame = new VideoFrame(canvas, {timestamp: Math.round(i * 1e6 / fps)});
    encoder.encode(frame, {keyFrame: i % (fps * 2) === 0});
    frame.close();
    while (encoder.encodeQueueSize > 8 && !failure)
      await new Promise(r => { encoder.addEventListener('dequeue', r, {once: true}); setTimeout(r, 50); });
  }
  if (failure) throw failure;
  await encoder.flush();
  encoder.close();
  if (chunks.length !== frames) throw new Error(`Encoded ${chunks.length} chunks for ${frames} frames`);
  return new Blob(chunks);
}
