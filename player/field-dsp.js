'use strict';
// A 4-channel STFT. The same real multiplier is applied to all ACN/SN3D
// components. Report the *unmasked* active intensity and energy to the UI.
// Self-contained so it can also run inside an offline blob AudioWorklet.
window.AtlasKernel=class AtlasKernel {
 constructor(rate,send){
  const n=this.n=rate>64000?2048:1024,h=this.h=n/2;
  this.send=send;
  this.offset=this.frameCount=0;
  this.frames=Math.max(2,Math.round(rate/h/26));
  this.window=Float64Array.from({length:n},(_,i)=>Math.sin(Math.PI*(i+.5)/n));
  this.cos=Float64Array.from({length:h},(_,i)=>Math.cos(2*Math.PI*i/n));
  this.sin=Float64Array.from({length:h},(_,i)=>Math.sin(2*Math.PI*i/n));
  this.rev=new Uint16Array(n);
  for(let i=1;i<n;i++)this.rev[i]=(this.rev[i>>1]>>1)|((i&1)*h);
  const planes=k=>Array.from({length:4},()=>new Float64Array(k));
  this.real=planes(n);this.imag=planes(n);this.input=planes(n);
  this.queue=planes(h);this.tail=planes(h);
  this.bands=[0];
  for(let k=0;k<h+1;){
   // About 94 Hz near the low end, then progressively wider critical bands.
   k=Math.min(h+1,k+Math.max(2,Math.round(k/18)));
   this.bands.push(k);
  }
  this.history=new Float64Array(this.bands.length*4);
  this.report=new Float32Array(this.history.length);
  this.gain=new Float64Array(this.bands.length).fill(1);
  this.settings({width:360,depth:0,axis:[0,0,1]});
 }
 settings({width,depth,axis}){
  this.axis=axis;this.width=width;
  const radius=width*.5,d=Math.min(radius*.65,16),rad=Math.PI/180;
  this.low=Math.cos(rad*Math.min(180,radius+d));
  this.range=Math.max(.0001,Math.cos(rad*(radius-d))-this.low);
  this.cut=(1-10**(-depth/20))*Math.min(1,(180-radius)/d);
 }
 fft(a,b,inverse){
  const n=this.n;
  for(let i=0;i<n;i++){
   const j=this.rev[i];if(j<=i)continue;
   let t=a[i];a[i]=a[j];a[j]=t;t=b[i];b[i]=b[j];b[j]=t;
  }
  for(let step=2;step<=n;step*=2){
   const half=step/2,stride=n/step;
   for(let i=0;i<n;i+=step)for(let k=0;k<half;k++){
    const u=i+k,v=u+half,w=k*stride;
    const c=this.cos[w],s=inverse?this.sin[w]:-this.sin[w];
    const x=c*a[v]-s*b[v],y=c*b[v]+s*a[v];
    a[v]=a[u]-x;b[v]=b[u]-y;a[u]+=x;b[u]+=y;
   }
  }
 }
 frame(){
  const {n,h,real:r,imag:i,window:win,history:m,report:p,bands,axis}=this;
  for(let c=0;c<4;c++){
   const src=this.input[c],v=r[c];
   for(let k=0;k<n;k++)v[k]=src[k]*win[k];
   i[c].fill(0);this.fft(v,i[c],false);
  }
  let mod=false;
  for(let b=0;b<bands.length-1;b++){
   let y=0,z=0,x=0,e=0;
   for(let k=bands[b];k<bands[b+1];k++){
    const wr=r[0][k],wi=i[0][k],a=(k===0||k===h) ? .5 : 1;
    y+=a*(wr*r[1][k]+wi*i[1][k]);z+=a*(wr*r[2][k]+wi*i[2][k]);
    x+=a*(wr*r[3][k]+wi*i[3][k]);
    for(let c=0;c<4;c++)e+=.5*a*(r[c][k]*r[c][k]+i[c][k]*i[c][k]);
   }
   const j=b*4;
   p[j]+=y;p[j+1]+=z;p[j+2]+=x;p[j+3]+=e;
   y=m[j]=.69*m[j]+.31*y;z=m[j+1]=.69*m[j+1]+.31*z;
   x=m[j+2]=.69*m[j+2]+.31*x;e=m[j+3]=.69*m[j+3]+.31*e;
   const mag=Math.sqrt(y*y+z*z+x*x);
   const dot=(y*axis[0]+z*axis[1]+x*axis[2])/(mag+1e-22);
   const t=Math.max(0,Math.min(1,(dot-this.low)/this.range));
   // Leave diffuse or ambiguous bins near their original level.
   const certainty=Math.min(1,mag/(e+1e-22));
   const target=1-this.cut*certainty*(1-t*t*(3-2*t));
   let a=this.gain[b]+(target-this.gain[b])*(target<this.gain[b] ? .26 : .38);
   if(a>.999999)a=1;
   this.gain[b]=a;
   if(a===1)continue;
   mod=true;
   for(let c=0;c<4;c++)for(let k=bands[b];k<bands[b+1];k++){
    r[c][k]*=a;i[c][k]*=a;
    if(k>0&&k<h){r[c][n-k]*=a;i[c][n-k]*=a}
   }
  }
  if(++this.frameCount===this.frames){
   // Parseval for one-sided spectrum and a sine window with mean square 1/2.
   const scale=4/(n*n*this.frames);
   for(let j=0;j<p.length;j++)p[j]*=scale;
   this.send(p);this.frameCount=0;p.fill(0);
  }
  for(let c=0;c<4;c++){
   const v=r[c],out=this.queue[c],tail=this.tail[c];
   const src=this.input[c];
   if(mod){
    this.fft(v,i[c],true);
    for(let k=0;k<h;k++){
     out[k]=tail[k]+v[k]*win[k]/n;
     tail[k]=v[h+k]*win[h+k]/n;
    }
   }else for(let k=0;k<h;k++){
    out[k]=tail[k]+src[k]*win[k]*win[k];
    tail[k]=src[h+k]*win[h+k]*win[h+k];
   }
   src.copyWithin(0,h);
  }
 }
 process(input,output){
  if(input[0])this.rest=this.n;
  else if(!this.rest||this.rest<=0)return;
  else this.rest-=output[0].length;
  for(let k=0;k<output[0].length;k++){
   const j=this.offset;
   for(let c=0;c<4;c++){
    this.input[c][j+this.h]=input[c]?.[k]||0;
    output[c][k]=this.queue[c][j];
   }
   if(++this.offset===this.h){this.offset=0;this.frame()}
  }
 }
};
(() => {
 const modules=new WeakMap();
 async function worklet(ac){
  if(!ac.audioWorklet)throw Error('AudioWorklet');
  if(!modules.has(ac)){
   const source='const Kernel='+window.AtlasKernel.toString()+';\n'+
    'registerProcessor("panorama-field",class extends AudioWorkletProcessor{'+
    'constructor(){super();this.kernel=new Kernel(sampleRate,p=>this.port.postMessage(p));'+
    'this.port.onmessage=e=>{if(e.data===null)this.kernel=null;else this.kernel?.settings(e.data)}}'+
    'process(inputs,outputs){if(!this.kernel)return false;this.kernel.process(inputs[0],outputs[0]);return true}});';
   const url=URL.createObjectURL(new Blob([source],{type:'text/javascript'}));
   modules.set(ac,ac.audioWorklet.addModule(url)
     .catch(()=>ac.audioWorklet.addModule('data:text/javascript;charset=utf-8,'+encodeURIComponent(source)))
     .finally(()=>URL.revokeObjectURL(url)));
  }
  await modules.get(ac);
 }
 window.atlasProcessor=async (ac,receive,onerror)=>{
  try{
   await worklet(ac);
   const node=new AudioWorkletNode(ac,'panorama-field',{numberOfInputs:1,numberOfOutputs:1,
    channelCount:4,channelCountMode:'explicit',channelInterpretation:'discrete',outputChannelCount:[4]});
   node.port.onmessage=e=>receive(e.data);node.onprocessorerror=onerror;
   return {node,settings:s=>node.port.postMessage(s),dispose(){node.port.onmessage=null;node.port.postMessage(null);node.disconnect()}};
  }catch(error){
   console.info('Local field processor fallback',String(error));
   // Local files in older engines can forbid worklet modules. Use the same
   // discrete kernel on the main thread only when required.
   const node=ac.createScriptProcessor(1024,4,4);
   node.channelInterpretation='discrete';
   const dsp=new AtlasKernel(ac.sampleRate,receive),planes=buf=>[0,1,2,3].map(c=>buf.getChannelData(c));
   node.onaudioprocess=e=>dsp.process(planes(e.inputBuffer),planes(e.outputBuffer));
   return {node,settings:s=>dsp.settings(s),dispose(){node.onaudioprocess=null;node.disconnect()}};
  }
 };
})();
