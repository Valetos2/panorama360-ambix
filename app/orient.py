"""Rotation in ACN/SN3D (W,Y,Z,X). Keep W unchanged by any rotation."""
from sync import *
from scipy.spatial.transform import Slerp
from scipy.ndimage import maximum_filter1d
from scipy.io import wavfile
import soxr
hop=480
xyz=[3,1,2]
def mount_angle(A,Z):
 # Equal contribution from each ten-second window and frequency band.
 from scipy.fft import rfft
 def dirs(x):
  b=x[:len(x)//2048*2048].reshape(-1,2048,4)
  Y=rfft(b*np.hanning(2048).astype('f')[None,:,None],axis=1)[:,:88,:]
  W=Y[:,:,0];V=Y[:,:,xyz]
  d=(V*W[:,:,None].conj()).real
  p=abs(W)**2
  return (d[:,:,0]+1j*d[:,:,1])/np.sqrt(p*(abs(V)**2).sum(-1)+1e-27),p
 slices=[]
 for i in np.arange(0,len(A)-sr//2,max(sr*10,len(A)//70)):
  a,p=dirs(A[i:i+10*sr]);z,q=dirs(Z[i:i+10*sr])
  w=(p*q)**.28
  vals=[]
  for l,h in [(6,11),(11,22),(22,32),(32,43),(43,64),(64,86)]:
   aa=a[:,l:h];zz=z[:,l:h];ww=w[:,l:h]
   vals.append((aa*zz.conj()*ww).sum()/max(1e-15,np.sqrt((abs(aa)**2*ww).sum()*(abs(zz)**2*ww).sum())))
  slices.append(np.mean(vals))
 mean=np.mean(slices)
 return float(np.angle(mean,deg=True)),float(abs(mean)),len(slices)
def poses(A,H):
 # 10ms SO(3) polar fits from the raw camera recording and FlowState master.
 sos=signal.butter(3,[110,4300],fs=sr,btype='bandpass',output='sos')
 n=len(H)//hop
 c=[]
 for i in range(0,n,800):
  stop()
  j=min(n,i+800);l=max(0,i*hop-4800);r=min(len(H),j*hop+4800)
  def vec(x):return signal.sosfiltfilt(sos,x[l:r,1:],axis=0)[i*hop-l:j*hop-l].reshape(-1,hop,3)[:,:,[2,0,1]]
  a,b=vec(A),vec(H)
  norm=np.sqrt((a*a).sum((1,2))*(b*b).sum((1,2))).clip(1e-13)
  c.append((b.transpose(0,2,1)@a)/norm[:,None,None])
 c=np.concatenate(c)
 u,s,v=np.linalg.svd(gaussian_filter1d(c,3.5,axis=0,mode='nearest'))
 u[:,:,2]*=np.sign(np.linalg.det(u@v))[:,None]
 rot=u@v;coh=(c*rot).sum((1,2))
 ok=(coh>.72)&(s[:,1]>.005)
 ok[:5]=False;ok[-18:]=False
 if ok.sum()<3:raise ValueError('No reliable poses')
 q=R.from_matrix(rot[ok]).as_quat()
 q[1:]*=np.cumprod(np.where((q[1:]*q[:-1]).sum(1)<0,-1.,1.))[:,None]
 # Reject impossible isolated turns that appear during an AAC dropout.
 valid=np.flatnonzero(ok)
 step=np.sum(q[1:]*q[:-1],axis=1)
 mask=np.r_[True,step>np.cos(np.minimum(.9,.08*np.diff(valid)))]
 valid=valid[mask];q=q[mask]
 idx=np.arange(n)
 return Slerp(valid,R.from_quat(q))(idx.clip(valid[0],valid[-1])),float(np.median(coh)),float(ok.mean())
def horizontal(H,Z):
 # Without a raw time reference only the horizontal angle is estimated.
 n=len(H)//hop
 times=np.arange(0,n,40)
 u=[];angles0=[]
 for i in times:
  stop()
  a=max(0,(i-100)*hop);b=min(len(H),(i+100)*hop)
  ang,score,_=mount_angle(H[a:b],Z[a:b])
  angles0.append(ang);u.append(score)
 u=np.asarray(u);q=np.exp(1j*np.radians(angles0))
 field=gaussian_filter1d(q*u,1.1);energy=gaussian_filter1d(u,1.1)
 valid=(abs(field)>.09)&(abs(field)>.82*energy)
 if not valid.any():return R.identity(n),np.zeros(n,bool),0.
 t=np.arange(n);alpha=np.interp(t,times[valid],np.unwrap(np.angle(field[valid])))
 support=np.interp(t,times,valid.astype(float))>.75
 return R.from_euler('z',alpha),support,float(np.median(abs(field)))
def spin(x,ori):
 q=ori.as_quat()
 q[1:]*=np.cumprod(np.where((q[1:]*q[:-1]).sum(1)<0,-1.,1.))[:,None]
 t=np.arange(len(q),dtype=float)
 for i in range(0,len(x),sr*4):
  stop()
  b=x[i:i+4*sr];p=(np.arange(len(b))+i)/hop-.5
  g=np.column_stack([np.interp(p,t,v) for v in q.T])
  g/=np.linalg.norm(g,axis=1,keepdims=True)
  v=b[:,xyz].astype(float);d=2*np.cross(g[:,:3],v)
  w=v+g[:,3:]*d+np.cross(g[:,:3],d)
  assert np.max(abs((v*v).sum(1)-(w*w).sum(1)))<1e-7
  b[:,xyz]=w
def camera(x,id):
 t=np.arange(0,len(x)+hop,hop)*fps/sr
 pan,tilt=angles(id,t)
 for i in range(0,len(x),sr*6):
  b=x[i:i+sr*6]
  p=(np.arange(len(b))+i)/hop
  u=np.arange(len(t));a=np.interp(p,u,pan);d=np.interp(p,u,tilt)
  X,Y,Z=b[:,3],b[:,1],b[:,2]
  f=X*np.cos(a)+Y*np.sin(a)
  b[:,1]=Y*np.cos(a)-X*np.sin(a)
  b[:,3]=f*np.cos(d)+Z*np.sin(d)
  b[:,2]=Z*np.cos(d)-f*np.sin(d)
def level4(x):
 rs=soxr.ResampleStream(sr,4*sr,4,dtype='float32',quality='HQ')
 return float(max(abs(rs.resample_chunk(x[i:i+4*sr],last=i+sr*4>=len(x))).max() for i in range(0,len(x),4*sr)))
def prepare(id,s,N):
 h=pcm(id+'h')
 H=np.zeros((N,4),dtype='f')
 H[:min(N,len(h))]=h[:N]
 B=np.zeros_like(H);peak=np.zeros(math.ceil(N/hop),'f')
 valid=np.zeros(len(peak),bool)
 for seq,seg in enumerate(s['segments']):
  progress(29+7*seq/len(s['segments']),'Восстановление поворота · участок %d'%(seq+1))
  b=seg['b'];e=min(N,seg['e']);a=int(seg['a']['offset'])
  Z=pcm(seg['rec']);d=seg['z']
  start=round(b+d['offset']+b*d['rate']/sr)
  start=max(start,next(q['skip'] for q in s['sources'] if q['name']==seg['rec']))
  raw=Z[start:start+e-b+int((e-b)*d['rate']/sr)+1024]
  z=soxr.resample(raw,sr+d['rate'],sr,quality='VHQ')[:e-b]
  e=b+len(z)
  if seg['raw']=='MP4':
   st,support,med=horizontal(H[b:e],z)
   coverage=float(np.mean(support));ang=0.;score=med;win=len(support)
   seg['mode']='azimuth'
  else:
   camraw=pcm(seg['raw']+'i')
   A=camraw[b+a:e+a]
   ang,score,win=mount_angle(A,z)
   if seg['a'].get('independent'):
    from speed import directions,camera_bed
    st,med,coverage=directions(camraw,H[b:e],b+a)
    camera_bed(A,H[b:e],st,spin)
   else:st,med,coverage=poses(A,H[b:e])
   seg['mode']='SO3';support=None
  seg.update(mount=ang,directionScore=score,azimuthWindows=win,poseMedian=med,poseValid=coverage)
  print(id,seg['rec'],'mount,score,coh,coverage',ang,score,med,coverage,flush=True)
  if seg['raw']!='MP4' and (score<.035 or med<.72 or coverage<.55):
   if cfg.get('strict') or cfg.get('explicitWav'):raise RuntimeError('Низкая достоверность пространственного поворота. Проверьте соответствие INSV и MP4.')
   warn('Ненадёжное направление на одном из участков. Там оставлена камера.');seg['skipped']=True;continue
  # Flag overloads on the physical recording, before the rotation.
  r=(e-b)//hop
  native=raw[:min(len(raw)//hop,r)*hop].reshape(-1,hop,4)
  mx=np.max(abs(native),axis=(1,2))
  mapped=np.interp(np.arange(r),np.arange(len(mx))*sr/(sr+d['rate']),mx)
  peak[b//hop:b//hop+r]=mapped
  valid[math.ceil(b/hop):e//hop]=True
  if support is not None:
   lo=math.ceil(b/hop);hi=e//hop
   valid[lo:hi]&=support[:hi-lo]
  ori=st*R.from_euler('z',ang,degrees=True)
  spin(z,ori)
  # Preserve absolute polarity of the recorder. Source mixing is limited to crossfades.
  B[b:e]=z
  seg['b']=b;seg['e']=e
  del z,ori,st
 for i in range(0,N,hop*6000):
  block=B[i:i+hop*6000]
  block[~valid[i//hop:i//hop+6000].repeat(hop)[:len(block)]]=0
 return H,B,valid,peak
