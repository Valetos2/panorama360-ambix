"""Per-process job state. No environment configuration, network or shared project files needed."""
from pathlib import Path
import sys,os,subprocess as sp,math,shutil,time,tempfile,json,datetime as dt,hashlib,traceback,re
from fractions import Fraction
from functools import lru_cache
os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
import numpy as np
here=Path(__file__).resolve().parent
engine=here.parent/'engine'
if sys.platform=='win32':
 class QuietProcess(sp.Popen):
  def __init__(self,*args,**kw):
   kw['creationflags']=kw.get('creationflags',0)|sp.CREATE_NO_WINDOW
   super().__init__(*args,**kw)
 sp.Popen=QuietProcess
if sys.stdout:sys.stdout.reconfigure(encoding='utf-8',errors='replace',line_buffering=True)
if sys.stderr:sys.stderr.reconfigure(encoding='utf-8',errors='replace')
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,obj):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 s=p.with_name(p.name+'.tmp-'+str(os.getpid()))
 s.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=1,default=str),encoding='utf8')
 for _ in range(25):
  try:s.replace(p);return
  except PermissionError:time.sleep(.08)
 raise PermissionError(p)
def key(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,default=str,sort_keys=True).encode()).hexdigest()[:14]
def stamp(f):
 p=Path(f).resolve();s=p.stat()
 return [str(p),s.st_size,s.st_mtime_ns]
def require(test,reason):
 if not test:raise ValueError(reason)
class Paused(Exception):pass
def signal_status(kind,**kwargs):
 print('@360 '+json.dumps(dict(kind=kind,**kwargs),ensure_ascii=False,default=str),flush=True)
def stop():
 if os.environ.get('P360_PAUSE') and Path(os.environ['P360_PAUSE']).exists():raise Paused('Пауза')
def progress(v,t,**kwargs):
 stop()
 signal_status('progress',percent=min(100,max(0,round(float(v),2))),text=t,**kwargs)
def warn(text):
 if text not in warnings:
  warnings.append(text);signal_status('warning',text=text)
warnings=[]
ff=[str(engine/'ffmpeg.exe'),'-hide_banner','-v','error','-xerror','-nostdin','-n']
ffprobe=str(engine/'ffprobe.exe')
@lru_cache(maxsize=400)
def probe(f):
 raw=sp.run([ffprobe,'-v','error','-show_entries','format=duration:format_tags=date,creation_time,coding_history,time_reference:stream=codec_name,codec_type,width,height,time_base,r_frame_rate,avg_frame_rate,duration,sample_rate,channels,nb_frames,pix_fmt,color_range,color_space,color_transfer,channel_layout:stream_side_data','-of','json',str(f)],capture_output=True)
 if raw.returncode:raise ValueError('Не удалось прочитать '+str(f)+' — '+raw.stderr.decode('utf8','replace')[-350:])
 return json.loads(raw.stdout)
def audio_stream(meta):return next((x for x in meta['streams'] if x['codec_type']=='audio'),{})
def video_stream(meta):return next((x for x in meta['streams'] if x['codec_type']=='video'),{})
def duration(meta):return float(meta['format']['duration'])
def date(meta):
 tags=meta['format'].get('tags',{});s=tags.get('creation_time','')
 try:return dt.datetime.fromisoformat((tags['date']+'T' if 'T' not in s else '')+s).replace(tzinfo=None)
 except (KeyError,ValueError):return None
def check_sound(m):
 a=audio_stream(m)
 return a.get('channels')==4 and str(a.get('sample_rate'))=='48000'
def enum_files(path,suffixes):
 if not path:return []
 p=Path(path).expanduser().resolve()
 if p.is_file():return [p] if p.suffix.lower() in suffixes else []
 if not p.is_dir():raise ValueError('Нет такой папки — '+str(p))
 rows=[]
 for root,dirs,files in os.walk(p):
  dirs[:]=[k for k in dirs if not k.startswith('.') and not (Path(root)/k/'p360-job.json').exists()]
  if 'p360-job.json' in files:dirs.clear();continue
  rows.extend(Path(root)/k for k in files if Path(k).suffix.lower() in suffixes)
 return sorted(rows)
def room(where,need):
 free=shutil.disk_usage(where).free
 if free<need:raise RuntimeError('Мало места. Для этого этапа нужно %.1f ГБ, доступно %.1f ГБ'%(need/1e9,free/1e9))
def media_run(cmd,**kwargs):
 with sp.Popen(cmd,**kwargs) as p:
  while p.poll() is None:
   try:stop()
   except Paused:p.terminate();p.wait();raise
   try:p.wait(.6)
   except sp.TimeoutExpired:pass
  if p.returncode:raise sp.CalledProcessError(p.returncode,cmd)
sr=48000
cfg=read(os.environ['P360_JOB']) if os.environ.get('P360_JOB') else {}
out=Path(cfg['out']) if cfg else Path.cwd()
tmp=out/'.work'
rate=Fraction(cfg.get('rate','30000/1001'));fps=float(rate)
w,h=cfg.get('size',[7680,3840])
start_frame=cfg.get('start',0)
Nframes=cfg.get('count',0)
def master(id=None):return Path(cfg['video'])
def pj(id=None):return cfg['project']
def keys(id=None):return cfg['keys']
def angles(id,t):
 k=keys()
 if not k:return np.zeros_like(t,dtype=float),np.zeros_like(t,dtype=float)
 pts=np.array(k);p=np.asarray(t)+start_frame
 return np.interp(p,pts[:,0],np.unwrap(pts[:,1])),np.interp(p,pts[:,0],pts[:,2])
def pcm(n):return np.memmap(tmp/(n+'.f32'),mode='r',dtype='<f4').reshape(-1,4)
def decode(f,tag,first=0,last=None):
 dest=tmp/(tag+'.f32')
 if dest.is_file() and dest.stat().st_size>0:return
 part=dest.with_name(tag+'.f32.tmp')
 n=round(duration(probe(f))*sr) if last is None else last-first
 room(tmp,1.1e9+16*n)
 opts=['-ss','%.10f'%(first/sr)] if first>0 else []
 length=['-t','%.10f'%((last-first)/sr)] if last is not None else []
 cmd=ff[:-1]+['-y']+opts+['-i',str(f),'-map','0:a:0','-vn']+length+['-f','f32le',str(part)]
 pct=2 if tag=='takeh' else 16
 with sp.Popen(cmd,stderr=sys.stdout) as p:
  next_at=time.monotonic()+8
  try:
   while p.poll() is None:
    stop()
    if time.monotonic()>=next_at and part.is_file():
     frac=min(1.,part.stat().st_size/max(1,n*16))
     progress(pct+frac if pct==2 else pct,'Чтение '+Path(f).suffix.upper().lstrip('.')+' · %d %%'%(frac*100))
     next_at=time.monotonic()+6
    try:p.wait(.6)
    except sp.TimeoutExpired:pass
  finally:
   if p.poll() is None:p.terminate();p.wait()
  require(p.returncode==0,'Не удалось извлечь звук из '+str(f))
 require(part.stat().st_size>=sr*8 and part.stat().st_size%16==0,'Пустая или короткая звуковая дорожка '+str(f))
 part.replace(dest)
def stem(id):return 'Master'
def context():
 # Provide shoulder audio around a short test, clipped to multiples of 10 ms.
 p0=round(start_frame*sr/fps);p1=p0+round(Nframes*sr/fps)
 before=max(0,p0-sr*24);end=min(round(cfg['total']*sr/fps),p1+sr*24)
 return before,end,p0-before
