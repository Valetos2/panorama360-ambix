"""Measure local Studio audio timing on projects that contain speed ramps."""
from common import *
from scipy.fft import rfft,irfft
from scipy import signal
from numpy.lib.stride_tricks import sliding_window_view
hop=480
def track(A,H,base,limit=1200):
 # The Studio time-stretcher can pick a different sub-frame from the raw audio
 # every few milliseconds, even on an adjacent normal speed passage. Find the
 # active offsets from W. Only the pose estimator uses these short frames.
 n=len(H)//hop
 sos=signal.butter(2,[640,9200],fs=sr,btype='bandpass',output='sos')
 tags=[];correlations=[]
 for i in range(0,n,400):
  j=min(n,i+400);pad=2400
  l=i*hop-pad;r=j*hop+pad
  def band(x,l,r):
   y=np.zeros(r-l,'f')
   a=max(0,l);b=min(len(x),r)
   if a<b:y[a-l:b-l]=x[a:b,0]
   return signal.sosfilt(sos,y)[pad:-pad].astype('f')
  u=band(A,l+base-limit,r+base+limit);v=band(H,l,r).reshape(-1,hop)
  sections=sliding_window_view(u,2*limit+hop)[::hop]
  powers=np.r_[0,np.cumsum(u.astype(float)**2)]
  energy=sliding_window_view(powers[hop:]-powers[:-hop],2*limit+1)[::hop]
  c=irfft(rfft(sections,4096,axis=1)*rfft(v,4096,axis=1).conj(),axis=1)[:,:2*limit+1]
  c/=np.sqrt(energy*(v*v).sum(1)[:,None]+1.e-19)
  best=c.argmax(1)
  tags.append(best-limit);correlations.append(c[np.arange(len(v)),best])
 return np.concatenate(tags),np.concatenate(correlations)
def directions(A,H,base,limit=900):
 # Match the three directional outputs separately to the same three input axes.
 # For each possible delay, estimate a row in the raw vector space. Then
 # project the three smoothed estimates to a proper, right-handed rotation.
 from scipy.ndimage import gaussian_filter1d
 from scipy.spatial.transform import Rotation,Slerp
 xyz=[3,1,2]
 n=len(H)//hop
 sos=signal.butter(2,[550,8500],fs=sr,btype='bandpass',output='sos')
 mats=[];quality=[];delays=[]
 for i in range(0,n,80):
  stop()
  j=min(n,i+80);pad=2400
  l=i*hop-pad;r=j*hop+pad
  def band(x,l,r):
   y=np.zeros((r-l,3),'f')
   a=max(0,l);b=min(len(x),r)
   if a<b:y[a-l:b-l]=x[a:b,xyz]
   return signal.sosfilt(sos,y,axis=0)[pad:-pad].astype('f')
  u=band(A,l+base-limit,r+base+limit);v=band(H,l,r).reshape(-1,hop,3)
  sections=sliding_window_view(u,2*limit+hop,axis=0)[::hop]
  powers=np.r_[0,np.cumsum((u.astype(float)**2).sum(1))]
  energy=sliding_window_view(powers[hop:]-powers[:-hop],2*limit+1)[::hop]
  L=2304 if 2*limit+hop<=2304 else 4096
  F=rfft(sections,L,axis=2);G=rfft(v.transpose(0,2,1),L,axis=2).conj()
  rows=[];qs=[];lags=[]
  for k in range(3):
   corr=irfft(F*G[:,k:k+1],axis=2)[:,:,:2*limit+1]
   winner=((corr*corr).sum(1)/(energy+1e-14)).argmax(1)
   ax=u[(winner+np.arange(j-i)*hop)[:,None]+np.arange(hop)[None,:]].astype('d')
   gram=ax.transpose(0,2,1)@ax
   gram+=np.eye(3)[None,:,:]*(1e-12+.002*np.trace(gram,axis1=1,axis2=2))[:,None,None]
   p=(ax.transpose(0,2,1)@v[:,:,k:k+1]).astype('d')
   vec=np.linalg.solve(gram,p).reshape(-1,3)
   q=np.sqrt(np.clip((vec*p[:,:,0]).sum(1)/((v[:,:,k]**2).sum(1)+1e-15),0,1))
   rows.append(vec/np.maximum(np.linalg.norm(vec,axis=1,keepdims=True),1e-12));qs.append(q);lags.append(winner-limit)
  mats.append(np.stack(rows,axis=1));quality.append(np.stack(qs,axis=1));delays.append(np.stack(lags,axis=1))
 m=np.concatenate(mats);q=np.concatenate(quality);lags=np.concatenate(delays)
 trust=np.clip((q-.57)*3,0,1)
 def smooth(y):return gaussian_filter1d(y,4.,axis=0,mode='nearest')
 avg=smooth(m*trust[:,:,None])/smooth(trust[:,:,None]).clip(1e-8)
 u,s,v=np.linalg.svd(avg)
 u[:,:,2]*=np.sign(np.linalg.det(u@v))[:,None]
 rot=u@v
 agreement=(m*rot).sum(2)
 ok=(s[:,1]>.55)&(smooth(trust).sum(1)>1.3)&(smooth((trust*agreement).sum(1))>1.15)
 ok[:3]=False;ok[-5:]=False
 if ok.sum()<3:raise ValueError('Studio directional channels cannot be aligned')
 index=np.flatnonzero(ok)
 score=np.median(q*agreement)
 print('Channel registration',round(float(score),4),round(float(ok.mean()),4),'lag in samples',np.quantile(lags,[.05,.5,.95]),'cos',np.quantile(agreement,[.10,.5,.9]),flush=True)
 return Slerp(index,Rotation.from_matrix(rot[ok]))(np.arange(n).clip(index[0],index[-1])),float(score),float(ok.mean())
