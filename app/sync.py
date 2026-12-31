"""Per-shot discovery, sample alignment, clock drift and nonoverlapping coverage."""
from match import *
from fingerprint import signature,offsets,locate,scan_wavs
from speed import center
def ranges(before,end):
 curves=sorted(cfg['rates'],key=lambda x:x['startTime'])
 pos=0;warped=0;normal=[];fast=[]
 for ev in curves:
  a=int(ev['startTime']);b=int(ev['endTime']);k=ev['minPlayRate']
  require(pos<=a<b,'Перекрывающиеся участки изменения скорости.')
  if pos<a:normal.append((pos,a,warped))
  left=(a-warped-cfg['trim'])/fps;right=left+(b-a)/(fps*k)
  if k!=1:fast.append([left,right,k])
  warped+=(b-a)*(1-1/k);pos=b
 normal.append((pos,10**11,warped))
 base=0;segments=[]
 for j,path in enumerate(cfg['raw'] or [None]):
  length=int(video_stream(probe(path))['nb_frames']) if path else 10**11
  for a,b,delta in normal:
   L=max(a,base);R=min(b,base+length)
   if L>=R:continue
   lag=round((cfg['trim']+delta-base)*sr/fps)+before
   lo=max(0,round((L-cfg['trim']-delta)*sr/fps)-before)
   hi=min(end-before,round((R-cfg['trim']-delta)*sr/fps)-before)
   if not cfg['project'] and len(cfg['raw'])<=1:lo,hi=0,end-before
   if hi-lo>2*sr:segments.append((lo,hi,j,path,lag))
  base+=length
 return sorted(segments),fast
def raw_match(course,H,fast):
 lo,hi,j,path,expected=course
 if not path:return 'MP4',dict(offset=0,mode='intensity'),H,lo,hi
 first=max(0,expected+lo-3*sr) if cfg['project'] else 0
 last=expected+hi+3*sr if cfg['project'] else None
 label='cam'+key([path,first,last])[:10]
 decode(path,label+'i',first,last)
 A=pcm(label+'i')
 if fast:
  match=center(A,H,lo,hi,expected-first)
 else:
  guess=expected-first
  match=fit(A,H,lo,hi,guess,camref=True)
  if not match or match['windows']<min(5,match['tested']*.5):
   for rough in offsets(signature(A),signature(H[lo:hi])):
    match=fit(A,H,lo,hi,rough['guess']-lo,camref=True)
    if match and match['windows']>=max(3,match['tested']*.15):break
  require(match and match['windows']>=max(2,match['tested']*.1),'У INSV и MP4 не совпадает исходный звук. Проверьте проект, обрезку и файлы.')
 match.update(file=path,sourceFirst=first)
 a=int(match['offset'])
 return label,match,A,max(lo,-a),min(len(A)-a,hi)
def analyze_rec(zpath,Z,reference,lo,hi,descriptor,quick,position):
 pk=offsets(Z,descriptor)
 if not pk:return
 for q in pk[:2]:
  # Reject noise peaks before doing sample-rate refinement on an entire album.
  if not quick and q['significance']<3.2 and q['score']<.08:continue
  lag=q['guess']
  n=len(reference);f0=max(0,lag-12*sr);f1=min(round(duration(probe(zpath))*sr),lag+n+12*sr)
  if f1<=f0+sr*2:continue
  rec='wav'+key([zpath,f0,f1])[:10]
  decode(zpath,rec,f0,f1)
  zoom=pcm(rec)
  zh=locate(zoom,reference,lag-f0)
  if not zh:continue
  # The match is in the local window. Rebase to the processing context.
  zh['offset']-=lo*(1+zh['rate']/sr)
  zh['first']+=lo/sr;zh['last']+=lo/sr
  zh['score']=q['score']
  zh['sourceFirst']=f0
  marker=tone(zoom) if f0==0 else 0
  begin=max(lo,math.ceil((marker-zh['offset'])/(1+zh['rate']/sr)))
  finish=min(hi,math.floor((len(zoom)-zh['offset']-4)/(1+zh['rate']/sr)))
  if finish-begin<sr*1.5:continue
  meta=probe(zpath);stamp1=date(probe(position));stamp2=date(meta)
  info=dict(name=rec,path=str(zpath),skip=marker,seconds=duration(meta),label=zpath.name,
    diff=(stamp2-stamp1).total_seconds() if stamp1 and stamp2 else None,
    bwf=stamp2.isoformat(' ') if stamp2 else None,camera_time=stamp1.isoformat(' ') if stamp1 else None)
  return int(begin),int(finish),info,zh
def analyse(id):
 before,end,cut=context()
 progress(2,'Извлечение AmbiX из панорамы')
 decode(master(),id+'h',before,end)
 H=pcm(id+'h')
 require(abs(len(H)-(end-before))<sr*.22,'Звук MP4 короче видеоряда. Проверьте экспорт Studio.')
 result=[];records={};parts,fast=ranges(before,min(end,before+len(H)))
 files=list(map(Path,cfg['wavs']))
 library=scan_wavs(files,Path(cfg['cache'])) if files else []
 if files and not library:raise ValueError('Не найдены пригодные 4-канальные WAV 48 кГц AmbiX.')
 for count,interval in enumerate(parts if library else []):
  p=16+count*12/max(1,len(parts))
  progress(p,'Синхронизация · часть %d из %d'%(count+1,len(parts)))
  name,ha,A,lo,hi=raw_match(interval,H,fast)
  if hi-lo<sr*2:continue
  ref=A[lo+ha['offset']:hi+ha['offset']] if fast and cfg['raw'] else H[lo:hi]
  desc=signature(ref)
  candidates=[]
  for j,(f,Z) in enumerate(library):
   stop()
   info=analyze_rec(f,Z,ref,lo,hi,desc,len(library)==1,ha.get('file',master()))
   if not info:continue
   b,e,rec,z=info
   rec_key=rec['name'];records[rec_key]=rec
   if fast and cfg['raw']:z['reference']='raw'
   candidates.append(dict(b=b,e=e,raw=name,rec=rec_key,z=z,a=ha))
  for s in sorted(candidates,key=lambda v:v['b']):
   if result and result[-1]['e']>s['b']:
    overlap=result[-1]['e']-s['b']
    if overlap>.4*sr:
     raise ValueError('Два WAV подходят к одному месту. Выберите конкретный WAV или уберите дубликат из папки источников.')
    s['b']=result[-1]['e']
   if s['e']-s['b']>=sr:result.append(s)
 if files and not result:
  if cfg.get('explicitWav') or cfg.get('strict'):
   raise ValueError('Надёжного совпадения с WAV нет. Проверьте пару или разрешите использование камеры без пары.')
  warn('Подтверждённой пары WAV нет. Используется звук камеры.')
 summary=dict(sources=list(records.values()),segments=result,fast=fast,contextStart=before,clipOffset=cut)
 save(tmp/(id+'.sync.json'),summary)
 return summary
