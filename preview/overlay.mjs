/** Burned-in captions, drawn on the compositor canvas before encoding. */
export function cueAt(cues, ms) {
  return cues.find(c => ms >= c.start_ms && ms < c.end_ms);
}

export function drawCaption(ctx, text, width, height) {
  const size = Math.round(width / 13);
  ctx.font = `900 ${size}px "Arial Black", Arial, sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'alphabetic';
  ctx.lineJoin = 'round';
  ctx.lineWidth = size / 5;
  ctx.strokeStyle = '#000';
  ctx.fillStyle = '#fff';
  const lines = [];
  for (const word of text.split(/\s+/)) {
    const joined = lines.length ? `${lines.at(-1)} ${word}` : word;
    if (lines.length && ctx.measureText(joined).width <= width * .84) lines[lines.length - 1] = joined;
    else lines.push(word);
  }
  // Keep the block above the Shorts/Reels/TikTok bottom controls.
  lines.forEach((line, i) => {
    const y = height * .76 - (lines.length - 1 - i) * size * 1.2;
    ctx.strokeText(line, width / 2, y, width * .9);
    ctx.fillText(line, width / 2, y, width * .9);
  });
}
