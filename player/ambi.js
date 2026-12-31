'use strict';
// On file://, ordinary MediaElementSource nodes can be silenced by CORS. Load
// small, self-contained Opus chunks as local scripts, just like the offline
// catalogue. The stereo element keeps time in both spatial listening modes.
(() => {
 const pending=new Map(),cache=new Map();
 function decode64(text){
  if(Uint8Array.fromBase64)return Uint8Array.fromBase64(text);
  const bytes=atob(text),a=new Uint8Array(bytes.length);
  for(let i=0;i<bytes.length;i++)a[i]=bytes.charCodeAt(i);
  return a;
 }
 window.atlasAmbi=async function(key,skip,count,data){
  const job=pending.get(key);
  if(!job)return;
  job.script.remove();job.started=true;
  try{
   const pcm=await job.ac.decodeAudioData(decode64(data).buffer);
   const from=skip/48000,seconds=count/48000;
   if(pcm.numberOfChannels!==4||pcm.duration+2/pcm.sampleRate<from+seconds)
    throw Error('Неверные каналы или длительность '+key);
   const b={pcm,from,seconds};
   cache.set(key,b);
   while(cache.size>5)cache.delete(cache.keys().next().value);
   job.resolve(b);
  }catch(err){job.reject(err)}
  finally{pending.delete(key)}
 };
 function load(ac,key){
  if(cache.has(key))return Promise.resolve(cache.get(key));
  if(pending.has(key))return pending.get(key).promise;
  const script=document.createElement('script');
  let resolve,reject;
  const promise=new Promise((yes,no)=>{resolve=yes;reject=no});
  const job={ac,script,promise,resolve,reject,started:false};
  script.src='audio/ambi/'+key+'.js';
  const fail=()=>{
   if(!job.started){script.remove();pending.delete(key);reject(Error('Не удалось прочитать '+key))}
  };
  script.onerror=fail;script.onload=fail;
  pending.set(key,job);document.head.appendChild(script);
  return promise;
 }
 window.AtlasStream=class {
  constructor(output,onerror){
   this.output=output;
   this.onerror=onerror;
   this.voices=new Map();
   this.waiting=new Set();
   this.ticket=0;
  }
  bind(media,name){
   this.clear();
   this.media=media;this.name=name;
   this.track=window.atlasStreams?.tracks[name];
   this.length=window.atlasStreams?.seconds;
   this.active=this.output.spatial&&!!this.track;
   if(media)media.muted=this.active;
   this.output.sourceNotice=media&&!this.track?'Для этой дорожки доступно только стерео':'';
   this.output.describe();
  }
  clear(){
   this.ticket++;
   for(const {node} of this.voices.values()){
    node.onended=null;
    try{node.stop()}catch{}
    node.disconnect();
   }
   this.voices.clear();this.waiting.clear();
  }
  fallback(error){
   if(!this.active)return;
   this.clear();this.active=false;
   this.media.muted=false;
   this.output.sourceNotice='Стерео · не удалось загрузить AmbiX';
   this.output.describe();
   this.onerror(error);
  }
  async prime(time){
   const ticket=this.ticket;
   try{
    const j=Math.min(this.track.count-1,Math.floor(time/this.length));
    await Promise.all([this.output.resume(),load(this.output.ac,this.name+'-'+j)]);
    return true;
   }catch(e){if(ticket===this.ticket)this.fallback(e);return false}
  }
  sync(){
   const a=this.media;
   if(!this.active||!a||a.paused||a.ended||a.seeking||a.readyState<2)return;
   const ac=this.output.ac,t=a.currentTime;
   const index=Math.floor(t/this.length);
   const live=this.voices.get(index);
   if(live&&Math.abs(ac.currentTime-live.zero-t)>.09)this.clear();
   const schedule=j=>{
    if(j>=this.track.count||this.voices.has(j)||this.waiting.has(j))return;
    const key=this.name+'-'+j;
    const b=cache.get(key);
    if(!b){
     const ticket=this.ticket;
     this.waiting.add(j);
     load(ac,key).then(()=>{
      if(ticket!==this.ticket)return;
      this.waiting.delete(j);this.sync();
     }).catch(e=>{if(ticket===this.ticket)this.fallback(e)});
     return;
    }
    const dt=j*this.length-t,skip=Math.max(-dt,0);
    if(skip>=b.seconds-.00002)return;
    const node=ac.createBufferSource();
    node.buffer=b.pcm;node.connect(this.output.graph.split);
    // Anchor adjacent chunks to the same audio clock for sample-continuous joins.
    const zero=this.voices.get(j-1)?.zero??(ac.currentTime-t);
    const start=zero+j*this.length;
    const elapsed=Math.max(0,ac.currentTime-start);
    if(elapsed>=b.seconds){node.disconnect();return}
    this.voices.set(j,{node,zero});
    node.onended=()=>{
     node.disconnect();if(this.voices.get(j)?.node===node)this.voices.delete(j);
    };
    node.start(start+elapsed,b.from+elapsed,b.seconds-elapsed);
   };
   schedule(index);
   if(t-index*this.length>this.length-4)schedule(index+1);
  }
 };
})();
