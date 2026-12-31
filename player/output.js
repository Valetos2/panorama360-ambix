'use strict';
// A single Web Audio output for both offline atlases. Input is discrete ACN/SN3D.
(() => {
 const names = ['Передняя левая','Передняя правая','Центр','Сабвуфер','Левая тыловая','Правая тыловая'];
 // Polar factor of [1,sin(a),cos(a)] at the five speaker positions, scaled by .68.
 // Rows are omni, left, forward. Columns have equal energy despite the three fronts.
 // LFE is a quiet low-pass feed of W, independent of the listener's orientation.
 const surround = [
  [.2399, .2259, .2931], [.2399,-.2259,.2931], [.2234,0,.3572],
  [.15,0,0], [.3863,.4246,-.2849], [.3863,-.4246,-.2849]
 ];
 const stereo = [[.52,.35,.35],[.52,-.35,.35]];
 // Each row selects one component in the listener frame: W, left, up, forward.
 const listener = [[1,0,0],[0,1,0],[0,0,0,1],[0,0,1]];
 const directions = [
  ['Слева',1,0,0],['Спереди',0,0,1],['Справа',-1,0,0],
  ['Сзади',0,0,-1],['Сверху',0,1,0],['Снизу',0,-1,0]
 ];
 const storeKey='atlas-output-v1';
 const kernels=new Map();
 function impulses(rate){
  if(kernels.has(rate))return kernels.get(rate);
  if(window.AtlasHrir?.length!==4)throw Error('Missing AmbiX filters');
  // Resample the FIR coefficients only once per sample rate. The 1/ratio
  // factor keeps their frequency response at the same gain on 48/96 kHz DACs.
  const ratio=rate/48000, cutoff=Math.min(1,ratio), radius=24/cutoff;
  const filters=window.AtlasHrir.map(coeff=>{
   if(coeff.length!==256)throw Error('Invalid AmbiX filter');
   if(rate===48000)return Float32Array.from(coeff,x=>x/32768);
   const result=new Float32Array(Math.ceil(coeff.length*ratio));
   for(let i=0;i<result.length;i++){
    const t=i/ratio;
    let value=0;
    for(let k=Math.max(0,Math.ceil(t-radius));k<=Math.min(coeff.length-1,t+radius);k++){
     const a=Math.PI*(t-k),u=a*cutoff;
     const window=.42+.5*Math.cos(a/radius)+.08*Math.cos(2*a/radius);
     value+=coeff[k]*window*(Math.abs(u)<1e-8?1:Math.sin(u)/u);
    }
    result[i]=value*cutoff/(32768*ratio);
   }
   return result;
  });
  kernels.set(rate,filters);return filters;
 }
 function earFilter(ac,coeff,side,out){
  const ir=ac.createBuffer(1,coeff.length,ac.sampleRate);
  ir.copyToChannel(coeff,0);
  const filter=ac.createConvolver();
  filter.channelCount=1;filter.channelCountMode='explicit';
  filter.normalize=false;filter.buffer=ir;
  filter.connect(out,0,0);
  // Only the left/right (Y) term is antisymmetric across the two ears.
  if(side){
   const inverse=ac.createGain();inverse.gain.value=-1;
   filter.connect(inverse);inverse.connect(out,0,1);
  }else filter.connect(out,0,1);
  return filter;
 }
 function layout(ac, channels, binaural=false, previewStereo=false) {
  const filters=binaural?impulses(ac.sampleRate):null;
  const split=ac.createChannelSplitter(4);
  const out=ac.createChannelMerger(channels);
  const scale=ac.createGain();
  const rows=binaural?listener:channels===6?surround:previewStereo?[[.60,.35,.33],[.60,-.35,.33]]:stereo;
  const gains=rows.map((row,speaker)=>{
   if(channels===6&&speaker===3){
    const lp=ac.createBiquadFilter(), level=ac.createGain();
    lp.type='lowpass';lp.frequency.value=80;lp.Q.value=-3.0103;level.gain.value=row[0];
    split.connect(lp,0);lp.connect(level);level.connect(out,0,3);
    return [];
   }
   const target=filters?earFilter(ac,filters[speaker],speaker===1,out):out;
   return Array.from({length:4},(_,channel)=>{
    const g=ac.createGain();
    split.connect(g,channel);g.connect(target,0,filters?0:speaker);
    return g.gain;
   });
  });
  out.connect(scale);
  scale.channelCount=channels;scale.channelCountMode='explicit';scale.channelInterpretation='discrete';
  let last;
  if(channels===2&&!binaural){
   last=ac.createDynamicsCompressor();
   last.threshold.value=-2;last.knee.value=2;last.ratio.value=12;
   last.attack.value=.002;last.release.value=.12;
  }else{
   // Preserve the onset and interaural levels of spatial cues. No time-varying
   // compressor gain, just a soft ceiling above 0.9 on each output.
   last=ac.createWaveShaper();last.channelCount=channels;last.channelCountMode='explicit';
   last.channelInterpretation='discrete';
   last.curve=Float32Array.from({length:4097},(_,i)=>{
    const x=i/2048-1,t=Math.abs(x);
    return t<.9?x:Math.sign(x)*(.9+.1*Math.tanh((t-.9)*10));
   });
  }
  scale.connect(last);last.connect(ac.destination);
  let init=true;
  function set(yaw,pitch,volume){
   const u=yaw*Math.PI/180,v=pitch*Math.PI/180;
   const su=Math.sin(u),cu=Math.cos(u),sv=Math.sin(v),cv=Math.cos(v);
   const now=ac.currentTime;
   function write(param,value){
    if(init)param.value=value;
    else param.setTargetAtTime(value,now,.009);
   }
   rows.forEach(([w,l,f,up=0],i)=>{
    // Rotate before filtering. The binaural decoder keeps the vertical axis
    // even at zero pitch, while horizontal speaker layouts project it out.
    const horizontal=f*cv-up*sv;
    const m=[w, horizontal*su+l*cu, f*sv+up*cv, horizontal*cu-l*su];
    gains[i].forEach((g,c)=>write(g,m[c]));
   });
   write(scale.gain,volume);
   init=false;
  }
  // Keep the 4-channel entry point stable while the live field is toggled.
  const entry=ac.createGain();
  entry.channelCountMode='explicit';entry.channelCount=4;entry.channelInterpretation='discrete';
  entry.connect(split);
  let inserted;
  function insert(node){
   entry.disconnect();inserted?.disconnect();inserted=node;
   if(node){entry.connect(node);node.connect(split)}else entry.connect(split);
  }
  return {split:entry,set,insert,disconnect(){entry.disconnect();inserted?.disconnect();split.disconnect();last.disconnect()}};
 }
 function tone(ac,n){
  const gap=.78, length=.48;
  const buffer=ac.createBuffer(n,Math.ceil(n*gap*ac.sampleRate),ac.sampleRate);
  // One quiet diagnostic burst per output. No media or external sound files.
  for(let i=0;i<n;i++){
   const channel=buffer.getChannelData(i);
   const offset=Math.round((i*gap+.08)*ac.sampleRate);
   let a=0,b=0;
   for(let j=0;j<length*ac.sampleRate;j++){
    const t=j/ac.sampleRate;
    const window=Math.sin(Math.PI*Math.min(1,t/.045,(length-t)/.045)/2)**2;
    const x=2*Math.random()-1;
    a+=.29*(x-a);b+=.05*(x-b);
    channel[offset+j]=window*(i===3 ? .045*Math.sin(2*Math.PI*62*t) : .105*(a-b));
   }
  }
  return {buffer,gap};
 }
 function headphoneTest(ac){
  const gap=1.1,sr=ac.sampleRate;
  const buffer=ac.createBuffer(4,Math.ceil(directions.length*gap*sr),sr);
  // Repeat one broadband burst so only the direction changes between cues.
  const noise=Float32Array.from({length:Math.round(.59*sr)},(_,i)=>
   .052*(Math.random()*2-1)*Math.sin(Math.PI*i/(.59*sr))**2);
  directions.forEach(([,y,z,x],i)=>{
   const start=Math.round((i*gap+.15)*sr);
   [1,y,z,x].forEach((value,k)=>{
    if(!value)return;
    const dst=buffer.getChannelData(k);
    for(let j=0;j<noise.length;j++)dst[start+j]=noise[j]*value;
   });
  });
  return {buffer,gap};
 }
 class AtlasOutput {
  static decoder(ac,channels,binaural=false,previewStereo=false){return layout(ac,channels,binaural,previewStereo)}
  get spatial(){return this.mode==='binaural'||this.mode==='surround'||!!this.field?.open||!!this.viewActive}
  get testLabel(){return this.mode==='binaural'?'Тест в наушниках':'Проверить колонки'}
  constructor({host,pause,change,level=()=>1,previewStereo=false}){
   this.previewStereo=previewStereo;
   this.host=host;this.pause=pause;this.change=change;this.level=level;
   this.channels=2;this.orientation=[0,0,1];
   host.innerHTML='<label>Звук <select aria-label="Режим вывода звука" id="speakerMode">'+
    '<option value="auto">Авто</option><option value="stereo">Стерео</option>'+
    '<option value="surround">5.1</option><option value="binaural">Бинауральный</option></select></label>'+
    '<button type="button" id="speakerTest">Проверить колонки</button>'+
    '<span id="speakerInfo" role="status" aria-live="polite"></span>'+
    '<button type="button" id="speakerHelp" aria-expanded="false" aria-controls="speakerHint" hidden>Как включить 5.1?</button>'+
    '<span id="speakerHint" hidden>В Windows 11 нажмите <b>Win + Ctrl + V</b> и выберите колонки 5.1. '+
    'Вернитесь в атлас и нажмите «Проверить колонки». Если осталось стерео, обновите страницу.</span>';
   this.select=host.querySelector('select');this.button=host.querySelector('button');
   this.info=host.querySelector('#speakerInfo');
   this.help=host.querySelector('#speakerHelp');this.hint=host.querySelector('#speakerHint');
   this.help.onclick=()=>{
    this.hint.hidden=!this.hint.hidden;
    this.help.setAttribute('aria-expanded',String(!this.hint.hidden));
   };
   try{
    const pref=localStorage.getItem(storeKey);
    if(['auto','stereo','surround','binaural'].includes(pref))this.select.value=pref;
   }catch{}
   this.select.onchange=()=>{
    this.stopTest();
    try{localStorage.setItem(storeKey,this.select.value)}catch{}
    this.configure();
   };
   this.button.onclick=()=>this.testNode?this.stopTest():this.test();
   this.configure(false);
   // On a Windows routing change the previous AudioContext can retain the old
   // endpoint's channel count. Re-probe when devices change or the tab returns.
   const refresh=()=>{
    clearTimeout(this.timer);
    this.timer=setTimeout(()=>this.refresh(),350);
   };
   navigator.mediaDevices?.addEventListener?.('devicechange',refresh);
   window.addEventListener('focus',refresh);
   window.addEventListener('pagehide',()=>this.stopTest());
  }
  context(){
   try{return new AudioContext({latencyHint:'interactive'})}catch{return null}
  }
  refresh(){
   if(this.testNode||document.hidden)return;
   const fresh=this.context();
   if(!fresh)return;
   if(this.ac&&this.ac.state!=='closed'&&this.ac.destination.maxChannelCount===this.max&&
      fresh.destination.maxChannelCount===this.max&&fresh.sampleRate===this.ac.sampleRate){
    fresh.close().catch(()=>{});return;
   }
   const old=this.ac;
   this.ac=fresh;this.configure();
   old?.close().catch(()=>{});
  }
  configure(notify=true){
   const ac=this.ac ||= this.context();
   const dest=ac?.destination;
   this.max=dest?.maxChannelCount||0;
   const wanted=this.select.value;
   const option=name=>this.select.querySelector('option[value="'+name+'"]');
   const phones=this.max>=2&&!!ac?.createConvolver&&window.AtlasHrir?.length===4;
   let binaural=wanted==='binaural'&&phones;
   let channels=this.max>=6&&(wanted==='auto'||wanted==='surround')?6:2;
   this.graph?.disconnect();
   this.graph=null;
   this.error=wanted==='binaural'&&!phones?'Бинауральный режим недоступен. Включено стерео.':'';
   if(dest){
    try{
     dest.channelCount=Math.min(channels,this.max||2);
     if(dest.channelCount!==channels&&channels===6)throw Error('5.1');
     this.graph=AtlasOutput.decoder(ac,channels,binaural,this.previewStereo);
    }catch{
     this.error=binaural?'Не удалось включить бинауральный звук. Включено стерео.':
      'Браузер не открыл 5.1. Включено стерео.';
     binaural=false;
     channels=2;
     try{dest.channelCount=Math.min(2,this.max||2);this.graph=AtlasOutput.decoder(ac,2,false,this.previewStereo)}catch{}
    }
   }
   this.channels=channels;
   this.mode=binaural?'binaural':channels===6?'surround':'stereo';
   this.graph?.set(...this.orientation);
   option('surround').disabled=this.max<6||!!this.error&&wanted!=='binaural';
   option('binaural').disabled=!phones||!!this.error&&wanted==='binaural';
   if(wanted==='surround'&&option('surround').disabled)this.select.value='auto';
   if(wanted==='binaural'&&!binaural)this.select.value='stereo';
   option('auto').textContent='Авто · '+(option('surround').disabled?'стерео':'5.1');
   this.button.textContent=this.testLabel;
   this.button.disabled=!this.graph||this.max===1;
   this.select.disabled=!this.graph;
   this.describe();
   this.field?.attach();
   if(notify)this.change();
  }
  describe(){
   this.field?.update();
   const problem=this.spatial&&this.sourceNotice;
   this.host.dataset.channels=problem?2:this.channels;
   this.host.dataset.mode=problem?'stereo':this.mode;
   this.help.hidden=this.mode==='binaural'||this.max>=6||!navigator.userAgent.includes('Windows');
   if(this.help.hidden){this.hint.hidden=true;this.help.setAttribute('aria-expanded','false')}
   this.info.textContent=!this.graph?'Web Audio недоступен':this.error||problem||
    (this.mode==='binaural'?'Для наушников · AmbiX':
     this.channels===6?'5.1 · AmbiX → 6 каналов':this.max>=6?'Стерео · доступно 5.1':
     this.max===1?'Моно · 1 канал':this.max===2?'Браузер видит 2 канала':'Стерео · 5.1 недоступно');
   this.info.title=this.mode==='binaural'?'Для каждого уха учитываются направление и высота звука. Используйте обычный стереовыход для наушников.':
    'Возможности выхода по данным браузера. Выберите 5.1 в Windows и обновите страницу после изменения настроек.';
  }
  set(yaw,pitch,volume){
   this.orientation=[yaw,pitch,volume];
   this.graph?.set(yaw,pitch,volume);
   this.viewport?.look(yaw,pitch);
   this.field?.update();
  }
  resume(){
   this.stopTest();
   if(!this.graph)return Promise.reject(Error('Браузер не смог открыть аудиовыход.'));
   return this.ac.resume();
  }
  stopTest(){
   if(!this.testNode)return;
   const {node,gain,clock,decoder}=this.testNode;
   this.testNode=null;clearInterval(clock);
   node.onended=null;
   try{node.stop()}catch{}
   node.disconnect();gain.disconnect();decoder?.disconnect();this.button.textContent=this.testLabel;
   this.describe();
  }
  async test(){
   this.pause();
   this.refresh();
   if(this.button.disabled)return;
   const ac=this.ac;
   const node=ac.createBufferSource(), gain=ac.createGain();
   const test=this.testNode={node,gain};
   this.button.textContent='Остановить тест';
   try{
    await ac.resume();
    if(test!==this.testNode)return;
    const headphones=this.mode==='binaural';
    const {buffer,gap}=headphones?headphoneTest(ac):tone(ac,this.channels);
    const labels=headphones?directions.map(row=>row[0]):names.slice(0,this.channels);
    node.buffer=buffer;gain.gain.value=this.level();
    node.connect(gain);
    if(headphones){
     // Keep the user's current view unchanged during the reference test.
     test.decoder=AtlasOutput.decoder(ac,2,true);
     test.decoder.set(0,0,1);gain.connect(test.decoder.split);
    }else gain.connect(ac.destination);
    const start=ac.currentTime+.035;
    let index=-1;
    const mark=()=>{
     const k=Math.max(0,Math.floor((ac.currentTime-start)/gap));
     if(k!==index&&k<labels.length){
      this.info.textContent=(k+1)+' / '+labels.length+' · '+labels[k];
      index=k;
     }
    };
    node.onended=()=>{if(test===this.testNode)this.stopTest()};
    node.start(start);mark();test.clock=setInterval(mark,35);
   }catch{
    if(test===this.testNode){this.stopTest();this.info.textContent='Не удалось запустить проверку звука.'}
   }
  }
 }
 window.AtlasOutput=AtlasOutput;
})();
