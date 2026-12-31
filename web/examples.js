'use strict';
const recordings={
 sakai:{
  name:'Улица в Сакаи',size:940,
  note:'Велосипедист проезжает мимо, машины слышны справа. Сравните низкий гул в двух дорожках около 00:28.',
  events:[[11.981,12.663],[28.279,32.461],[33.314,33.997],[34.509,37.410]]
 },
 kiyosumi:{
  name:'Метро Киёсуми-Сиракава',size:935,
  note:'Выйдите из тихого перехода к лестнице. Прислушайтесь к шагам и голосам во время двух коротких подмен около 00:28.',
  events:[[27.711,28.308],[29.332,29.929]]
 }
};
const $=id=>document.getElementById(id);
const film=$('film'),rate=48000,frames=2879677,duration=frames/rate;
const parts=['zoom','mix'],step=2,bytesPerFrame=16,header=58;
const buffers=new Map(),nodes=new Set();
let clip,controller,selected='mix',playing=false,position=0,origin=null,through=0;
let ticket=0,movie=false,videoTicket=0,loading=false,gates=[],timer;
const output=new AtlasOutput({host:$('speakers'),pause,previewStereo:true,
 level:()=>+$('volume').value,change:()=>{if(playing){pause();play()}}});
function aim(yaw,pitch){output.set(yaw,pitch,+$('volume').value)}
aim(0,0);
const field=new AtlasField(output,{row:$('speakers'),aim,playing:()=>playing&&origin!==null,always:true});
const view=new PanoView({video:film,screen:film.parentElement,output,aim,toggle,
 seek:t=>seek(t),state:()=>[seconds(),duration,playing],wide:true});
