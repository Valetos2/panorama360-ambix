"""Piecewise GCC-PHAT alignment in sample units. No pairing by filename alone."""
from common import *
from scipy.fft import rfft,irfft
from scipy import signal
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation as R
def estimate(x,y,start,offset,n,search,stride=1):
 a=x[start+offset:start+offset+n,0]
 b=y[start:start+n,0]
 if min(len(a),len(b))<n:return 0,0,0
 if stride>1:
  a=signal.resample_poly(a,1,stride);b=signal.resample_poly(b,1,stride)
 taper=signal.windows.tukey(len(a),.04).astype("f")
 a=a*taper;b=b*taper
 f=rfft(a)*rfft(b).conj()
 f[:round(n*450/sr)]=0;f[round(n*9000/sr):]=0
 r=irfft(f/(abs(f)+1e-8)**.96,n=len(a))
 lim=min(len(a)//2-2,search//stride)
 i=int(abs(np.concatenate((r[-lim:],r[:lim+1]))).argmax())-lim
 m,l,u=r[i],r[i-1],r[i+1]
 frac=(u-l)/(2*(2*m-l-u)) if (2*m-l-u)!=0 else 0
 return float(offset+stride*(i+frac)),float(abs(m)/(r.std()+1.e-10)),float(m)
def fit(x,y,beg,end,guess,camref=False,anchor=None,window=1):
 # Search first at 16 kHz, then estimate subsample shifts at 48 kHz.
 base=int(round(guess)); beg=max(0,beg,-base);end=min(end,len(y),len(x)-base)
 dur=(end-beg)/sr
 if dur<max(2,window):return None
 n=min(24,int(dur))*sr
 best=[]
 if anchor is None:
  for t in np.linspace(beg,end-n,min(7,max(1,math.ceil(dur/22)))).astype(int):
   z=estimate(x,y,t,base,n,(1 if camref else 11)*sr,3)
   if z[1]>7:best.append((t+n/2,*z))
  if not best:return None
  b=max(best,key=lambda r:r[2]); off0=round(b[1])
 else:off0=int(round(anchor))
 if camref and abs(off0-base)>sr:return None
 idx=np.arange(max(0,beg,-off0),min(end,len(x)-off0)-sr*window+1,max(sr*window,int(min(4,max(1,dur/480))*sr)),dtype=int)
 def score(t,ofs,radius):
  ofs=int(round(ofs))
  return ((t+sr*window/2)/sr,*estimate(x,y,t,ofs,sr*window,radius))
 rows=np.array([score(t,off0,(180 if camref else int(450+dur))) for t in idx])
 if not len(rows):return None
 valid=(rows[:,2]>6.8)&(abs(rows[:,3])>(.025 if camref else .018/window**.5))
 pts=rows[valid]
 if len(pts)<2:return None
 if camref:
  # Waveform in W should be unchanged apart from AAC and level.
  pivot=np.median(pts[:,1]); ok=np.abs(pts[:,1]-pivot)<3
  if ok.sum()<2:return None
  offset=float(round(np.median(pts[ok,1])));slope=0.
 else:
  # Robust consensus over independently sampled intervals, reject sidelobes.
  r=np.random.default_rng(42)
  a,b=r.integers(len(pts),size=(2,1800))
  u=pts[a];v=pts[b];span=np.abs(u[:,0]-v[:,0])
  slopes=np.divide(u[:,1]-v[:,1],u[:,0]-v[:,0],out=np.zeros(len(a)),where=span>max(1,dur*.18))
  slopes=np.where(abs(slopes)<2,slopes,0)
  intercepts=u[:,1]-slopes*u[:,0]
  err=np.abs(pts[:,1]-slopes[:,None]*pts[:,0]-intercepts[:,None])
  weights=np.minimum(pts[:,2],35)
  win=(np.maximum(0,1-err/38)@weights).argmax()
  offset,slope=intercepts[win],slopes[win]
  for radius in (55,32,24,20):
   ok=abs(pts[:,1]-offset-slope*pts[:,0])<radius
   if ok.sum()<2:return None
   xx=pts[ok,0]; yy=pts[ok,1];ww=weights[ok]
   if np.ptp(xx)>12:slope,offset=np.polyfit(xx,yy,1,w=ww**.5)
   else:slope=0;offset=np.median(yy)
  if abs(slope)>2 or ok.sum()<max(3,dur/40/4) or np.ptp(pts[ok,0])<min(18,dur*.24):return None
 residual=pts[ok,1]-offset-slope*pts[ok,0]
 return dict(offset=float(offset),rate=float(slope),windows=int(ok.sum()),tested=len(rows),
             p95ms=round(float(np.percentile(abs(residual),95)/48),4),sign=int(np.sign(np.median(pts[ok,3]))),
             first=round(float(pts[ok,0].min()),2),last=round(float(pts[ok,0].max()),2))
def tone(x):
 z=x[:24800]
 if len(z)<24800:return 0
 if np.max(np.ptp(z[1000:23400],axis=1))<.00001 and abs(z[1000:23400,0]).max()>.01:
  i=np.arange(1000,23400)
  amp=abs(np.mean(z[i,0]*np.exp(2j*np.pi*i/48)))
  if amp>.01:return 24768
 return 0
