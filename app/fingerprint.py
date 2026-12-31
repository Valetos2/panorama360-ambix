"""Clock-independent candidate search on the omni channel, followed by phase correlation."""
from common import *
from scipy import signal
from scipy.fft import rfft,irfft,next_fast_len
from scipy.ndimage import gaussian_filter1d
from match import fit,tone
BINS=np.array([170,230,295,375,465,567,693,840,1020,1240,1480,1800,2180,2660,3200,3860,4600,5500])
STEP=1200
def features(mono):
 # 40 short-time spectra per second, measured at 12 kHz. Distinguish shared
 # transients from slow gain drift and from persistent room or motor noise.
 win=np.hanning(600).astype('f')
 rows=[];axis=(BINS*600/12000).round().astype(int)
 n=(len(mono)-600)//300+1
 if n<12:return np.zeros((0,len(BINS)),'f')
 for i in range(0,n,3000):
  stop()
  part=mono[300*i:300*(i+3001)]
  x=np.lib.stride_tricks.sliding_window_view(part,600)[::300]
  y=rfft(x*win[None,:],axis=1)
  rows.append(np.log(np.add.reduceat(abs(y)**2,axis,axis=1)+1.e-10))
 X=np.concatenate(rows).astype('f')
 X-=gaussian_filter1d(X,9,axis=0)
 X=X/(np.std(X,axis=0,keepdims=True)+.2)
 X=np.clip(X,-3.,3.)
 X/=np.maximum(np.linalg.norm(X,axis=1,keepdims=True),1.5)
 return X
def signature(x):
 P=[]
 # Integer ratio and block boundaries preserve the absolute index.
 for at in range(0,len(x),sr*60):
  stop()
  P.append(signal.resample_poly(np.ascontiguousarray(x[at:at+sr*60,0]),1,4))
 return features(np.concatenate(P))
def wave_descriptor(f,cache):
 cache.mkdir(parents=True,exist_ok=True)
 k=key([stamp(f),'features-2'])
 dest=cache/(k+'.npy')
 if dest.is_file():return np.load(dest,allow_pickle=False)
 a=sp.check_output(ff+['-i',str(f),'-map','0:a:0','-vn','-af','pan=mono|c0=c0','-ar','12000','-f','f32le','-'])
 result=features(np.frombuffer(a,'<f4'))
 stage=dest.with_name(k+'-'+str(os.getpid())+'.tmp.npy')
 np.save(stage,result,allow_pickle=False)
 stage.replace(dest)
 return result
def offsets(z,h):
 # The lag is in the recorder's time base: WAV sample = X5 sample + lag.
 a=len(z);b=len(h)
 if min(a,b)<100:return []
 n=next_fast_len(a+b-1)
 r=irfft((rfft(z,n=n,axis=0)*rfft(h,n=n,axis=0).conj()).sum(1),n=n)
 r=np.concatenate((r[n-b+1:],r[:a]))
 idx=np.arange(1-b,a);overlap=np.minimum(b,a-idx)-np.maximum(0,-idx)
 floor=min(480,max(110,int(min(a,b)*.35)))
 strength=r/np.maximum(overlap,floor)**.72
 strength[overlap<floor]=-np.inf
 result=[]
 for _ in range(3):
  j=int(np.argmax(strength))
  if not np.isfinite(strength[j]):break
  result.append(dict(guess=int(idx[j]*STEP),overlap=int(overlap[j]),score=round(float(r[j]/overlap[j]),5),
   significance=round(float(r[j]/math.sqrt(overlap[j])),5)))
  strength[max(0,j-14):j+15]=-np.inf
 return result
def locate(Z,Y,lag,reference=False):
 # Estimate on independent windows. The fingerprint alone never authorizes a match.
 for win in (1,3,5) if not reference else (1,):
  stop()
  result=fit(Z,Y,0,len(Y),lag,reference,window=win)
  if not result:continue
  if abs(result['offset']-lag)>max(.50*sr,len(Y)*.00008) and not reference:continue
  if not reference and (result['windows']<3 or result['sign']==0):continue
  return result
 return None
def scan_wavs(lst,cache):
 index=[]
 for j,path in enumerate(lst):
  stop()
  try:
   meta=probe(path)
   tags=meta['format'].get('tags',{})
   if not check_sound(meta):continue
   text=tags.get('coding_history','').lower()
   if 'ambix' not in text and any(x in text for x in ('fuma','a-format','stereo','binaural')):continue
   progress(4+11*j/max(1,len(lst)),'Индекс звука · %d из %d'%(j+1,len(lst)))
   q=wave_descriptor(path,cache)
   index.append((path,q))
  except (ValueError,sp.CalledProcessError,OSError) as exc:warn('Не прочитана запись '+path.name+' — '+str(exc)[:130])
 return index
