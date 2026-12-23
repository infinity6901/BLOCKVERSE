import * as THREE from './vendor/three.module.js';
export const CAST = ['Rookie','RichKid','Bestie','Villain'];
export const EXPRESSIONS = ['neutral','happy','angry','shocked','crying','talking'];
export async function loadCastActor(loader, name, {scale=0.5, base='/assets/cast/'}={}) {
  if (!CAST.includes(name)) throw new Error('Unknown cast member: '+name);
  const gltf=await loader.loadAsync(base+name+'.glb');
  const root=gltf.scene, mixer=new THREE.AnimationMixer(root);
  root.scale.setScalar(scale);
  const clips=new Map(gltf.animations.map(c=>[c.name,c]));
  const textures=new Map();
  root.traverse(o=>{if(o.isMesh){o.material=o.material.clone();if(o.material.map) textures.set('neutral',o.material.map);}});
  return {root,clips,textures,mixer,active:null,expression:'neutral'};
}
export async function setExpression(actor, loader, name, base='/assets/cast/') {
  if (!EXPRESSIONS.includes(name)) throw new Error('Unknown expression: '+name);
  if (!actor.textures.has(name)) {
    const texture=await loader.loadAsync(base+actor.root.name.split('_')[0]+'_'+name+'.png');
    texture.flipY=false; texture.colorSpace=THREE.SRGBColorSpace; texture.magFilter=THREE.NearestFilter; texture.minFilter=THREE.NearestFilter;
    actor.textures.set(name,texture);
  }
  actor.root.traverse(o=>{if(o.isMesh)o.material.map=actor.textures.get(name);});
  actor.expression=name;
}
export function sampleCastPose(actor, name, time) {
  const clip=actor.clips.get(name);
  if(!clip) throw new Error('Unknown cast animation: '+name);
  if(actor.active?.clip!==clip){actor.mixer.stopAllAction();actor.active=actor.mixer.clipAction(clip);actor.active.play();}
  actor.active.time=clip.duration>0?Math.max(0,time)%clip.duration:0;
  actor.mixer.update(0);
}
export function disposeCastActor(actor){
  actor.mixer.stopAllAction();
  actor.root.traverse(o=>{if(o.isMesh)o.material.dispose();});
  for(const texture of actor.textures.values())texture.dispose();
}
