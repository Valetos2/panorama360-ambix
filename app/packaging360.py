"""Mux the NVENC shards, preserve v1 + v2 spherical metadata and SA3D, check MP4 tables."""
from common import *
from boxes import *

import hashlib
def tables(path,frames):
 moov=moov_of(path);tbl=list(top(path))
 md=next(q for q in tbl if q[0]==b'mdat')
 assert next(i for k,i,n in tbl if k==b'moov')<md[1]
 clock=[]
 for ty in (b'vide',b'soun'):
  st=stbl(track(moov,ty))
  ts=child(st,b'stts')
  if ty==b'vide':
   assert u32(ts,12)==1 and u32(ts,16)==frames and u32(ts,20)==rate.denominator
   key=child(st,b'stss');kf=np.frombuffer(key[16:],dtype='>u4').astype(int)-1
   assert kf[0]==0 and max(np.diff(np.r_[kf,frames]))<=60
  o=next(a for a in children(st) if kind(a) in (b'stco',b'co64'))
  off=np.frombuffer(o[16:],dtype='>u8' if kind(o)==b'co64' else '>u4').astype(np.int64)
  sizes=child(st,b'stsz')
  assert u32(sizes,12)==0
  lengths=np.frombuffer(sizes[20:],dtype='>u4').astype(np.int64)
  sc=np.frombuffer(child(st,b'stsc')[16:],dtype='>u4').reshape(-1,3).astype(int)
  counts=np.repeat(sc[:,1],np.diff(np.r_[sc[:,0],len(off)+1]))
  assert counts.sum()==len(lengths) and (np.diff(off)>0).all()
  pos=np.cumsum(counts)-counts
  spans=np.add.reduceat(lengths,pos)
  times=pos/fps if ty==b'vide' else (pos-1)*1024/sr
  clock.extend(zip(off,off+spans,times,[ty]*len(off)))
 clock.sort()
 last={b'vide':0,b'soun':0};gap=0;prev=None
 assert clock[0][0]-md[1] in (8,16)
 for i,j,t,k in clock:
  if prev is not None:assert prev==i
  prev=j;last[k]=t;gap=max(gap,abs(last[b'vide']-last[b'soun']))
 assert prev==md[1]+md[2] and gap<.25,gap
 return round(gap*1000,3),kf.tolist()
def mux(id,frames,aac,dest,shards):
 assert not dest.exists()
 meta=tags(moov_of(master(id)))
 reserve=str(max(524288,frames*70+262144))
 stamp=f'hevc_metadata=sample_aspect_ratio=1/1:video_full_range_flag=0:colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:tick_rate={rate.numerator}/{rate.denominator}:num_ticks_poc_diff_one=1'
 with tempfile.TemporaryDirectory(dir=tmp) as folder:
  f=Path(folder);video=f/'timed.mp4';draft=f/'upload.mp4'
  cmd=ff+['-fflags','+genpts','-r',f'{rate.numerator}/{rate.denominator}','-f','hevc','-framerate',f'{rate.numerator}/{rate.denominator}','-raw_packet_size','262144','-i','pipe:0','-an','-map','0:v:0','-c','copy','-tag:v','hvc1','-bsf:v',stamp,'-video_track_timescale',str(rate.numerator),'-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+write_colr',str(video)]
  with sp.Popen(cmd,stdin=sp.PIPE) as p:
   for ix,raw in enumerate(shards):
    progress(89+4*ix/len(shards),'Сборка видеодорожки · %d из %d'%(ix+1,len(shards)))
    with Path(raw).open('rb') as src:
     while True:
      data=src.read(4*1024**2)
      if not data:break
      stop();p.stdin.write(data)
   p.stdin.close();assert p.wait()==0
  progress(94,'Добавление AmbiX и метаданных сферы')
  media_run(ff+['-i',str(video),'-i',str(aac),'-map','0:v:0','-map','1:a:0','-c','copy','-video_track_timescale',str(rate.numerator),'-max_interleave_delta','0','-moov_size',reserve,'-metadata','title='+dest.stem,str(draft)])
  m0=moov_of(draft);before=moov_of(video)
  for t in (b'stts',b'stsz'):
   assert child(stbl(track(before,b'vide')),t)==child(stbl(track(m0,b'vide')),t)
  atoms=list(top(draft));idx=next(i for i,item in enumerate(atoms) if item[0]==b'moov')
  (_,start,oldsize),(name,pad,padsize)=atoms[idx:idx+2]
  assert name==b'free' and pad==start+oldsize
  moov=fix_moov(m0,meta)
  assert tags(moov)==meta
  remaining=oldsize+padsize-len(moov)
  assert remaining>=8
  with draft.open('r+b') as dst:
   dst.seek(start)
   dst.write(moov+box(b'free',bytes(remaining-8)))
   assert dst.tell()==pad+padsize
   dst.flush();os.fsync(dst.fileno())
  report=validate(id,draft,frames)
  draft.rename(dest)
 return report
def validate(id,draft,frames):
 assert tags(moov_of(draft))==tags(moov_of(master(id)))
 data=json.loads(sp.check_output([ffprobe,'-v','error','-show_streams','-of','json',str(draft)]))
 v,a=data['streams']
 assert v['codec_name']=='hevc' and v['width']==w and v['height']==h and v['color_range']=='tv',v
 assert all(v[k]=='bt709' for k in ('color_space','color_primaries','color_transfer'))
 assert v['r_frame_rate']==v['avg_frame_rate']==f'{rate.numerator}/{rate.denominator}' and int(v['nb_frames'])==frames
 assert any(x.get('projection')=='equirectangular' for x in v['side_data_list'])
 assert a['channels']==4 and a['sample_rate']=='48000' and a['codec_name']=='aac'
 delta=abs(float(a['duration'])-float(v['duration']))
 assert delta<.04,(delta,v['duration'],a['duration'])
 gap,kf=tables(draft,frames)
 print('validated',id,frames,v['duration'],a['duration'],gap,'ms',flush=True)
 return dict(frames=frames,bytes=draft.stat().st_size,seconds=round(frames/fps,4),delta=round(delta,5),maxGapMs=gap,bitrate=int(v['bit_rate']),aac=int(a['bit_rate']),keys=kf)
def finish(parts):
 dest=out/'Panorama.mp4'
 if dest.is_file():
  report=validate('take',dest,Nframes)
  save(out/'data'/'container.json',report)
  return report
 report=mux('take',Nframes,out/'audio'/'take.m4a',dest,parts)
 save(out/'data'/'container.json',report)
 return report
