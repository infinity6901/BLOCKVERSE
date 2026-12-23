const canvas = document.querySelector('#stage');
const ctx = canvas.getContext('2d');
const status = document.querySelector('#status');
const play = document.querySelector('#play');
let scene, epoch, frame;
function rect(x,y,w,h,color){ctx.fillStyle=color;ctx.fillRect(x,y,w,h);}
function actorAt(actor,t){
 let x=actor.x*360,y=440,action='idle';
 for(const item of actor.actions){
  if(t>=item.end&&item.type==='walk') x+=55;
  if(t>=item.start&&t<item.end){action=item.type;const p=(t-item.start)/(item.end-item.start);if(action==='walk')x+=55*p;if(action==='jump')y-=Math.sin(p*Math.PI)*90;break;}
 }
 return {x,y,action};
}
function draw(now){
 const t=Math.min((now-epoch)/1000,scene.duration);
 rect(0,0,360,640,'#8ed8fa');rect(0,500,360,140,'#52994d');
 for(const actor of scene.actors){
  const {x,y,action}=actorAt(actor,t);const swing=action==='wave'?Math.sin(t*12)*12:0;
  rect(x-24,y-90,48,42,'#e9b98d');rect(x-25,y-48,50,54,'#287bb8');
  rect(x-25,y+6,20,44,'#38466d');rect(x+5,y+6,20,44,'#38466d');
  rect(x-40,y-45,15,45,'#e9b98d');rect(x+25,y-45+swing,15,45,'#e9b98d');
  rect(x-14,y-75,6,6,'#202020');rect(x+8,y-75,6,6,'#202020');
 }
 status.textContent=scene.title+' · '+t.toFixed(1)+'s';
 if(t<scene.duration)frame=requestAnimationFrame(draw);
}
play.addEventListener('click',()=>{cancelAnimationFrame(frame);epoch=performance.now();frame=requestAnimationFrame(draw);});
try{const response=await fetch('../examples/demo.json');if(!response.ok)throw Error('Scene request failed');scene=await response.json();play.disabled=false;play.click();}catch(error){status.textContent='Could not load scene: '+error.message;}
