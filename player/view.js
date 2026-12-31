'use strict';
// A rectilinear camera inside a monoscopic equirectangular panorama.
// Positive yaw is left (AmbiX Y), positive pitch is up (AmbiX Z).
(() => {
 const rad=Math.PI/180,tau=Math.PI*2;
 const clamp=(v,l,h)=>Math.max(l,Math.min(h,v));
 const wrap=a=>a>=-180&&a<=180?a:((a+180)%360+360)%360-180;
 const projection=(yaw,pitch,fov)=>{
  const t=Math.tan(fov*rad/2),s=Math.sin(pitch*rad),c=Math.cos(pitch*rad);
  return (a,b)=>{
   const right=(a*2-1)*t,up=(1-2*b)*t*9/16,forward=c-s*up,z=s+c*up;
   return [.5-yaw/360+Math.atan2(right,forward)/tau,.5-Math.atan2(z,Math.hypot(right,forward))/Math.PI];
  };
 };
 // Exact per-pixel reprojection for picked local videos and same-origin servers.
 function graphics(c){
  const gl=c.getContext('webgl2',{alpha:false,antialias:false,preserveDrawingBuffer:true,powerPreference:'low-power'});
  if(!gl)return null;
  const program=gl.createProgram();
  function shader(type,body){
   const s=gl.createShader(type);gl.shaderSource(s,'#version 300 es\n'+body);gl.compileShader(s);
   if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
   gl.attachShader(program,s);gl.deleteShader(s);
  }
  shader(gl.VERTEX_SHADER,'out vec2 pos;void main(){pos=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);gl_Position=vec4(pos,0.,1.);}');
  shader(gl.FRAGMENT_SHADER,'precision highp float;in vec2 pos;out vec4 color;uniform sampler2D erp;uniform vec4 view;'+
   'void main(){vec2 p=pos*view.w*vec2(1.,.5625);vec2 h=vec2(view.z-view.y*p.y,p.x);float z=view.y+view.z*p.y;'+
   'vec2 uv=vec2(.5-view.x+atan(h.y,h.x)/6.28318530718,.5-atan(z,length(h))/3.14159265359);color=texture(erp,uv);}');
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const u=gl.getUniformLocation(program,'view');
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
  for(const p of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,p,gl.LINEAR);
  const limit=gl.getParameter(gl.MAX_TEXTURE_SIZE);
  let uploaded=false;
  return (video,yaw,pitch,fov,frame)=>{
   if(gl.isContextLost()||video.videoWidth>limit)throw Error('GPU limit');
   if(frame||!uploaded){
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,video);
    uploaded=true;
   }
   gl.viewport(0,0,c.width,c.height);
   gl.uniform4f(u,yaw/360,Math.sin(pitch*rad),Math.cos(pitch*rad),Math.tan(fov*rad/2));
   gl.drawArrays(gl.TRIANGLES,0,3);
  };
 }
 // Browsers prohibit reading neighbouring file:// pixels into WebGL. Use
 // display-only Canvas 2D textured triangles for these local, opaque videos.
 // Cache the map between frames. Unwrap longitudes per triangle at the seam.
 function mesh(w,h,W,H,yaw,pitch,fov){
  const project=projection(yaw,pitch,fov),out=[];
  const cell=clamp(Math.round(Math.sqrt(w)*1.6*90/fov),22,64);
  const nx=Math.max(10,2*Math.ceil(w/(2*cell))),ny=Math.ceil(nx*9/16);
  const tangent=Math.tan(fov*rad/2);
  const pole=.5-8/(9*tangent*Math.tan(pitch*rad));
  function vertex(x,y){
   const [u,v]=project(x,y);return [x*w,y*h,u,v];
  }
  function triangle(a,b,c){
   const [x0,y0]=a,[x1,y1]=b,[x2,y2]=c;
   let u=a[2],v=b[2],q=c[2];
   if(a[3]<1e-8||a[3]>1-1e-8)u=v+.5*(q-v-Math.round(q-v));
   if(b[3]<1e-8||b[3]>1-1e-8)v=u+.5*(q-u-Math.round(q-u));
   if(c[3]<1e-8||c[3]>1-1e-8)q=u+.5*(v-u-Math.round(v-u));
   const du=(v-u-Math.round(v-u))*W,dv=(b[3]-a[3])*H;
   const eu=(q-u-Math.round(q-u))*W,ev=(c[3]-a[3])*H;
   const det=du*ev-dv*eu;
   if(Math.abs(det)<1e-8)return;
   const A=((x1-x0)*ev-(x2-x0)*dv)/det,B=((y1-y0)*ev-(y2-y0)*dv)/det;
   const C=((x2-x0)*du-(x1-x0)*eu)/det,D=((y2-y0)*du-(y1-y0)*eu)/det;
   const E=x0-A*u*W-C*a[3]*H,F=y0-B*u*W-D*a[3]*H;
   // Extend the edge slightly under its neighbours to avoid AA hairlines.
   const mx=(x0+x1+x2)/3,my=(y0+y1+y2)/3;
   const d=1+Math.min(.35,2.4/Math.max(1,Math.min(Math.max(x0,x1,x2)-Math.min(x0,x1,x2),Math.max(y0,y1,y2)-Math.min(y0,y1,y2))));
   out.push(mx+(x0-mx)*d,my+(y0-my)*d,mx+(x1-mx)*d,my+(y1-my)*d,mx+(x2-mx)*d,my+(y2-my)*d,A,B,C,D,E,F);
  }
  function tile(x,y,r,b,level){
   const cx=(x+r)/2,cy=(y+b)/2;
   const a=vertex(x,y),z=vertex(r,b),p=vertex(r,y),q=vertex(x,b);
   const v=Math.min(a[3],1-a[3],z[3],1-z[3],p[3],1-p[3],q[3],1-q[3]);
   if(level<3&&v<.09/(1<<level)&&(r-x)*w>6){
    tile(x,y,cx,cy,level+1);tile(cx,y,r,cy,level+1);tile(x,cy,cx,b,level+1);tile(cx,cy,r,b,level+1);
   }else if(v<.14&&Math.abs(a[3]-z[3])>Math.abs(p[3]-q[3])){
    triangle(a,p,q);triangle(p,z,q);
   }else{triangle(a,p,z);triangle(a,z,q)}
  }
  const lines=Array.from({length:ny+1},(_,i)=>i/ny);
  if(pole>0&&pole<1){
   const i=Math.round(pole*ny);
   if(i>0&&i<ny)lines[i]=pole;
   else if(Math.abs(pole-i/ny)*h>1)lines.splice(i===0?1:ny,0,pole);
  }
  for(let j=1;j<lines.length;j++)for(let i=0;i<nx;i++)tile(i/nx,lines[j-1],(i+1)/nx,lines[j],0);
  return Float64Array.from(out);
 }
 function canvas2d(c){
  const g=c.getContext('2d',{alpha:false,desynchronized:true});
  let map,signature;
  return (video,yaw,pitch,fov)=>{
   const W=video.videoWidth,H=video.videoHeight;
   const key=[W,H,c.width,c.height,yaw,pitch,fov].join(' ');
   if(key!==signature){map=mesh(c.width,c.height,W,H,yaw,pitch,fov);signature=key}
   const tex=g.createPattern(video,'repeat-x');
   if(!tex)return;
   g.fillStyle=tex;
   for(let j=0;j<map.length;j+=12){
    g.resetTransform();g.beginPath();g.moveTo(map[j],map[j+1]);
    g.lineTo(map[j+2],map[j+3]);g.lineTo(map[j+4],map[j+5]);g.closePath();
    g.setTransform(map[j+6],map[j+7],map[j+8],map[j+9],map[j+10],map[j+11]);
    g.fill();
   }
   g.resetTransform();
  };
 }
 const markup=
 '<div class="pv-controls">'+
 '<div class="pv-tabs" role="group" aria-label="Форма просмотра">'+
 '<button type="button" class="pv-flat" title="Обычный вид с поворотом">16:9</button>'+
 '<button type="button" class="pv-sphere" title="Вся панорама">2:1</button></div>'+
 '<label class="pv-angle">Обзор <input type="range" min="40" max="120" value="90" aria-label="Горизонтальный угол обзора"><b>90°</b></label>'+
 '<button type="button" class="pv-home" title="Вперёд, горизонт, обзор 90° · Home">↺ Сброс</button>'+
 '<button type="button" class="pv-full" aria-label="На весь экран" title="На весь экран · F"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M1 6V1H6M10 1h5v5M1 10v5h5m4 0h5v-5"/></svg></button>'+
 '</div><div class="pv-pose">'+
 '<label>Азимут <input type="number" aria-label="Азимут вида" min="-180" max="180" value="0">°</label>'+
 '<label>Высота <input type="number" aria-label="Высота вида" min="-90" max="90" value="0">°</label>'+
 '<span>Тяните кадр · колесо меняет обзор</span></div>'+
 '<div class="pv-transport"><button type="button" class="pv-play" aria-label="Пуск или пауза">▶</button><span>00:00</span>'+
 '<input aria-label="Позиция в полноэкранном режиме" type="range" min="0" max="1" step=".001" value="0"></div>'+
 '<div class="pv-status" role="status" hidden></div>';
 const format=t=>[...(t>=3600?[Math.floor(t/3600)]:[]),Math.floor(t/60)%60,Math.floor(t)%60].map(v=>String(v).padStart(2,'0')).join(':');
 window.PanoView=class {
  constructor({video,screen,output,aim,toggle,seek,state,wide=false,linked=false}){
   Object.assign(this,{video,screen,output,aim,toggle,seek,state,linked});
   this.yaw=0;this.pitch=0;this.fov=90;this.available=true;this.framePending=false;
   const box=this.box=document.createElement('div');box.className='pv';
   screen.before(box);box.append(screen);screen.classList.add('pv-screen');
   box.insertAdjacentHTML('beforeend',markup);
   const get=s=>box.querySelector('.pv-'+s);
   this.get=get;
   const [u,v]=this.inputs=Array.from(get('pose').querySelectorAll('input'));
   const angle=this.angle=get('angle').querySelector('input');
   this.status=get('status');
   get('flat').onclick=()=>this.mode(true);get('sphere').onclick=()=>this.mode(false);
   get('home').onclick=()=>this.reset();
   get('full').onclick=()=>this.fullscreen();
   get('play').onclick=()=>toggle();
   get('transport').querySelector('input').oninput=e=>seek(+e.target.value);
   angle.oninput=()=>this.zoom(+angle.value);
   for(const el of [u,v]){
    el.onchange=()=>{
     if(el.value!=='')this.aim(clamp(Math.round(+u.value),-180,180),clamp(Math.round(+v.value),-90,90));
     el.value=el===u?Math.round(this.yaw):Math.round(this.pitch);
    };
    el.onkeydown=e=>{if(e.key==='Enter'){el.blur();e.preventDefault()}};
   }
   this.buttons();
   output.viewport=this;
   this.look(...output.orientation);
   this.mode(wide);
   new ResizeObserver(()=>this.paint()).observe(screen);
   video.addEventListener('loadeddata',()=>{this.startDrawing();this.paint(true)});
   for(const name of ['seeked','playing','pause','canplay'])video.addEventListener(name,()=>this.paint(true));
   video.addEventListener('emptied',()=>{this.lastFrame=-1;this.canvas?.setAttribute('hidden','')});
   document.addEventListener('fullscreenchange',()=>this.fullChanged());
   if(video.readyState>=2)this.startDrawing();
  }
  startDrawing(){
   if(this.ticking)return;
   this.ticking=true;
   const next=()=>{
    if(!this.wide||!this.available||this.box.hidden){this.ticking=false;return}
    const v=this.video;
    if(v.readyState>=2&&v.currentTime!==this.lastFrame){this.lastFrame=v.currentTime;this.paint(true)}
    if(v.requestVideoFrameCallback)v.requestVideoFrameCallback(next);
    else requestAnimationFrame(next);
   };
   next();
  }
  show(yes){
   this.available=!!yes;this.box.classList.toggle('pv-unavailable',!yes);
   this.syncMode();
  }
  mode(wide){
   this.wide=!!wide;
   this.get('flat').setAttribute('aria-pressed',String(this.wide));
   this.get('sphere').setAttribute('aria-pressed',String(!this.wide));
   this.syncMode();
  }
  syncMode(){
   const on=this.available&&this.wide;
   this.box.classList.toggle('pv-wide',on);
   if(this.canvas)this.canvas.hidden=!on;
   this.screen.tabIndex=0;
   this.screen.setAttribute('aria-label',on?'Обзор 16:9. Тяните кадр мышью или используйте стрелки. Home возвращает вид вперёд.':'Панорама 2:1');
   this.output.viewActive=on;
   if(on){this.startDrawing();this.paint(true)}
   if(this.linked&&this.lastMode!==undefined&&this.lastMode!==on&&this.output.mode==='stereo'&&!this.output.field?.open)this.output.change();
   this.lastMode=on;
  }
  look(yaw,pitch){
   if(this.yaw===yaw&&this.pitch===pitch)return;
   this.yaw=yaw;this.pitch=pitch;
   this.inputs.forEach((v,i)=>{if(document.activeElement!==v)v.value=Math.round(i?pitch:yaw)});
   this.paint();
  }
  zoom(fov){
   this.fov=clamp(Math.round(fov),40,120);this.angle.value=this.fov;
   this.get('angle').querySelector('b').textContent=this.fov+'°';this.paint();
  }
  reset(){this.zoom(90);this.aim(0,0);this.look(0,0)}
  surface(useGl){
   const canvas=document.createElement('canvas');
   canvas.className='pv-lens';canvas.setAttribute('aria-hidden','true');
   if(this.canvas)this.canvas.replaceWith(canvas);else this.video.after(canvas);
   this.canvas=canvas;
   let render;
   if(useGl)try{render=graphics(canvas)}catch{}
   if(useGl&&!render)return this.surface(false);
   this.renderer=useGl?'webgl':'canvas';
   this.render=render||canvas2d(canvas);
   canvas.onwebglcontextlost=e=>{e.preventDefault();this.surface(false);this.paint(true)};
  }
  paint(frame=false){
   if(!this.wide||!this.available||this.box.hidden)return;
   this.upload=this.upload||frame;
   if(this.framePending)return;
   this.framePending=true;
   requestAnimationFrame(()=>{
    this.framePending=false;
    const v=this.video;
    if(!this.wide||!this.available||this.box.hidden||!this.screen.clientWidth||v.readyState<2||!v.videoWidth)return;
    const preferGPU=!v.currentSrc.startsWith('file:');
    if(!this.canvas||preferGPU!==this.preferGPU){
     this.preferGPU=preferGPU;this.surface(preferGPU);this.upload=true;
    }
    const w=clamp(16*Math.round(this.screen.clientWidth*Math.min(devicePixelRatio,2)/16),160,this.renderer==='webgl'?3840:1600);
    if(w!==this.canvas.width){this.canvas.width=w;this.canvas.height=w*9/16;this.upload=true}
    this.canvas.hidden=false;
    try{
     this.render(v,this.yaw,this.pitch,this.fov,this.upload);
     this.upload=false;
    }catch{
     if(this.renderer==='webgl'){this.surface(false);this.paint(true)}
     else{this.mode(false);this.notice('В этом браузере доступна развёртка 2:1.')}
    }
   });
  }
  notice(text=''){this.status.hidden=!text;this.status.textContent=text}
  async fullscreen(){
   try{
    if(document.fullscreenElement===this.box)await document.exitFullscreen();
    else await this.box.requestFullscreen();
   }catch{
    this.box.classList.toggle('pv-expanded');this.fullChanged();
   }
  }
  fullChanged(){
   this.full=document.fullscreenElement===this.box||this.box.classList.contains('pv-expanded');
   clearInterval(this.timer);
   this.get('full').title=this.full?'Выйти из полноэкранного режима':'На весь экран · F';
   if(this.full){
    this.screen.focus({preventScroll:true});
    const sync=()=>{
     const [t,len,play]=this.state(),bar=this.get('transport'),input=bar.querySelector('input');
     this.get('play').textContent=play?'Ⅱ':'▶';
     bar.querySelector('span').textContent=format(t)+' / '+format(len);
     input.max=len||1;input.value=t||0;
    };
    sync();this.timer=setInterval(sync,90);
   }
   this.paint();
  }
  buttons(){
   const s=this.screen,points=new Map();
   let prev,scale;
   const distance=()=>{const [a,b]=points.values();return Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))};
   s.addEventListener('pointerdown',e=>{
    if(!this.wide||!this.available||e.button!==0)return;
    e.stopImmediatePropagation();s.focus({preventScroll:true});s.setPointerCapture(e.pointerId);
    prev={x:e.clientX,y:e.clientY};points.set(e.pointerId,prev);
    if(points.size===2)scale=this.fov*distance();
   },true);
   s.addEventListener('pointermove',e=>{
    if(!points.has(e.pointerId))return;
    e.stopImmediatePropagation();
    const p={x:e.clientX,y:e.clientY};points.set(e.pointerId,p);
    if(points.size===2){this.zoom(scale/distance());return}
    const delta=2*Math.tan(this.fov*rad/2)/s.clientWidth/rad;
    if(prev)this.aim(wrap(this.yaw+(p.x-prev.x)*delta),clamp(this.pitch+(p.y-prev.y)*delta,-90,90));
    prev=p;
   },true);
   for(const kind of ['pointerup','pointercancel','lostpointercapture'])s.addEventListener(kind,e=>{
    points.delete(e.pointerId);prev=points.values().next().value;
   },true);
   s.addEventListener('dblclick',e=>{if(this.wide){e.preventDefault();this.reset()}});
   s.addEventListener('wheel',e=>{
    if(!this.wide||!this.available||e.ctrlKey)return;
    e.preventDefault();this.zoom(this.fov+Math.sign(e.deltaY)*3);
   },{passive:false});
   this.box.addEventListener('keydown',e=>{
    if(e.ctrlKey||e.altKey||e.metaKey||e.target.matches('input,button,select'))return;
    const k=e.key,n=e.shiftKey?15:5;
    if(k==='Escape'&&this.box.classList.contains('pv-expanded'))this.fullscreen();
    else if(e.code==='KeyF')this.fullscreen();
    else if(k===' ')this.toggle();
    else if(!this.wide)return;
    else if(k==='Home'||k==='0')this.reset();
    else if(k==='+'||k==='=')this.zoom(this.fov-5);
    else if(k==='-')this.zoom(this.fov+5);
    else if(k.startsWith('Arrow'))this.aim(wrap(this.yaw+(k==='ArrowLeft'?n:k==='ArrowRight'?-n:0)),clamp(this.pitch+(k==='ArrowUp'?n:k==='ArrowDown'?-n:0),-90,90));
    else return;
    e.preventDefault();e.stopPropagation();
   });
  }
 };
})();
