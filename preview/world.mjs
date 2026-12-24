import * as THREE from './vendor/three.module.js';
function box(w,h,d,color,x,y,z){const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),new THREE.MeshStandardMaterial({color}));mesh.position.set(x,y,z);return mesh;}
export function createActor(shirt=0x287bb8){
 const root=new THREE.Group();
 root.add(box(.8,.9,.4,shirt,0,1.35,0));
 root.add(box(.65,.65,.5,0xe9b98d,0,2.1,0));
 const eyes=[];
 for(const x of [-.16,.16]){const eye=box(.10,.12,.04,0x202020,x,2.16,.26);root.add(eye);eyes.push(eye);}
 root.userData.eyes=eyes;
 const mouth=box(.22,.04,.04,0x5a2a27,0,1.94,.26);root.add(mouth);root.userData.mouth=mouth;
 const arm=new THREE.Group();arm.position.set(.52,1.75,0);arm.add(box(.22,.8,.3,0xe9b98d,0,-.4,0));root.add(arm);
 root.add(box(.22,.8,.3,0xe9b98d,-.52,1.35,0));
 const leftLeg=new THREE.Group(),rightLeg=new THREE.Group();
 for(const [leg,x] of [[leftLeg,-.22],[rightLeg,.22]]){leg.position.set(x,.9,0);leg.add(box(.3,.9,.35,0x38466d,0,-.45,0));root.add(leg);}
 root.userData={...root.userData,arm,leftLeg,rightLeg};return root;
}
export function createWorld(scene){
 scene.add(new THREE.HemisphereLight(0xffffff,0x556644,2));
 const light=new THREE.DirectionalLight(0xffffff,2);light.position.set(5,8,5);scene.add(light);
 scene.add(box(20,.2,12,0x52994d,0,-.1,0));
 for(let i=0;i<5;i++)scene.add(box(1,1+i*.2,1,0x8b7657,-4+i*2,.5+i*.1,-3));
}

export function applyExpression(root, expression='neutral'){
 const eyes=root.userData.eyes||[];
 for(const [i,eye] of eyes.entries()){
  eye.scale.y=expression==='shocked'?1.7:expression==='happy'?.55:expression==='sad'?.75:1;
  eye.rotation.z=expression==='angry'?(i===0?-.35:.35):expression==='sad'?(i===0?.2:-.2):0;
 }
}
