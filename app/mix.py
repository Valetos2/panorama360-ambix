"""Shared masks across ACN/SN3D. Linked tonal match, local spectral suppression and crossfades."""
from orient import *
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter,sosfilt
K=4096
edges=np.array([0,24,48,72,100,140,200,280,400,560,800,1100,1600,2200,3200,4500,6400,9000,12000,16000,22000,24001])
bands=np.searchsorted(edges,np.arange(K//2+1)*sr/K,'right')-1
centres=.5*(edges[1:]+edges[:-1])
win=np.sqrt(np.hanning(K+1)[:-1]).astype('f')
def db(x):return 20*np.log10(np.maximum(1e-10,x))
def gain(x):return 10.**(x/20.)
def cuts(x,scale):
 b=np.diff(np.r_[False,x,False].astype(int))
 return [[round(i*scale,3),round(j*scale,3)] for i,j in zip(*[np.flatnonzero(b==v) for v in (1,-1)])]
def spec(x):
 n=len(x)//K;vals=[]
 for i in range(0,n,128):
  X=rfft(x[i*K:min(n,i+128)*K].reshape(-1,K,4)*win[None,:,None],axis=1)
  vals.append(np.add.reduceat((abs(X)**2).sum(2),np.searchsorted(bands,np.arange(len(centres))),axis=1))
 return (10*np.log10(np.maximum(1e-16,np.concatenate(vals)*4/(K*K)))).astype('f')
def learn(h,z,good):
 delta=z[good]-h[good]
 med=np.median(delta,axis=0)
 base=np.median(med[7:15])
 return float(base),gaussian_filter1d((med-base).clip(-5.,5.),.9)
def guide(id,H,B,valid,peak,s):
 # Filter only if the corresponding camera band and the surrounding Zoom signal support an anomaly.
 h=spec(H);t=(np.arange(len(h))+.5)*K/sr
 ix=np.minimum((t*100).astype(int),len(valid)-1)
 good=valid[ix]
 clips=maximum_filter1d(peak,13)[ix]>=.9998
 z=spec(B) if good.any() else h.copy()
 if good.sum()>10:
  safe=good&~clips&(np.median(z[:,7:14],axis=1)>-95)
  ref,shape=learn(h,z,safe if safe.sum()>10 else good)
  save(tmp/(id+'.eq.json'),dict(center=ref,shape=shape.tolist()))
  prof=[id]
 else:
  preset=read(here/'profile.json')
  ref=0.;shape=np.array(preset['shape'])
  prof=['X5 + H3-VR, %s пар'%preset['pairs']]
 if not cfg.get('eq',True):shape*=0;prof=['выключен']
 s.update(profile=prof,profileDB=np.round(shape.astype(float),2).tolist(),gainDB=round(ref,2))
 # Estimate camera-to-recorder level slowly from the midrange on the same street.
 level=np.zeros(len(t))
 if good.any():
  mid=np.median(z[:,7:15]-h[:,7:15]-shape[None,7:15],1)
  level=gaussian_filter1d(np.interp(t,t[good],mid[good]).clip(ref-8,ref+8),13)
  last=good.nonzero()[0][-1];first=good.nonzero()[0][0]
  level[:first]=level[first];level[last:]=level[last]
 delta=z-h-shape[None,:]-level[:,None]
 normal=np.median(z[:,7:15],axis=1)
 weight=good[:,None].astype('f')
 # Independent low-band anomalies, ambient traffic present in both sources is retained.
 excess=(delta[:,:6]-8).clip(0,20)
 prominence=(z[:,:6]-normal[:,None]-3).clip(0,12)
 strength=np.minimum(excess,prominence+np.maximum(0,(z[:,:6]+25)))*weight
 strength*=np.clip((z[:,:6]+61)/16,0,1)
 strength=gaussian_filter1d(maximum_filter1d(strength,3,axis=0),1.3,axis=0)
 # Where the recording is overloaded, crossfade all channels to the camera.
 severe=(((z[:,:5].max(1)>-7)&(strength[:,:5].max(1)>10))|clips)&good
 full=np.clip(gaussian_filter1d(maximum_filter1d(severe.astype('f'),5),.85),0,1)
 # Blend in only the clean camera low end for exceptional gusts.
 low=np.clip((strength-8)/4,0,1)
 low*=np.clip((z[:,:6]+35)/10,0,1)
 low=gaussian_filter1d(low,1.3,axis=0)
 low*=good[:,None]
 if cfg.get('repair')=='filter':full[:]=0;low[:]=0
 if cfg.get('repair')=='off':full[:]=0;low[:]=0;strength[:]=0
 masks={'camera':~good,'swap':(full>.05)&good,'low':(low.max(1)>.05)&(full<=.05)&good,
        'filter':(strength.max(1)>1.5)&(low.max(1)<=.05)&(full<=.05)&good}
 s['events']={k:cuts(m,K/sr) for k,m in masks.items()}
 s['seconds']={k:round(float(m.sum()*K/sr),2) for k,m in masks.items()}
 s['clips']=int(clips.sum());s['coverage']=round(float(good.mean()*100),2)
 s['profileHz']=centres.tolist()
 # Report a compact waveform and amount of processing on the shared timeline.
 s['envelope']=np.rint(np.clip((z.max(1)+76)*1.3,1,100)).astype(int)[::max(1,len(z)//1600)].tolist()
 return t,level,shape,full,low,strength
def process(id,H,B,valid,peak,s):
 from scipy.fft import irfft
 N=len(H)
 t,level,shape,swap,low,strength=guide(id,H,B,valid,peak,s)
 print(id,'changes',s['seconds'],'coverage',s['coverage'],'gain',s['gainDB'],flush=True)
 f=np.arange(K//2+1)*sr/K
 eq=gain(np.interp(f,centres,shape)).astype('f')
 eq[f>19000]=1.
 # Same rotation and envelope for all four channels. No time-varying EQ on clean Zoom.
 n=K//2
 u=np.arange(0,N+n,n)
 times=u/sr
 q=np.clip(np.searchsorted(t,times),0,len(t)-1)
 alpha=1.-np.interp(times,t,swap)
 av=valid[np.minimum(u//hop,len(valid)-1)].astype('f')
 # Small fade around any missing/invalid samples and edges of CFR speed changes.
 av=gaussian_filter1d((1-maximum_filter1d(1-av,5)),1.0)*av
 # Keep fully covered starts and ends.
 mix=(alpha*av).astype('f')
 volume=gain(np.interp(times,t,level)).astype('f')
 atten=gain(-strength).astype('f')
 if not valid.any():mix[:]=0
 sign=np.ones(len(u),'f')
 for seg in s['segments']:
  if seg['z']['sign']==-1:sign[(u>=seg['b'])&(u<=seg['e'])]=-1
 # Use the same camera polarity throughout, based on the paired windows.
 if np.sum(sign<0)>0 and all(z['z']['sign']<0 for z in s['segments']):sign[:]=-1
 # Complex-domain overlap-add with paired identical analysis and synthesis windows.
 outbuf=np.zeros((N+3*n,4),'f')
 def blocks(x,a,e):
  r=np.zeros(((e-a+1)*n,4),'f')
  start=(a-1)*n;stop=e*n
  r[max(0,-start):min(len(r),N-start)]=x[max(0,start):min(N,stop)]
  return r.reshape(-1,n,4)
 for a in range(0,len(u),64):
  if a%1024==0:progress(38+5*a/len(u),'Анализ ветра и вибраций · %d %%'%(100*a/len(u)))
  e=min(a+64,len(u)); tag=q[a:e]
  def fft(x):
   b=blocks(x,a,e)
   return rfft(np.concatenate((b[:-1],b[1:]),axis=1)*win[None,:,None],axis=1)
  M=fft(H)*eq[None,:,None]*volume[a:e,None,None]*sign[a:e,None,None]
  def add(Y,buf):
   y=irfft(Y,axis=1)*win[None,:,None]
   buf[a*n:e*n]+=y[:,:n,:].reshape(-1,4)
   buf[(a+1)*n:(e+1)*n]+=y[:,n:,:].reshape(-1,4)
  if mix[a:e].max()==0:
   add(M,outbuf)
   continue
  # Apply the smooth replacement only to the affected frequency bins.
  Z=fft(B)
  alevel=mix[a:e,None,None]
  L=Z*alevel+M*(1-alevel)
  bins=20
  for i,j in enumerate(tag):
   if not mix[a+i]:continue
   ramp=np.interp(f[:bins],np.r_[centres[:6],222],np.r_[atten[j],1.]).astype('f')[:,None]
   portion=np.interp(f[:bins],np.r_[centres[:6],222],np.r_[low[j],0.]).astype('f')[:,None]
   L[i,:bins]=Z[i,:bins]*ramp*(1-portion)*mix[a+i]+M[i,:bins]*(1-(1-portion)*mix[a+i])
  add(L,outbuf)
 return outbuf[n:n+N]
def playback(x,id,label,g):
 # Explicit FOA to front-facing stereo decoder, useful even where browsers do not support AmbiX.
 path=out/'audio'/f'{id}-{label}.m4a'
 if path.exists():return
 partial=tmp/f'{id}-{label}-{os.getpid()}.m4a'
 cmd=ff+['-f','f32le','-ar','48000','-ac','2','-i','-','-c:a','aac','-b:a','192k','-movflags','+faststart',str(partial)]
 proc=sp.Popen(cmd,stdin=sp.PIPE)
 for i in range(0,len(x),sr*5):
  W,Y,Z,X=x[i:i+5*sr].T;mid=.6*W+.33*X
  wave=np.column_stack((mid+.35*Y,mid-.35*Y))*g
  proc.stdin.write(wave.astype('<f4').tobytes())
 proc.stdin.close();assert proc.wait()==0;partial.rename(path)
def export(id):
 from scipy.io import wavfile
 s=read(tmp/(id+'.sync.json')) if (tmp/(id+'.sync.json')).exists() else analyse(id)
 n=Nframes;N=round(n*sr/fps)
 first,last,cut=context()
 H,B,valid,peak=prepare(id,s,max(last-first,cut+N))
 if cut or len(H)>N:
  H=H[cut:cut+N];B=B[cut:cut+N]
  ix=np.minimum((cut+np.arange(math.ceil(N/hop))*hop)//hop,len(valid)-1)
  valid=valid[ix];peak=peak[ix]
  for seg in s['segments']:
   seg['b']=max(0,seg['b']-cut);seg['e']=min(N,seg['e']-cut)
   seg['z']['offset']+=cut*(1+seg['z']['rate']/sr)
  s['segments']=[z for z in s['segments'] if z['e']>z['b']]
 if not valid.any() and (cfg['strict'] or cfg['explicitWav']):raise ValueError('На выбранном интервале нет надёжного пространственного совпадения с WAV.')
 if not valid.any() and s['sources']:warn('На выбранном интервале нет надёжного пространственного совпадения. Звучит камера.')
 if valid.any():
  ang,score,win=mount_angle(H,B)
  s.update(residualDeg=round(ang,3),residualScore=round(score,4))
  print('Post-rotation average azimuth',ang,'coherence',score,flush=True)
  if abs(ang)>20 and score>.06:raise ValueError(('Rotation mismatch',id,ang))
 progress(37,'Сравнение спектров и динамики')
 x=process(id,H,B,valid,peak,s)
 camera(x,id);camera(H,id)
 if valid.any():camera(B,id)
 assert np.isfinite(x).all()
 progress(44,'Проверка перегрузки · AmbiX 48 кГц')
 P=level4(x);loss=math.ceil(max(0,1+db(P))*10)/10
 wav=out/'AmbiX.wav'
 stage=tmp/(id+'.'+str(os.getpid())+'.wav')
 wavfile.write(stage,sr,x)
 fs,v=wavfile.read(stage,mmap=True);assert fs==sr and len(v)==N and np.array_equal(v,x);del v
 stage.replace(wav)
 target=out/'audio'/(id+'.m4a')
 high=False
 for k in range(5):
  stop()
  m=tmp/(id+'-'+str(os.getpid())+'-'+str(k)+'.m4a')
  opts=['-b:a','896k','-cutoff','22000'] if high else ['-b:a','512k']
  media_run(ff+['-channel_layout','4.0','-i',str(wav),'-af',f'volume={gain(-loss):.15f}:precision=double','-map_metadata','-1','-c:a','aac','-profile:a','aac_low']+opts+['-movflags','+faststart',str(m)])
  with tempfile.TemporaryDirectory(dir=tmp) as d:
   raw=Path(d)/'check.f32'
   media_run(ff+['-i',str(m),'-map','0:a:0','-f','f32le',str(raw)])
   aa=np.memmap(raw,mode='r',dtype='f').reshape(-1,4)
   assert abs(len(aa)-N)<1025
   decoded=level4(aa)
   cross=np.zeros((4,4));energy=np.zeros(4)
   for i in range(0,min(N,len(aa)),6*sr):
    end=min(N,len(aa),i+sr*6)
    b=x[i:end].astype(float)
    cross+=b.T@aa[i:end].astype(float)
    energy+=(b*b).sum(0)
   del aa
   gains=np.diag(cross)/energy.clip(1e-10)
   active=energy>max(1e-5,energy.max()*1e-5)
   if active.any() and np.max(abs(db(gains[active])+loss))>=.65:
    if not high:
     high=True
     progress(46,'Уточнение уровней каналов · AAC 896 кбит/с')
     m.unlink()
     continue
    raise ValueError('После AAC изменились уровни AmbiX. Проверьте исходные каналы. '+str(db(gains).round(2)))
   if decoded<.987:break
   m.unlink()
   loss+=math.ceil((db(decoded)+1.2)*10)/10
 else:raise RuntimeError('Decoded audio too hot')
 m.replace(target)
 s.update(masterPeak=round(float(db(P)),3),aacPeak=round(float(db(decoded)),3),trimDB=loss,duration=n/fps,frames=n,
          encodedGainDB=db(gains).round(3).tolist(),aacTargetKbps=896 if high else 512)
 print(id,'WAV / AAC dBTP',s['masterPeak'],s['aacPeak'],flush=True)
 progress(48,'Стереоверсии для сравнения')
 g=min(gain(-loss),.88/float(max(abs(H).max(),abs(B).max(),P,1e-4)))
 playback(x,id,'mix',g)
 playback(H,id,'camera',g*min(1.,gain(s['gainDB'])))
 if valid.any():playback(B,id,'zoom',g)
 from spatial import previews
 tracks=[(id+'-mix',x,g),(id+'-camera',H,g*min(1.,gain(s['gainDB'])))]
 if valid.any():tracks.append((id+'-zoom',B,g))
 s['spatial']=previews(tracks)
 s['warnings']=list(warnings)
 save(out/'data'/(id+'.audio.json'),s)
 return s
