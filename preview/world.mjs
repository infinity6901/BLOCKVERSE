import * as THREE from './vendor/three.module.js';
import {noiseTexture, faceTexture} from './textures.mjs';

const SKIN = 0xe9b98d;
let grain;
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
  const root = new THREE.Group(), skin = lambert(SKIN), hairMaterial = lambert(hair, grain);
  root.add(box(.8, .9, .4, lambert(shirt, grain), 0, 1.35, 0));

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
  const legs = lambert(0x38466d, grain);
  const leftLeg = joint(-.22, .9, box(.3, .9, .35, legs, 0, -.45, 0));
  const rightLeg = joint(.22, .9, box(.3, .9, .35, legs, 0, -.45, 0));
  root.add(arm, otherArm, leftLeg, rightLeg);
  root.userData = {arm, leftLeg, rightLeg, head, face};
  return root;
}

export function applyExpression(root, expression = 'neutral', mouth = 0, blink = false) {
  root.userData.face.material.map = faceTexture(expression, mouth, blink);
}

export function createWorld(scene) {
  scene.add(new THREE.HemisphereLight(0xffffff, 0x556644, 2));
  const light = new THREE.DirectionalLight(0xffffff, 2);
  light.position.set(5, 8, 5);
  scene.add(light);
  scene.add(box(20, .2, 12, lambert(0x52994d, noiseTexture(3, 70, 20, 12)), 0, -.1, 0));
  const dirt = lambert(0x8b7657, noiseTexture(11, 70));
  for (let i = 0; i < 5; i++) scene.add(box(1, 1 + i * .2, 1, dirt, -4 + i * 2, .5 + i * .1, -3));
}

/** Returns update(ms), which drifts the clouds. */
export function createClouds(scene) {
  const white = new THREE.MeshBasicMaterial({color: 0xffffff});
  const clouds = [[-3.5, 6.2, -9], [1.8, 5.1, -11], [-.5, 7.6, -10], [5, 6.8, -12]].map(([x, y, z], i) => {
    const cloud = box(1.6 + i % 2 * .7, .35, .8, white, x, y, z);
    scene.add(cloud);
    return [cloud, x];
  });
  return ms => { for (const [cloud, x] of clouds) cloud.position.x = x + ms / 1000 * .12; };
}

/** A hovering cube. update(ms, openedMs) lifts the lid and releases sparks once opened. */
export function createGlowingCube(scene) {
  const root = new THREE.Group(), cyan = new THREE.MeshBasicMaterial({color: 0x5ff4ff});
  root.add(box(.42, .34, .42, cyan, 0, 0, 0));
  const lid = box(.46, .1, .46, new THREE.MeshBasicMaterial({color: 0xbafcff}), 0, .22, 0);
  root.add(lid);
  const halo = box(.66, .66, .66, new THREE.MeshBasicMaterial({
    color: 0x66eeff, transparent: true, opacity: .18, depthWrite: false, blending: THREE.AdditiveBlending,
  }), 0, 0, 0);
  root.add(halo);
  const sparkle = new THREE.MeshBasicMaterial({color: 0xfff6a0});
  const sparks = Array.from({length: 8}, () => box(.07, .07, .07, sparkle, 0, 0, 0));
  root.add(...sparks);
  root.scale.setScalar(.8);
  scene.add(root);
  return (ms, openedMs, position) => {
    const open = openedMs === null ? 0 : Math.min(1, Math.max(0, (ms - openedMs) / 500));
    root.position.set(position[0], position[1] + Math.sin(ms / 400) * .05, position[2]);
    root.rotation.y = ms / 1500;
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
