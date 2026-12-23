import * as THREE from './vendor/three.module.js';
import {sampleActor} from './timeline.mjs';
import {createActor,createWorld} from './world.mjs';
const canvas=document.querySelector('#stage'),status=document.querySelector('#status'),play=document.querySelector('#play');
let renderer,scene,camera,data,actors=[],epoch,frame;
function draw(now){
 const t=Math.min((now-epoch)/1000,data.duration);
 for(const [spec,rig] of actors){
  const s=sampleActor(spec,t);rig.position.set(s.x,0,s.z);
  rig.position.y=s.jump;rig.userData.arm.rotation.z=s.wave;
  rig.userData.leftLeg.rotation.x=s.stride;rig.userData.rightLeg.rotation.x=-s.stride;
 }
 renderer.render(scene,camera);status.textContent=data.title+' · '+t.toFixed(1)+'s';
 if(t<data.duration)frame=requestAnimationFrame(draw);
}
play.addEventListener('click',()=>{cancelAnimationFrame(frame);epoch=performance.now();frame=requestAnimationFrame(draw);});
try{
 const response=await fetch('../examples/demo.json');if(!response.ok)throw Error('Scene request failed');data=await response.json();
 renderer=new THREE.WebGLRenderer({canvas,antialias:true});renderer.setSize(360,640,false);
 scene=new THREE.Scene();scene.background=new THREE.Color(0x8ed8fa);
 camera=new THREE.PerspectiveCamera(45,360/640,0.1,100);camera.position.set(0,4,12);camera.lookAt(0,1,0);
 createWorld(scene);
 actors=data.actors.map(spec=>{const rig=createActor();scene.add(rig);return [spec,rig];});
 play.disabled=false;play.click();
}catch(error){status.textContent='Preview unavailable: '+error.message;}
