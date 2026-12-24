import * as THREE from './vendor/three.module.js';
import {noiseTexture, faceTexture, blockTexture, fabricTexture} from './textures.mjs';
import {MOODS, createSky, outline, createShadow, glowMaterial} from './effects.mjs';

const SKIN = 0xe9b98d;
let grain, fabric;
const lambert = (color, map = null) => new THREE.MeshLambertMaterial({color, map});
function box(w, h, d, material, x, y, z) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
  mesh.position.set(x, y, z);
  return mesh;
}
function joint(x, y, mesh) {
  const group = new THREE.Group();
  group.position.set(x, y, 0);
  group.add(mesh);
  return group;
}

export function createActor(shirt = 0x287bb8, {hair = 0x4a2f1d, long = false} = {}) {
  grain ??= noiseTexture(7, 40);
  fabric ??= fabricTexture();
  const root = new THREE.Group();
  const skin = outline(lambert(SKIN)), hairMaterial = outline(lambert(hair, grain));
  root.add(box(.8, .9, .4, outline(lambert(shirt, fabric)), 0, 1.35, 0));

  const head = new THREE.Group();
  head.position.set(0, 2.12, 0);
  head.add(box(.65, .65, .5, skin, 0, 0, 0));
  const face = new THREE.Mesh(new THREE.PlaneGeometry(.65, .65),
    new THREE.MeshLambertMaterial({map: faceTexture('neutral', 0, false), alphaTest: .5}));
  face.position.z = .252;
  head.add(face);
  head.add(box(.71, .16, .57, hairMaterial, 0, .32, -.01));
  head.add(box(.71, long ? .8 : .45, .12, hairMaterial, 0, long ? -.04 : .12, -.27));
  root.add(head);

  // Shoulder joints sit just inside the torso so a raised arm stays attached.
  const arm = joint(.42, 1.71, box(.22, .8, .3, skin, .1, -.35, 0));
  const otherArm = joint(-.42, 1.71, box(.22, .8, .3, skin, -.1, -.35, 0));
  const legs = outline(lambert(0x38466d, fabric));
  const leftLeg = joint(-.22, .9, box(.3, .9, .35, legs, 0, -.45, 0));
  const rightLeg = joint(.22, .9, box(.3, .9, .35, legs, 0, -.45, 0));
  root.add(arm, otherArm, leftLeg, rightLeg);
  root.userData = {arm, leftLeg, rightLeg, head, face};
  return root;
}

export function applyExpression(root, expression = 'neutral', mouth = 0, blink = false) {
  root.userData.face.material.map = faceTexture(expression, mouth, blink);
}

export function createWorld(scene, lighting = 'day') {
  const mood = MOODS[lighting];
  createSky(scene, mood);
  scene.add(new THREE.HemisphereLight(mood.sky, mood.ground, mood.fill));
  const light = new THREE.DirectionalLight(mood.sun, mood.sunPower);
  light.position.set(5, 8, 5);
  scene.add(light);
  scene.add(box(60, .2, 50, lambert(0xffffff, blockTexture('grass', 60, 50)), 0, -.1, -10));
  const dirt = outline(lambert(0xffffff, blockTexture('dirt')));
  const turf = outline(lambert(0xffffff, blockTexture('grass')));
  for (let i = 0; i < 5; i++) {
    const height = 1 + i * .2, x = -4 + i * 2;
    scene.add(box(1, height, 1, dirt, x, height / 2, -3));
    scene.add(box(1.04, .14, 1.04, turf, x, height + .07, -3));
    createShadow(scene, .9)(x, -2.7);
  }
}

/** Returns update(ms), which drifts the clouds. */
export function createClouds(scene, lighting = 'day') {
  const tint = new THREE.MeshBasicMaterial({color: MOODS[lighting].cloud});
  const clouds = [[-3.5, 6.2, -9], [1.8, 5.1, -11], [-.5, 7.6, -10], [5, 6.8, -12]].map(([x, y, z], i) => {
    const cloud = box(1.6 + i % 2 * .7, .35, .8, tint, x, y, z);
    scene.add(cloud);
    return [cloud, x];
  });
  return ms => { for (const [cloud, x] of clouds) cloud.position.x = x + ms / 1000 * .12; };
}

/** A hovering cube. update(ms, openedMs) lifts the lid and releases sparks once opened. */
export function createGlowingCube(scene) {
  const root = new THREE.Group(), core = glowMaterial();
  root.add(box(.42, .34, .42, core, 0, 0, 0));
  const lid = box(.46, .1, .46, core, 0, .22, 0);
  root.add(lid);
  const halo = box(.66, .66, .66, new THREE.MeshBasicMaterial({
    color: 0x66eeff, transparent: true, opacity: .18, depthWrite: false, blending: THREE.AdditiveBlending,
  }), 0, 0, 0);
  root.add(halo);
  const light = new THREE.PointLight(0x55eeff, 1.5, 5, 1.5);
  light.position.z = .35;
  root.add(light);
  const sparkle = new THREE.MeshBasicMaterial({color: 0xfff6a0});
  const sparks = Array.from({length: 8}, () => box(.07, .07, .07, sparkle, 0, 0, 0));
  root.add(...sparks);
  root.scale.setScalar(.8);
  scene.add(root);
  const shadow = createShadow(scene, .45);
  return (ms, openedMs, position) => {
    const open = openedMs === null ? 0 : Math.min(1, Math.max(0, (ms - openedMs) / 500));
    root.position.set(position[0], position[1] + Math.sin(ms / 400) * .05, position[2]);
    root.rotation.y = ms / 1500;
    shadow(position[0], position[2], position[1]);
    core.uniforms.time.value = ms / 1000;
    light.intensity = 1.5 + Math.sin(ms / 250) * .3 + open * 3;
    halo.scale.setScalar(1 + Math.sin(ms / 250) * .08 + open * .4);
    lid.position.y = .22 + open * .28;
    lid.rotation.z = open * .7;
    sparks.forEach((spark, i) => {
      const life = ((ms - (openedMs ?? 0)) / 900 + i / 8) % 1;
      spark.visible = open > 0;
      spark.position.set(Math.cos(i * 2.4) * .3 * life, .2 + life * .8, Math.sin(i * 2.4) * .3 * life);
    });
  };
}
