'use strict';
(() => {
 const rad=Math.PI/180,clamp=(x,l,h)=>Math.max(l,Math.min(h,x));
 const polar=(u,v)=>[Math.sin(u)*Math.cos(v),Math.sin(v),Math.cos(u)*Math.cos(v)];
 const angles=([y,z,x])=>[Math.round(Math.atan2(y,x)/rad),Math.round(Math.asin(clamp(z,-1,1))/rad)];
 const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
 const cardinals=[[0,0,1],[0,0,-1],[1,0,0],[-1,0,0],[0,1,0],[0,-1,0]];
 const labels=['Вперёд','Назад','Лево','Право','Верх','Низ'];
 const rays=[...cardinals,...Array.from({length:314},(_,i)=>polar(i*2.39996323,Math.asin((i+.5)/157-1)))];
 const direction=(u,v)=>[Math.abs(u)<1?'Вперёд':Math.abs(u)>179?'Назад':Math.abs(u)+'° '+(u>0?'влево':'вправо'),
  v===0?'горизонт':Math.abs(v)+'° '+(v>0?'вверх':'вниз')];
 const template=
 '<div class="af-stage">'+
 '<div class="af-caption"><strong>Звуковое поле</strong><span id="afRms">— дБFS</span></div>'+
 '<canvas id="afGlobe" tabindex="0" role="img" aria-label="Сфера направлений. Перетащите для вращения вида. Стрелки меняют направление прослушивания."></canvas>'+
 '<div class="af-scale" id="afScale"><span>−78</span><i></i><span>−48</span><i></i><span>−24</span><i></i><span>0 дБFS</span></div>'+
 '<label class="af-zoom"><input type="checkbox" id="afZoom"> Увеличить иглы · +24 дБ на шкале</label>'+
 '</div><div class="af-tools"><div class="af-row"><b id="afPeak">Начните воспроизведение</b>'+
 '<button type="button" id="afAim" disabled>На пик</button></div>'+
 '<div class="af-levels"><span>Пик <b id="afPeakLevel">—</b></span><span>По оси <b id="afAxial">—</b></span></div>'+
 '<label class="af-range">Азимут <span id="afYawText"></span><input aria-label="Азимут" type="range" min="-180" max="180" value="0" id="afYaw"></label>'+
 '<label class="af-range">Высота <span id="afPitchText"></span><input aria-label="Высота" type="range" min="-90" max="90" value="0" id="afPitch"></label>'+
 '<label class="af-range af-focus">Конус <span id="afWidthText"></span><input aria-label="Полная ширина конуса" type="range" min="30" max="360" step="5" value="360" id="afWidth"></label>'+
 '<label class="af-range af-focus">За конусом <span id="afDepthText"></span><input aria-label="Ослабление вне конуса" type="range" min="0" max="30" value="18" id="afDepth"></label>'+
 '<div class="af-row"><span id="afState"></span><button type="button" id="afReset">Сброс</button></div>'+
 '<details><summary>Как читать сферу</summary><p>Длина и цвет игл показывают оценку уровня до фокусировки. Вверху указан общий среднеквадратичный уровень входа. «Пик» показывает самую сильную иглу, «По оси» — ближайшую к центру конуса. В паузе сохраняется последний замер.</p>'+
 '<p>Перетаскивайте сферу, чтобы осмотреть её. Щелчок по ближней стороне задаёт направление прослушивания. Янтарная метка указывает центр конуса. «На пик» один раз наводит его на максимум.</p>'+
 '<p>Ширина задаёт полный угол с мягкими краями. Ослабление зависит от уверенности в направлении. Эхо и несколько звуков на одной частоте могут проходить вместе. Изменения действуют только в плеере.</p></details>'+
 '</div>';
 window.AtlasField=class {
  constructor(output,{row,aim,playing,scale=()=>1,always=false}){
   this.output=output;output.field=this;
   this.aim=aim;this.playing=playing;this.scale=scale;
   this.open=false;this.version=0;this.orbit=[-143,22];
   this.levels=new Float64Array(rays.length);
   const button=this.toggle=document.createElement('button');
   button.id='afToggle';button.type='button';button.textContent='Звуковое поле';
   button.setAttribute('aria-expanded','false');button.setAttribute('aria-controls','afPanel');
   output.host.append(button);
   const panel=this.panel=document.createElement('div');
   panel.id='afPanel';panel.hidden=true;panel.innerHTML=template;row.after(panel);
   const $=this.$=key=>panel.querySelector('#af'+key);
   this.canvas=$('Globe');this.ctx=this.canvas.getContext('2d');
   button.onclick=()=>this.show(!this.open);
   $('Yaw').oninput=$('Pitch').oninput=()=>aim(+$('Yaw').value,+$('Pitch').value);
   $('Width').oninput=$('Depth').oninput=()=>this.update();
   $('Zoom').onchange=()=>this.update();
   $('Reset').onclick=()=>{
    this.orbit=[-143,22];$('Width').value=360;$('Depth').value=18;$('Zoom').checked=false;
    aim(0,0);this.update();
   };
   $('Aim').onclick=()=>{if(this.best)aim(...angles(this.best))};
   this.gestures();
   new ResizeObserver(()=>this.draw()).observe(this.canvas);
   if(always){button.hidden=true;this.show(true)}
  }
  show(open){
   const o=this.output;
   this.open=open;this.toggle.setAttribute('aria-expanded',String(open));this.panel.hidden=!open;

   this.attach();
   if(o.mode==='stereo'&&o.previewStereo&&!o.viewActive)o.change();
  }
  clear(){
   const $=this.$;
   this.levels.fill(0);this.best=null;this.energy=0;
   $('Rms').textContent='— дБFS';$('Aim').disabled=true;
   $('Peak').textContent=this.output.sourceNotice||'Начните воспроизведение';

   this.update();
  }
  async attach(){
   const o=this.output,v=++this.version;
   this.processor?.dispose();this.processor=null;
   this.failure='';o.graph?.insert(null);
   this.clear();
   if(!this.open||!o.graph)return;
   const fail=()=>{
    if(this.version!==v)return;
    o.graph.insert(null);this.processor?.dispose();this.processor=null;
    this.failure='Анализ недоступен. Попробуйте Chrome или Edge.';this.update();
   };
   try{
    const p=await atlasProcessor(o.ac,b=>{if(v===this.version&&this.playing()&&!o.sourceNotice)this.read(b)},fail);
    if(v!==this.version){p.dispose();return}
    this.processor=p;this.update();o.graph.insert(p.node);
   }catch{fail()}
  }
  update(){
   if(!this.open)return;
   const $=this.$,o=this.output,[u,v]=o.orientation;
   this.axis=polar(u*rad,v*rad);
   this.boost=$('Zoom').checked?24:0;
   $('Scale').querySelectorAll('span').forEach((el,i)=>{
    el.textContent=String([-78,-48,-24,0][i]-this.boost).replace('-','−')+(i===3?' дБFS':'');
   });
   const problem=this.failure||o.sourceNotice||(!o.graph?'Аудиовыход недоступен':'');
   const disabled=o.channels!==2||!!problem;

   $('Width').disabled=disabled;$('Depth').disabled=disabled||+$('Width').value===360;
   $('Yaw').value=u;$('Pitch').value=v;
   const [heading,height]=direction(Math.round(u),Math.round(v));
   $('YawText').textContent=heading;$('PitchText').textContent=height;
   const width=this.width=disabled?360:+$('Width').value,depth=this.depth=+$('Depth').value;
   $('WidthText').textContent=width===360?'Вся сфера · 360°':width+'°';
   $('DepthText').textContent=width===360||!depth?'Без ослабления':'до −'+depth+' дБ';
   $('State').textContent=problem||(o.channels===6?'Фокус доступен в стерео и наушниках':
    width===360||!depth?'Щелчок задаёт направление':'Мягкий фокус · только в плеере');
   this.processor?.settings({width,depth,axis:this.axis});
   this.draw();
  }
  read(b){
   const $=this.$;
   let energy=0,diffuse=0;
   const value=new Float64Array(rays.length);
   for(let j=0;j<b.length;j+=4){
    const y=b[j],z=b[j+1],x=b[j+2],e=b[j+3];
    if(e<1e-14)continue;
    const strength=Math.sqrt(y*y+z*z+x*x);
    energy+=e;diffuse+=Math.max(0,e-strength);
    if(strength<1e-14)continue;
    const d=[y/strength,z/strength,x/strength];
    for(let i=0;i<rays.length;i++){
     let a=dot(d,rays[i]);
     if(a<.68)continue;
     // Quarter-power footprint around the estimated arrival. Overlapping
     // needles form a smoothed display, not independent channel meters.
     a*=a;a*=a;a*=a;a*=a;
     value[i]+=strength*a*a;
    }
   }
   const scale=this.scale()**2;
   let max=0,peak=0;
   for(let i=0;i<value.length;i++){
    const raw=(value[i]+diffuse/rays.length)*scale;
    const s=this.levels[i]+(raw-this.levels[i])*(raw>this.levels[i] ? .74 : .30);
    this.levels[i]=s;
    if(s>max){peak=i;max=s}
   }
   this.energy=energy*scale;
   this.best=max>1e-10&&energy>1e-12&&diffuse<energy*.94?rays[peak]:null;
   $('Aim').disabled=!this.best;
   $('Rms').textContent=this.energy>1e-12?(10*Math.log10(this.energy)).toFixed(1).replace('.',',')+' дБFS':'−∞ дБFS';
   $('Peak').textContent=this.best?'Пик · '+direction(...angles(this.best)).join(' · '):energy<1e-12?'Тишина':'Рассеянный звук';
   this.draw();
  }
  gestures(){
   const c=this.canvas;
   let drag;
   c.onpointerdown=e=>{
    if(e.button!==0)return;
    c.setPointerCapture(e.pointerId);
    drag={x:e.clientX,y:e.clientY,view:this.orbit};
   };
   c.onpointermove=e=>{
    if(!drag)return;
    const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
    if(Math.hypot(dx,dy)>4)drag.moved=true;
    if(!drag.moved)return;
    this.orbit=[drag.view[0]-dx*.58,clamp(drag.view[1]+dy*.58,-85,85)];this.draw();
   };
   c.onlostpointercapture=c.onpointercancel=()=>{drag=null};
   c.onpointerup=e=>{
    if(!drag||drag.moved||!this.view){drag=null;return}
    drag=null;
    const {R,U,F,r,cx,cy}=this.view,rect=c.getBoundingClientRect();
    let x=(e.clientX-rect.left-cx)/r,y=-(e.clientY-rect.top-cy)/r;
    const m=Math.hypot(x,y);
    if(m>1.18)return;
    if(m>1){x/=m;y/=m}
    const z=Math.sqrt(Math.max(0,1-x*x-y*y));
    this.aim(...angles(F.map((a,i)=>a*z+R[i]*x+U[i]*y)));
   };
   c.onkeydown=e=>{
    if(!e.key.startsWith('Arrow'))return;
    e.preventDefault();e.stopPropagation();
    const [u,v]=this.output.orientation;
    this.aim(clamp(u+(e.key==='ArrowLeft'?5:e.key==='ArrowRight'?-5:0),-180,180),
      clamp(v+(e.key==='ArrowUp'?5:e.key==='ArrowDown'?-5:0),-90,90));
   };
  }
  draw(){
   if(!this.open||!this.axis)return;
   let closest=-2,level=0,max=0;
   for(let i=0;i<rays.length;i++){
    const d=dot(this.axis,rays[i]);
    if(d>closest){closest=d;level=this.levels[i]}
    max=Math.max(max,this.levels[i]);
   }
   const db=x=>x>1e-12?(10*Math.log10(x)).toFixed(1).replace('.',',')+' дБFS':'—';
   this.$('PeakLevel').textContent=this.best?db(max):'—';
   this.$('Axial').textContent=db(level);
   const c=this.canvas,g=this.ctx,w=c.clientWidth,h=c.clientHeight;
   if(w<10||h<10)return;
   const dpr=Math.min(2,window.devicePixelRatio||1);
   if(c.width!==Math.round(w*dpr)||c.height!==Math.round(h*dpr)){
    c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);
   }
   g.setTransform(dpr,0,0,dpr,0,0);g.clearRect(0,0,w,h);
   const cx=w/2,cy=h/2,r=Math.min(h*.424,w*.386);
   const basis=([u,v])=>({R:polar(u*rad+Math.PI/2,0),U:polar(u*rad,v*rad+Math.PI/2),F:polar(u*rad,v*rad)});
   const {R,U,F}=this.view={...basis(this.orbit),r,cx,cy};
   const xyz=(d,s=1)=>[cx+r*s*dot(d,R),cy-r*s*dot(d,U),dot(d,F)];
   const point=(x,y,radius,fill)=>{g.beginPath();g.arc(x,y,radius,0,2*Math.PI);g.fillStyle=fill;g.fill()};
   const line=(x,y,a,b,color,size=1)=>{
    g.strokeStyle=color;g.lineWidth=size;g.beginPath();g.moveTo(x,y);g.lineTo(a,b);g.stroke();
   };
   const dark=g.createRadialGradient(cx-r*.27,cy-r*.38,0,cx,cy,r);
   dark.addColorStop(0,'#1b4753');dark.addColorStop(1,'#0c2431');
   point(cx,cy,r,dark);g.strokeStyle='#4b808d';g.lineWidth=.9;g.stroke();
   const curve=(fn,front,color,width)=>{
    g.beginPath();g.lineWidth=width;g.strokeStyle=color;
    let visible=false;
    for(let i=0;i<=96;i++){
     const [a,b,z]=xyz(fn(i*Math.PI/48));
     if((z>=0)!==front){visible=false;continue}
     if(visible)g.lineTo(a,b);else g.moveTo(a,b);
     visible=true;
    }
    g.stroke();
   };
   const cone=basis(angles(this.axis)),alpha=this.width*.5*rad;
   const edge=t=>this.axis.map((e,i)=>e*Math.cos(alpha)+Math.sin(alpha)*(cone.R[i]*Math.cos(t)+cone.U[i]*Math.sin(t)));
   const levels=this.levels;
   const hue=t=>t<.22?'#61b0c9':t<.44?'#39d8d1':t<.69?'#86f5b0':t<.87?'#ffe593':'#ff9b6b';
   for(const front of [false,true]){
    const grid=front?'#92dcdf39':'#80c6df1b';
    for(let a=-60;a<=60;a+=30)curve(t=>polar(t,a*rad),front,grid,a===0?1.35:.7);
    for(let a=0;a<180;a+=30)curve(t=>polar(a*rad,t),front,grid,.7);
    if(this.width<360&&this.depth){
     g.setLineDash(front?[]:[4,4]);
     curve(edge,front,front?'#ffc078':'#ffbd6b88',front?1.8:1.25);g.setLineDash([]);
    }
    for(let i=0;i<rays.length;i++){
     const d=rays[i],z=dot(d,F);if((z>=0)!==front)continue;
     const t=clamp(1+(this.boost+10*Math.log10(levels[i]+1e-14))/78,0,1);
     if(!t)continue;
     const size=.06+.94*Math.sqrt(t);
     const [x,y]=xyz(d,size),color=hue(t);
     g.globalAlpha=(front ? .92 : .42)*(.39+.61*t);
     line(cx,cy,x,y,color,front?1.35:1);
     g.globalAlpha=front?1:.52;point(x,y,front?1.7:1.2,color);
    }
    g.globalAlpha=1;
   }
   const [x,y,z]=xyz(this.axis);
   g.setLineDash(z<0?[3,4]:[5,3]);line(cx,cy,x,y,'#ffc079',1.45);g.setLineDash([]);
   point(cx,cy,3.8,'#e1fff9');point(x,y,5,'#ffc079');point(x,y,2,'#203c40');
   g.font='500 11px "Segoe UI",sans-serif';g.textAlign='center';g.textBaseline='middle';
   const positions=[];
   cardinals.forEach((d,i)=>{
    const [a,b,depth]=xyz(d);
    let [tx,ty]=xyz(d,1.14);
    tx=clamp(tx,25,w-25);ty=clamp(ty,8,h-8);
    if(positions.some(([px,py])=>Math.abs(tx-px)<36&&Math.abs(ty-py)<13))return;
    positions.push([tx,ty]);
    point(a,b,1.9,'#a8cbd3');g.strokeStyle='#0d2530';g.lineWidth=3.5;
    g.strokeText(labels[i],tx,ty);
    g.fillStyle=depth>0?'#d7f0f3':'#9abac3';g.fillText(labels[i],tx,ty);
   });
  }
 };
})();
