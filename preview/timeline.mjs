export function sampleActor(actor,t){
 let x=(actor.x-.5)*8,jump=0,wave=0,stride=0;
 for(const a of actor.actions){
  const elapsed=Math.max(0,Math.min(a.end-a.start,t-a.start));
  const p=elapsed/(a.end-a.start);
  if(a.type==='walk')x+=1.5*p;
  if(t>=a.start&&t<a.end){
   if(a.type==='jump')jump=Math.sin(Math.PI*p)*1.2;
   if(a.type==='wave')wave=Math.sin(p*Math.PI*8)*.7;
   if(a.type==='walk')stride=Math.sin(p*Math.PI*8)*.6;
   break;
  }
 }
 return {x,z:0,jump,wave,stride};
}
