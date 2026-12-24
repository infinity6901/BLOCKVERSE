/** Shaders and soft effects. Animation takes time as an argument, so renders stay repeatable. */
import * as THREE from './vendor/three.module.js';

export const MOODS = {
  day: {top: 0x4fa8ea, horizon: 0xcdeefb, sun: 0xffffff, sunPower: 2, sky: 0xffffff, ground: 0x556644, fill: 2, cloud: 0xffffff},
  sunset: {top: 0x4b4a8f, horizon: 0xffb27a, sun: 0xffb066, sunPower: 2.4, sky: 0xffd9c0, ground: 0x5a4050, fill: 1.6, cloud: 0xffd2b8},
  night: {top: 0x070b24, horizon: 0x27346b, sun: 0x9db4ff, sunPower: 1.3, sky: 0x8fa2e0, ground: 0x20243a, fill: 1.3, cloud: 0x6a75a8},
};

export function createSky(scene, mood) {
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: {top: {value: new THREE.Color(mood.top)}, horizon: {value: new THREE.Color(mood.horizon)}},
    vertexShader: `varying vec3 direction;
      void main() {
        direction = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `uniform vec3 top; uniform vec3 horizon; varying vec3 direction;
      void main() {
        float height = clamp(normalize(direction).y * 2.6, 0.0, 1.0);
        gl_FragColor = vec4(mix(horizon, top, height), 1.0);
        #include <colorspace_fragment>
      }`,
  });
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(70, 24, 12), material));
  scene.fog = new THREE.Fog(mood.horizon, 14, 42);
}

/** Adds rim light and darkened block edges to a Lambert material, with no extra draw calls. */
export function outline(material) {
  material.defines = {...material.defines, USE_UV: ''};
  material.onBeforeCompile = shader => {
    shader.fragmentShader = shader.fragmentShader.replace('#include <opaque_fragment>', `
      vec2 border = min(vUv, 1.0 - vUv);
      outgoingLight *= mix(0.68, 1.0, smoothstep(0.0, 0.055, min(border.x, border.y)));
      float rim = pow(1.0 - abs(dot(normal, normalize(vViewPosition))), 3.0);
      outgoingLight += diffuseColor.rgb * rim * 0.9;
      #include <opaque_fragment>`);
  };
  return material;
}

let blob;
export function createShadow(scene, radius) {
  if (!blob) {
    const size = 32, pixels = new Uint8Array(size * size * 4);
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      const r = Math.hypot(x + .5 - size / 2, y + .5 - size / 2) / (size / 2);
      pixels.set([0, 0, 0, Math.round(150 * Math.max(0, 1 - r * r))], (y * size + x) * 4);
    }
    blob = new THREE.DataTexture(pixels, size, size);
    blob.magFilter = blob.minFilter = THREE.LinearFilter;
    blob.needsUpdate = true;
  }
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(radius * 2, radius * 1.4),
    new THREE.MeshBasicMaterial({map: blob, transparent: true, depthWrite: false}));
  shadow.rotation.x = -Math.PI / 2;
  scene.add(shadow);
  /** height above ground shrinks the shadow. */
  return (x, z, height = 0) => {
    shadow.position.set(x, .012, z);
    shadow.scale.setScalar(1 / (1 + Math.max(0, height) * .6));
  };
}

export function glowMaterial() {
  return new THREE.ShaderMaterial({
    uniforms: {time: {value: 0}},
    vertexShader: `varying vec2 point;
      void main() {
        point = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `uniform float time; varying vec2 point;
      void main() {
        float r = distance(point, vec2(0.5));
        float wave = 0.5 + 0.5 * sin(r * 26.0 - time * 5.0);
        vec3 colour = mix(vec3(0.05, 0.55, 0.85), vec3(0.75, 1.0, 1.0),
                          clamp(1.0 - r * 1.8 + wave * 0.3, 0.0, 1.0));
        gl_FragColor = vec4(colour, 1.0);
        #include <colorspace_fragment>
      }`,
  });
}
