import * as THREE from './vendor/three.module.js';
function box(w,h,d,color,x,y,z){const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),new THREE.MeshStandardMaterial({color}));mesh.position.set(x,y,z);return mesh;}
export function createActor(){
 const root=new THREE.Group();
 root.add(box(.8,.9,.4,0x287bb8,0,1.35,0));
 root.add(box(.65,.65,.5,0xe9b98d,0,2.1,0));
 const arm=new THREE.Group();arm.position.set(.52,1.75,0);arm.add(box(.22,.8,.3,0xe9b98d,0,-.4,0));root.add(arm);
 root.add(box(.22,.8,.3,0xe9b98d,-.52,1.35,0));
 const leftLeg=new THREE.Group(),rightLeg=new THREE.Group();
 for(const [leg,x] of [[leftLeg,-.22],[rightLeg,.22]]){leg.position.set(x,.9,0);leg.add(box(.3,.9,.35,0x38466d,0,-.45,0));root.add(leg);}
 root.userData={arm,leftLeg,rightLeg};return root;
}
export function createWorld(scene){
 scene.add(new THREE.HemisphereLight(0xffffff,0x556644,2));
 const light=new THREE.DirectionalLight(0xffffff,2);light.position.set(5,8,5);scene.add(light);
 scene.add(box(20,.2,12,0x52994d,0,-.1,0));
 for(let i=0;i<5;i++)scene.add(box(1,1+i*.2,1,0x8b7657,-4+i*2,.5+i*.1,-3));
}