const clamp=t=>Math.max(0,Math.min(duration,t));
const stamp=t=>t>=59.95?'01:00.0':'00:'+t.toFixed(1).padStart(4,'0');
function seconds(){
 return origin===null?position:Math.min(through,Math.max(position,output.ac.currentTime-origin));
}
function draw(){
 const t=seconds();
 $('progress').value=t;
 $('position').textContent=stamp(t)+' / '+stamp(duration);
 $('play').textContent=playing?'Ⅱ Пауза':'▶ Пуск';
 const active=recordings[clip].events.findIndex(([a,b])=>t>=a&&t<b);
 $('jumps').querySelectorAll('button').forEach((el,i)=>el.classList.toggle('active',i===active));
 $('trackInfo').textContent=selected==='zoom'?'Zoom H3-VR · до обработки':
   active>=0?'Результат · подмена с Insta360 X5':'Результат · после обработки';
}
function selectTrack(which){
 selected=which;
 for(const [i,name] of parts.entries()){
  const yes=selected===name;
  $(name).setAttribute('aria-pressed',String(yes));
  if(gates[i]){
   const gain=gates[i].gain,t=output.ac.currentTime;
   gain.cancelScheduledValues(t);
   gain.setValueAtTime(gain.value,t);
   gain.linearRampToValueAtTime(+yes,t+.035);
  }
 }
 draw();
}
// Only these two, pre-aligned 48 kHz float32 WAV pairs are served here.
// A two-second range per track lets a listener jump to a repair immediately.
async function readPart(name,j,ac,signal){
 const samples=Math.min(step*rate,frames-j*step*rate);
 const start=header+j*step*rate*bytesPerFrame,end=start+samples*bytesPerFrame-1;
 const r=await fetch('examples/'+clip+'-'+name+'.wav',{
  headers:{Range:'bytes='+start+'-'+end},signal,credentials:'omit'});
 if(r.status!==206||r.headers.get('Content-Range')!=='bytes '+start+'-'+end+'/'+(header+frames*bytesPerFrame)){
  await r.body?.cancel();
  throw Error('Сервер не вернул нужную часть WAV. Попробуйте загрузить страницу ещё раз.');
 }
 const raw=await r.arrayBuffer();
 if(raw.byteLength!==samples*bytesPerFrame)throw Error('Соединение прервалось. Нажмите «Пуск» ещё раз.');
 const data=new Float32Array(raw),buffer=ac.createBuffer(4,samples,rate);
 for(let c=0;c<4;c++){
  const dst=buffer.getChannelData(c);
  for(let n=0;n<samples;n++)dst[n]=data[n*4+c];
 }
 return buffer;
}
function pair(j,ac){
 if(!buffers.has(j)){
  if(buffers.size>=12)buffers.delete(buffers.keys().next().value);
  const job=Promise.all(parts.map(name=>readPart(name,j,ac,controller.signal)));
  buffers.set(j,job);
  job.catch(()=>{if(buffers.get(j)===job)buffers.delete(j)});
 }
 return buffers.get(j);
}
function pause(){
 position=seconds();ticket++;playing=false;origin=null;
 clearTimeout(timer);
 film.pause();
 for(const node of nodes){node.onended=null;node.stop();node.disconnect()}
 nodes.clear();
 for(const gate of gates)gate.disconnect();
 gates=[];$('status').textContent='';
 if(clip)draw();
}
function fail(err){
 pause();
 $('status').textContent=err instanceof TypeError?'Не удалось загрузить звук. Проверьте соединение и нажмите «Пуск».':err.message;
}
function schedule(blocks,j,ac){
 // Both sources use one audio clock. A/B only changes the gain envelopes.
 const begin=origin+j*step,skip=Math.max(0,position-j*step,ac.currentTime-begin);
 for(const [i,buffer] of blocks.entries()){
  const node=ac.createBufferSource();
  node.buffer=buffer;node.connect(gates[i]);nodes.add(node);
  node.onended=()=>{nodes.delete(node);node.disconnect()};
  node.start(begin+skip,skip);
 }
 through=Math.min((j+1)*step,duration);
}
async function pump(id,j,ac){
 try{
  const blocks=await pair(j,ac);
  if(id!==ticket)return;
  if(origin===null){
   if(movie){
    if(Math.abs(film.currentTime-position)>.003)film.currentTime=position;
    await film.play();
    if(id!==ticket)return;
    position=clamp(film.currentTime);
   }
   origin=ac.currentTime-position+(movie?0:.04);
   $('status').textContent='';
  }else if(ac.currentTime-origin>=through){
   // A slow connection must not skip the next part or play the tracks out of sync.
   pause();play();return;
  }
  schedule(blocks,j,ac);
  if(through<duration){
   timer=setTimeout(()=>pump(id,j+1,ac),Math.max(0,(through-seconds()-2.5)*1000));
  }
 }catch(e){if(id===ticket)fail(e)}
}
async function play(){
 if(playing)return;
 if(position>=duration-.001)position=0;
 const id=++ticket;
 playing=true;draw();
 $('status').textContent='Буферизация…';
 try{
  await output.resume();
  if(id!==ticket)return;
  const ac=output.ac;
  gates=parts.map(name=>{
   const gate=ac.createGain();
   gate.channelCount=4;gate.channelCountMode='explicit';gate.channelInterpretation='discrete';
   gate.gain.value=+(name===selected);gate.connect(output.graph.split);
   return gate;
  });
  const first=Math.floor(position/step);
  pump(id,first,ac);
  if((first+1)*step<duration)pair(first+1,ac);
 }catch(e){if(id===ticket)fail(e)}
}
function seek(t,again=playing){
 pause();position=clamp(t);
 if(movie)film.currentTime=position;
 draw();if(again&&position<duration)play();
}
function toggle(){playing?pause():play()}
setInterval(()=>{
 if(!playing||origin===null)return;
 const t=seconds();
 if(t>=duration){pause();return}
 if(t>=through){film.pause();$('status').textContent='Буферизация…'}
 else if(movie&&!film.seeking){
  const drift=t-film.currentTime;
  if(Math.abs(drift)>.2){seek(film.currentTime,true);return}
  film.playbackRate=Math.abs(drift)<.03?1:1+Math.max(-.06,Math.min(.06,drift*.65));
 }
 draw();
},60);
function closeVideo(){
 videoTicket++;loading=movie=false;
 film.onloadedmetadata=film.onerror=null;
 film.pause();film.removeAttribute('src');film.load();
 $('viewer').hidden=true;$('watch').textContent='Показать видео 8K';
 $('watch').setAttribute('aria-expanded','false');
 $('videoStatus').textContent='';
}
function watch(){
 if(movie||loading){closeVideo();return}
 const id=++videoTicket;
 loading=true;
 $('watch').textContent='Отменить загрузку';
 $('videoStatus').textContent='Открываю панораму 8K…';
 film.muted=true;film.preload='metadata';
 film.onerror=()=>{
  if(id!==videoTicket)return;
  const again=playing;
  pause();closeVideo();
  $('videoStatus').textContent='Видео 8K не открылось. Проверьте соединение и поддержку HEVC или скачайте MP4. Звук доступен отдельно.';
  if(again)play();
 };
 film.onloadedmetadata=()=>{
  if(id!==videoTicket)return;
  if(!film.videoWidth||!Number.isFinite(film.duration)){film.onerror();return}
  const again=playing;pause();
  movie=true;loading=false;
  $('viewer').hidden=false;
  $('watch').textContent='Скрыть видео';
  $('watch').setAttribute('aria-expanded','true');
  $('videoStatus').textContent='';
  film.currentTime=position;film.preload='auto';
  view.mode(true);view.startDrawing();view.paint(true);
  if(again)play();
 };
 film.src='examples/'+clip+'.mp4';
 film.load();
}
function openExample(){
 pause();closeVideo();controller?.abort();buffers.clear();
 controller=new AbortController();
 clip=location.hash==='#kiyosumi'?'kiyosumi':'sakai';
 const item=recordings[clip];
 document.title=item.name+' · Panorama360';
 for(const a of document.querySelectorAll('nav a')){
  if(a.hash==='#'+clip)a.setAttribute('aria-current','page');
  else a.removeAttribute('aria-current');
 }
 $('place').textContent=item.name;$('description').textContent=item.note;
 $('poster').src='examples/'+clip+'.jpg';
 $('download').href='examples/'+clip+'.mp4';
 $('download').textContent='Скачать MP4 · '+item.size+' МБ ↓';
 $('marks').replaceChildren();
 $('jumps').querySelectorAll('button').forEach(el=>el.remove());
 item.events.forEach(([a,b])=>{
  const mark=document.createElement('i');
  mark.style.left=(100*a/duration)+'%';mark.style.width=(100*(b-a)/duration)+'%';
  $('marks').append(mark);
  const cue=document.createElement('button');
  cue.type='button';cue.textContent=stamp(a);
  cue.title='Подмена '+stamp(a)+' — '+stamp(b);
  cue.onclick=()=>seek(a-1.3,true);
  $('jumps').append(cue);
 });
 position=0;view.reset();field.clear();selectTrack('mix');
}
$('progress').max=duration;
let scrub=false;
$('progress').oninput=e=>{scrub=playing||scrub;seek(+e.target.value,false)};
$('progress').onchange=()=>{if(scrub)play();scrub=false};
$('play').onclick=toggle;
$('back').onclick=()=>seek(seconds()-5);
$('ahead').onclick=()=>seek(seconds()+5);
$('volume').oninput=()=>aim(...output.orientation);
$('watch').onclick=watch;
for(const name of parts)$(name).onclick=()=>selectTrack(name);
document.addEventListener('keydown',e=>{
 if(e.defaultPrevented||e.target.closest('button,input,summary,select,a,.pv,canvas')||e.ctrlKey||e.altKey||e.metaKey)return;
 if(e.code==='Space'){e.preventDefault();toggle()}
 if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();seek(seconds()+(e.key==='ArrowRight'?5:-5))}
});
window.addEventListener('pagehide',pause);
window.addEventListener('hashchange',openExample);
openExample();
