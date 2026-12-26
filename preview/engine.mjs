/** Deterministic render runtime: every frame is a pure function of its time in ms. */
import * as T from './vendor/three.module.js';
import {createActor, createWorld, createClouds, createGlowingCube, applyExpression} from './world.mjs';
import {sampleManifest} from './manifest.mjs';
import {createShadow} from './effects.mjs';
import {sampleKeyframes, samplePerformance} from './keyframes.mjs';
import {cueAt, drawCaption} from './overlay.mjs';
import {chooseEncoder, encodeFrames} from './encoder.mjs';

function manifestScene(cfg, scene, camera) {
  createWorld(scene, cfg.lighting);
  const drift = createClouds(scene, cfg.lighting);
  const cube = cfg.prop === 'glowing_cube' ? createGlowingCube(scene) : null;
  const hair = [0x4a2f1d, 0x1d1a1a, 0xc98a2e];
  const rigs = cfg.characters.map((c, i) => {
    const rig = createActor(c.color, {hair: hair[i % 3], long: c.voice === 'female'});
    scene.add(rig);
    return rig;
  });
  const shadows = rigs.map(() => createShadow(scene, .75));
  return ms => {
    const state = sampleManifest(cfg, ms);
    state.characters.forEach((c, i) => {
      const rig = rigs[i];
      rig.position.set(...c.position);
      rig.position.y += c.breathe;
      rig.rotation.y = c.yaw;
      rig.userData.head.rotation.y = c.headYaw;
      applyExpression(rig, c.expression, c.mouth, c.blink);
      rig.userData.arm.rotation.z = c.wave;
      shadows[i](c.position[0], c.position[2], c.position[1]);
    });
    drift(ms);
    cube?.(ms, cfg.prop_open_ms, cfg.prop_position);
    camera.position.set(...state.camera.position);
    camera.lookAt(...state.camera.target);
  };
}

function keyframeScene(cfg, scene, camera) {
  scene.background = new T.Color(0x17233b);
  scene.add(new T.HemisphereLight(0xffffff, 0x405070, 2));
  const sun = new T.DirectionalLight(0xffffff, 3);
  sun.position.set(3, 8, 5);
  scene.add(sun);
  for (const p of cfg.platforms) {
    const mesh = new T.Mesh(new T.BoxGeometry(...p.size), new T.MeshStandardMaterial({color: p.color}));
    mesh.position.set(...p.position);
    scene.add(mesh);
  }
  const actors = cfg.actors.map(spec => { const rig = createActor(); scene.add(rig); return [spec, rig]; });
  return ms => {
    const t = ms / 1000;
    for (const [spec, rig] of actors) {
      const key = sampleKeyframes(spec.keys, t);
      const performance = samplePerformance(spec.actions, t);
      rig.position.set(...key.position);
      rig.position.y += (key.jump || 0) + performance.bounce;
      applyExpression(rig, performance.expression);
      rig.userData.arm.rotation.z = performance.wave;
      rig.userData.leftLeg.rotation.x = performance.stride;
      rig.userData.rightLeg.rotation.x = -performance.stride;
    }
    const view = sampleKeyframes(cfg.camera.keys, t);
    camera.position.set(...view.position);
    camera.lookAt(...view.target);
  };
}

async function start() {
  const job = await (await fetch('/job.json')).json();
  const {scene: cfg, cues, width, height, fps, frames, allowSoftware} = job;

  const renderer = new T.WebGLRenderer({antialias: true, powerPreference: 'high-performance'});
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  const gl = renderer.getContext();
  const info = gl.getExtension('WEBGL_debug_renderer_info');
  const gpu = gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
  if (!allowSoftware && /swiftshader|llvmpipe|basic render/i.test(gpu))
    throw new Error(`WebGL is running in software (${gpu}); use --allow-software to permit this`);

  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(38, width / height, .1, 100);
  const pose = cfg.version === '2.0' ? manifestScene(cfg, scene, camera) : keyframeScene(cfg, scene, camera);

  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d', {alpha: false});

  window.renderAtTime = ms => {
    pose(ms);
    renderer.render(scene, camera);
    ctx.drawImage(renderer.domElement, 0, 0);
    const cue = cueAt(cues, ms);
    if (cue) drawCaption(ctx, cue.text, width, height);
  };

  window.encodeVideo = async () => {
    const config = await chooseEncoder(width, height, fps, allowSoftware);
    const video = await encodeFrames(canvas, config, frames, i => window.renderAtTime(i * 1000 / fps));
    const response = await fetch('/video', {method: 'POST', body: video});
    if (!response.ok) throw new Error('Video upload failed');
    return {gpu, encoder: config.hardwareAcceleration, draw_calls: renderer.info.render.calls,
            triangles: renderer.info.render.triangles};
  };
  window.ready = true;
}

start().catch(e => { window.renderError = String(e); console.error(e); });
