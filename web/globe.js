// Illustrative directivity pattern. This page never requests a microphone or media.
(() => {
 const wave=document.querySelector('.signal');
 for(let s=0;s<5;s++){
  const group=document.createElement('span');
  for(let i=0;i<24;i++){
   const tick=document.createElement('i');
   const level=Math.sin((i+0.5)*Math.PI/24)**1.1*(.42+.5*Math.sin(i*12.3+i*i+s*3)**2);
   tick.style.height=(100*level*[.82,.95,1,.77,.94][s])+'%';
   group.append(tick);
  }
  wave.append(group);
 }
 const c=document.getElementById('globe'),ctx=c.getContext('2d');
 if(!ctx)return;
 const tau=2*Math.PI;
 let yaw=0,tilt=.25,start=null,frame=0;
 const pts=[];
 function normalized(a,b,c){const m=Math.hypot(a,b,c);return [a/m,b/m,c/m]}
 const lobes=[[normalized(.78,.63,.1),1.02,24],[normalized(-.65,.3,.7),.76,14],
   [normalized(-.7,-.6,-.2),.82,21],[normalized(.1,-.28,1),.43,19],
   [normalized(.42,-.8,.45),.74,30],[normalized(.25,.33,-.9),.77,17]];
 for(let i=0;i<3200;i++){
  const y=1-2*(i+.5)/3200,r=Math.sqrt(1-y*y),a=2.39996323*i;
  const x=r*Math.cos(a),z=r*Math.sin(a);
  let p=.05+.055*(Math.sin(7*x+1.6)+Math.sin(9*y+12*z)+2);
  for(const [d,amp,w] of lobes)p+=amp*Math.exp(w*(x*d[0]+y*d[1]+z*d[2]-1));
  p*=.63+.37*Math.sin(i*2.83+i*i)**2;
  pts.push([x,y,z,Math.min(1,p)]);
 }
 function line(x,y,a,b,color,width=1){
  ctx.strokeStyle=color;ctx.lineWidth=width;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(a,b);ctx.stroke();
 }
 function dot(x,y,r,color){
  ctx.beginPath();ctx.arc(x,y,r,0,tau);ctx.fillStyle=color;ctx.fill();
 }
 function draw(){
  frame=0;
  let scale=Math.min(2.5,window.devicePixelRatio||1)*c.clientWidth/600;
  if(!scale)return;
  if(c.width!==Math.round(600*scale)||c.height!==Math.round(510*scale)){
   c.width=Math.round(600*scale);c.height=Math.round(510*scale);
  }
  ctx.setTransform(scale,0,0,scale,300*scale,254*scale);
  ctx.clearRect(-300,-254,600,510);
  const glow=ctx.createRadialGradient(0,0,25,0,0,252);
  glow.addColorStop(0,'#1c5e5b');glow.addColorStop(.64,'#10373790');glow.addColorStop(1,'#113b3a00');
  ctx.fillStyle=glow;ctx.fillRect(-255,-252,510,504);
  const ca=Math.cos(yaw),sa=Math.sin(yaw),ct=Math.cos(tilt),st=Math.sin(tilt);
  function project(x,y,z){
   const b=z*ca-x*sa;
   return [x*ca+z*sa,b*st-y*ct,y*st+b*ct];
  }
  for(let i=0;i<120;i++){
   let x=Math.cos(i*tau/120),y=Math.sin(i*tau/120),d=i%10===0?12:4;
   line(229*x,229*y,(229-d)*x,(229-d)*y,i%10===0?'#638993':'#2e5056',1.2);
  }
  for(const s of [-1,1]){
   line(241*s,0,270*s,0,'#37636a');line(0,235*s,0,248*s,'#37636a');
  }
  const lines=pts.map(([x,y,z,p])=>[...project(x,y,z),p]).sort((a,b)=>a[2]-b[2]);
  for(const front of [false,true]){
   for(const [x,y,z,p] of lines){
    if((z>=0)!==front)continue;
    let end=130+90*p, a=.28+.64*Math.abs(z);
    const hot=p>.52;
    const style=hot?'255,175,100':p>.29?'100,242,196':'80,192,185';
    ctx.globalAlpha=front?1:.32;
    line(x*105,y*105,x*end,y*end,'rgba('+style+','+(a*(.27+.63*p))+')',p>.6?1.5:1);
    dot(x*end,y*end,.9+1.12*p,'rgba('+style+','+Math.min(1,.32+a)+')');
   }
   ctx.globalAlpha=1;
   function ring(f,r,accent){
    ctx.beginPath();let drawing=false;
    for(let i=0;i<=200;i++){
     const [x,y,z]=project(...f(tau*i/200));
     if((z>=0)!==front){drawing=false;continue}
     if(!drawing)ctx.moveTo(x*r,y*r);else ctx.lineTo(x*r,y*r);
     drawing=true;
    }
    ctx.lineWidth=accent?1.4:.8;ctx.strokeStyle=accent?(front?'#9df8dbbf':'#7fbdb74f'):(front?'#91dac480':'#70aaac50');ctx.stroke();
   }
   for(let i=-4;i<=4;i++){
    let a=i*Math.PI/10;
    ring(t=>[Math.cos(t)*Math.cos(a),Math.sin(a),Math.sin(t)*Math.cos(a)],104,i===0);
   }
   for(let i=0;i<10;i++){
    let a=i*Math.PI/10;
    ring(t=>[Math.cos(t)*Math.cos(a),Math.sin(t),Math.cos(t)*Math.sin(a)],104,false);
   }
   ring(t=>[Math.cos(t),0,Math.sin(t)],251,true);
   if(!front){
    const fill=ctx.createRadialGradient(-32,-26,1,0,0,104);
    fill.addColorStop(0,'#174448cc');fill.addColorStop(.9,'#0c282dd9');fill.addColorStop(1,'#1e575aaf');
    dot(0,0,104,fill);
   }
  }
  for(const [x,y,z,txt] of [[0,0,1,'0°'],[-1,0,0,'+90°'],[1,0,0,'−90°'],[0,0,-1,'180°']]){
   const [u,v,w]=project(x,y,z); if(Math.abs(w)>.92) continue;
   const px=u*251,py=v*251;
   dot(px,py,4,'#a4f5d2');ctx.font='14px Consolas, monospace';ctx.textAlign='center';
   ctx.fillStyle='#bad5d5';ctx.fillText(txt,px,py-13);
  }
  const [u,v]=project(...lobes[0][0]);
  line(0,0,208*u,208*v,'#ffb675b0',1.25);
  dot(0,0,6,'#ffb67548');dot(0,0,2.8,'#ffcf97');
  dot(u*208,v*208,11,'#ffae6440');dot(u*208,v*208,5.5,'#ffb675');
 }
 function refresh(){if(!frame)frame=requestAnimationFrame(draw)}
 const clamp=t=>Math.max(-1.3,Math.min(1.3,t));
 c.onpointerdown=e=>{if(!e.isPrimary)return;start=[e.clientX,e.clientY,yaw,tilt];c.setPointerCapture(e.pointerId)};
 c.onlostpointercapture=()=>{start=null};
 c.onpointermove=e=>{
  if(!start||!e.isPrimary)return;
  yaw=start[2]+(e.clientX-start[0])*5/c.clientWidth;tilt=clamp(start[3]+(e.clientY-start[1])*4/c.clientWidth);refresh();
 };
 c.onkeydown=e=>{
  if(!['Home','ArrowUp','ArrowDown','ArrowRight','ArrowLeft'].includes(e.key))return;
  e.preventDefault();
  if(e.key==='Home'){yaw=0;tilt=.25}
  else if(e.key==='ArrowLeft'||e.key==='ArrowRight')yaw+=(e.key==='ArrowRight' ? .2 : -.2);
  else tilt=clamp(tilt+(e.key==='ArrowUp'?-.15:.15));
  refresh();
 };
 c.ondblclick=()=>{yaw=0;tilt=.25;refresh()};
 new ResizeObserver(refresh).observe(c);refresh();
})();
