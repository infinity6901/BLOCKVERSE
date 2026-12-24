/** Procedural pixel textures. DataTexture needs no canvas, so this also runs under Node. */
import * as THREE from './vendor/three.module.js';

function texture(size, pixels) {
  const t = new THREE.DataTexture(pixels, size, size);
  t.colorSpace = THREE.SRGBColorSpace;
  t.magFilter = t.minFilter = THREE.NearestFilter;
  t.needsUpdate = true;
  return t;
}

/** Greyscale 16x16 noise that tints whatever colour the material has. */
export function noiseTexture(seed = 1, depth = 45, repeatX = 1, repeatY = 1) {
  const pixels = new Uint8Array(16 * 16 * 4);
  let state = seed;
  for (let i = 0; i < 256; i++) {
    state = (state * 48271) % 2147483647;
    pixels.set([0, 0, 0].map(() => 255 - (state % depth)).concat(255), i * 4);
  }
  const t = texture(16, pixels);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(repeatX, repeatY);
  return t;
}

/** Coloured 16x16 ground textures: a few shades plus scattered details. */
export function blockTexture(kind, repeatX = 1, repeatY = 1) {
  const [shades, detail, chance] = {
    grass: [[[82, 153, 77], [78, 147, 74], [87, 159, 80]], [112, 178, 88], 14],
    dirt: [[[134, 105, 74], [118, 91, 64], [146, 117, 84]], [168, 160, 148], 14],
  }[kind];
  const pixels = new Uint8Array(16 * 16 * 4);
  let state = kind.length * 977;
  // High bits: the low bits of this generator form visible stripes.
  const next = () => (state = (state * 48271) % 2147483647) >> 12;
  for (let i = 0; i < 256; i++) pixels.set([...shades[next() % shades.length], 255], i * 4);
  for (let i = 0; i < 256 / chance; i++) {
    const at = next() % 240;
    pixels.set([...detail, 255], at * 4);
    if (kind === 'grass') pixels.set([...detail, 255], (at + 16) * 4); // short tufts
  }
  const t = texture(16, pixels);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(repeatX, repeatY);
  return t;
}

/** Greyscale knit pattern for clothes. */
export function fabricTexture() {
  const pixels = new Uint8Array(16 * 16 * 4);
  for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
    const v = (x + (y >> 1)) % 3 === 0 ? 232 : y % 4 === 0 ? 244 : 255;
    pixels.set([v, v, v, 255], (y * 16 + x) * 4);
  }
  return texture(16, pixels);
}

const INK = [32, 28, 30, 255], WHITE = [255, 255, 255, 255], LIP = [105, 35, 40, 255],
  TEAR = [50, 170, 255, 255];

/** RGBA pixels of a 16x16 face, row 0 at the top. */
export function facePixels(expression = 'neutral', mouth = 0, blink = false) {
  const pixels = new Uint8Array(16 * 16 * 4);
  const dot = (x, y, color) => pixels.set(color, (y * 16 + x) * 4);
  const rect = (x, y, w, h, color) => {
    for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) dot(i, j, color);
  };
  // Points are given for the left eye and mirrored for the right one.
  const pair = (points, color) => points.forEach(([x, y]) => { dot(x, y, color); dot(15 - x, y, color); });
  const shut = () => pair([[2, 7], [3, 7], [4, 7], [5, 7]], INK);

  if (expression === 'happy') {
    pair([[2, 7], [3, 6], [4, 6], [5, 7], [2, 8], [5, 8]], INK);       // ^ ^
    pair([[2, 3], [3, 2], [4, 2], [5, 3]], INK);                       // raised brows
    pair([[1, 10], [2, 10]], [240, 130, 130, 255]);                    // cheeks
  } else if (expression === 'shocked') {
    if (blink) shut();
    else {
      for (const x of [2, 10]) { rect(x, 5, 4, 5, WHITE); rect(x + 1, 6, 2, 2, INK); }
    }
    pair([[2, 2], [3, 2], [4, 2], [5, 2]], INK);
  } else {
    if (blink) shut();
    else pair([[3, 6], [4, 6], [3, 7], [4, 7], [3, 8], [4, 8]], INK);
    if (expression === 'angry') pair([[2, 3], [3, 3], [4, 4], [5, 4], [6, 5]], INK);
    if (expression === 'sad') {
      pair([[1, 5], [2, 4], [3, 4], [4, 3], [5, 3]], INK);             // outer ends droop
      rect(3, 9, 2, 3, TEAR);
    }
  }

  if (mouth > 0) rect(mouth === 2 ? 5 : 6, 11, mouth === 2 ? 6 : 4, mouth === 2 ? 4 : 2, LIP);
  else if (expression === 'happy') { rect(6, 13, 4, 1, LIP); dot(5, 12, LIP); dot(10, 12, LIP); }
  else if (expression === 'sad' || expression === 'angry') { rect(6, 12, 4, 1, LIP); dot(5, 13, LIP); dot(10, 13, LIP); }
  else if (expression === 'shocked') rect(7, 11, 2, 3, LIP);
  else rect(6, 12, 4, 1, LIP);
  return pixels;
}

const faces = new Map();
export function faceTexture(expression, mouth, blink) {
  const key = `${expression}:${mouth}:${blink}`;
  if (!faces.has(key)) {
    const top = facePixels(expression, mouth, blink), flipped = new Uint8Array(top.length);
    for (let y = 0; y < 16; y++) flipped.set(top.subarray(y * 64, y * 64 + 64), (15 - y) * 64);
    faces.set(key, texture(16, flipped));
  }
  return faces.get(key);
}