def center(A,H,b,e,nominal):
 # Estimate the central time for the continuous (non time-stretched) audio.
 lag=[];conf=[]
 base=round(nominal-.014*sr)
 n=min(int(sr*2),e-b)
 for start in np.linspace(b,e-n,min(13,1+int((e-b)/sr/6))).astype(int):
  tags,c=track(A,H[start:start+n],start+base,limit=1632)
  conf.extend(c)
  lag.extend(tags[c>.5])
 if len(lag)<min(40,(e-b)/hop*.12):raise ValueError(('No camera W match',nominal,len(lag)))
 mid=float(np.median(lag))
 return dict(offset=int(base+round(mid)),rate=0.,windows=len(lag),tested=len(conf),p95ms=round(float(np.percentile(abs(np.array(lag)-mid),95)/48),4),
   sign=1,first=float(b/sr),last=float(e/sr),independent=True)
def camera_bed(A,H,rotation,spin):
 # Rebuild a phase coherent camera reference. Keep the Studio level, measured
 # from W. Resample neither the channels nor their relative phase here.
 from scipy.ndimage import gaussian_filter1d
 x=A.copy()
 spin(x,rotation)
 step=sr//4
 def rms(y):
  return np.sqrt(np.add.reduceat(y[:,0].astype(float)**2,np.arange(0,len(y),step))+1.e-10)
 amp=rms(H)/rms(x)
 g0=np.median(amp).clip(.05,100)
 gain=gaussian_filter1d(amp.clip(g0*.3,g0*3),2)
 levels=np.arange(len(gain))
 for i in range(0,len(x),sr*5):
  block=x[i:i+sr*5]
  block*=np.interp((i+np.arange(len(block)))/step-.5,levels,gain)[:,None]
 n=min(1440,len(x)//3);w=np.linspace(0,1,n)[:,None]
 x[:n]=H[:n]*(1-w)+x[:n]*w;x[-n:]=H[-n:]*w+x[-n:]*(1-w)
 H[:]=x
