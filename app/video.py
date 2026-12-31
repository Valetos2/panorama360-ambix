"""Resumable HEVC encode. CPU and CUDA implement the same spherical mapping."""
from common import *
import ctypes as C
GROUP=1800
def update(at):
 stop()
 if at%120==0 or at==Nframes or at==1:
  progress(51+37*at/Nframes,'Видео · %d из %d кадров'%(at,Nframes))
  room(tmp,1.05e9)
def gpu_part(i,n,dest,warp):
 import PyNvVideoCodec as nv
 base=start_frame+i
 dec=nv.ThreadedDecoder(str(master()),buffer_size=3,use_device_memory=True,start_frame=base)
 pan,tilt=angles('take',np.arange(i,i+n))
 bps=cfg['bitrate']*1000000
 enc=nv.CreateEncoder(w,h,'NV12',False,codec='hevc',bitrate=str(bps),maxbitrate=str(int(bps*1.35)),fps=str(round(fps)),preset='P4',tuning_info='high_quality',rc='vbr',bf='0',gop='60',aq='1')
 nout=0
 with dest.open('wb') as f:
  def put(packets):
   nonlocal nout
   for p in packets:
    require(p['timestamp']==nout,'Неверный порядок кадров NVENC')
    f.write(p['data']);nout+=1
  try:
   tick=Fraction(cfg['timebase'])
   for j in range(n):
    v=dec.get_batch_frames(1)[0]
    require(abs(float(v.timestamp*tick)*fps-base-j)<.05,'Нарушена последовательность исходных кадров')
    warp.run(v,pan[j],tilt[j],cfg['seam'])
    put(enc.Encode(v))
    update(i+j+1)
   put(enc.EndEncode())
  finally:dec.end()
  assert nout==n and f.tell()>0
  f.flush();os.fsync(f.fileno())
def cpu_part(i,n,dest):
 progress(51+37*i/Nframes,'HEVC на процессоре · %d кадров'%n)
 lib=C.CDLL(str(here/'PanoramaCPU.dll'))
 transform=lib.process_frame
 transform.argtypes=[C.c_void_p,C.c_void_p,C.c_int,C.c_int,C.c_float,C.c_float,C.c_int]
 transform.restype=C.c_int
 pan,tilt=angles('take',np.arange(i,i+n))
 size=w*h*3//2;raw=bytearray(size);result=bytearray(size)
 inp=C.addressof((C.c_char*size).from_buffer(raw));dst=C.addressof((C.c_char*size).from_buffer(result))
 ratearg=f'{rate.numerator}/{rate.denominator}'
 decode=ff+['-threads','6','-ss','%.10f'%((start_frame+i)/fps),'-i',str(master()),'-map','0:v:0','-an','-frames:v',str(n),
  '-vf','scale=in_range='+cfg['range']+':out_range=pc:flags=bilinear,format=nv12','-pix_fmt','nv12','-fps_mode','passthrough','-f','rawvideo','-']
 enc=ff[:-1]+['-y','-f','rawvideo','-video_size',str(w)+'x'+str(h),'-pix_fmt','nv12','-framerate',ratearg,'-i','-','-an','-c:v','libx265','-pix_fmt','yuv420p',
      '-preset','ultrafast','-b:v',str(cfg['bitrate'])+'M','-x265-params','pools=6:frame-threads=2:log-level=error:bframes=0:keyint=60:min-keyint=60:scenecut=0:open-gop=0:repeat-headers=1',
      '-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-f','hevc',str(dest)]
 with sp.Popen(decode,stdout=sp.PIPE,bufsize=2**20) as d, sp.Popen(enc,stdin=sp.PIPE,bufsize=2**20) as e:
  try:
   for j in range(n):
    require(d.stdout.readinto(raw)==size,'Видеодекодер вернул неполный кадр')
    require(transform(inp,dst,w,h,pan[j],tilt[j],int(cfg['seam']))==0,'Не удалось пересчитать сферу')
    e.stdin.write(result)
    update(i+j+1)
    if j%10==0:progress(51+37*(i+j+1)/Nframes,'Процессор · %d из %d кадров'%(i+j+1,Nframes))
   e.stdin.close();d.stdout.close()
   require(e.wait()==0 and d.wait()==0,'Ошибка программного кодека HEVC')
  finally:
   if d.poll() is None:d.terminate()
   if e.poll() is None:e.terminate()
def execute(mode):
 warp=None
 if mode=='gpu':
  require(cfg['range']=='pc','Для видео с ограниченным диапазоном используйте процессор')
  from gpu import Warp
  warp=Warp()
 for i in range(0,Nframes,GROUP):
  stop()
  n=min(GROUP,Nframes-i);f=tmp/('part-%07d.hevc'%i);record=f.with_suffix('.json')
  if f.exists() and record.exists() and read(record)['bytes']==f.stat().st_size and read(record)['frames']==n:
   require(read(record)['method']==mode,'Нельзя сменить кодек в середине экспорта')
   update(i+n);continue
  partial=f.with_suffix('.building')
  if mode=='gpu':gpu_part(i,n,partial,warp)
  else:cpu_part(i,n,partial)
  stop()
  assert partial.stat().st_size>100
  partial.replace(f)
  save(record,dict(bytes=f.stat().st_size,frames=n,method=mode))
def render():
 progress(51,'Подготовка панорамы · %d × %d'%(w,h))
 first=tmp/'part-0000000.json'
 enabled=(engine/'packages'/'PyNvVideoCodec').is_dir() and (here/'sphere.ptx').exists()
 if cfg['backend']=='gpu' and not enabled:
  raise RuntimeError('Модуль NVIDIA не установлен. Выберите процессор или установите вариант с NVIDIA в новой папке.')
 gpu=enabled and cfg['backend']!='cpu' and (not first.exists() or read(first)['method']=='gpu')
 if gpu:
  done=sp.run([sys.executable,'-B','-u',str(here/'video.py')],stdout=sys.stdout,stderr=sys.stdout)
  if done.returncode==3:raise Paused()
  if done.returncode:
   print('NVIDIA exit',done.returncode,flush=True)
   if cfg['backend']=='gpu' or first.exists():raise RuntimeError('Ошибка NVIDIA. Подробности в process.log. Можно выбрать режим «Процессор».')
   warn('Ускоритель недоступен. Использован программный HEVC.');gpu=False
 if not gpu:execute('cpu')
 return [str(tmp/('part-%07d.hevc'%i)) for i in range(0,Nframes,GROUP)],'NVIDIA' if gpu else 'CPU'
if __name__=='__main__':
 try:execute('gpu')
 except Paused:sys.exit(3)
