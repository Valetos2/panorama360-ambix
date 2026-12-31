"""Read the selected file set only. Filename matches are used to find the Studio timeline,
never to authorize a recorder replacement."""
from common import *
from boxes import tags,moov_of
def documents():
 import ctypes as c
 p=c.create_unicode_buffer(2048)
 return Path(p.value) if c.windll.shell32.SHGetFolderPathW(None,5,None,0,p)==0 else Path.home()/'Documents'
def studio_paths(s):
 if s:
  p=Path(s)
  if p.is_file():return [p]
  require(p.is_dir(),'Папка проектов Studio не найдена')
  return sorted(p.rglob('*.insprj'))+sorted(p.glob('*.json'))
 roots={documents()/'Insta360'/'Studio'/'FootageProject',Path.home()/'Documents'/'Insta360'/'Studio'/'FootageProject'}
 return [p for d in roots if d.is_dir() for p in sorted(d.glob('*/footage_project.insprj'))]
def codes(s):
 return re.search(r'(?:VID|PRO_VID)_(\d{8}_\d{6})_(?:\d\d_)?(\d{3,5})(?:_(\d{3,5}))?',s,re.I)
def read_projects(s):
 ret=[]
 for f in studio_paths(s):
  try:
   j=read(f);q=next(t for t in j['projects'] if t['id']==j['selectedId'])
   url=q['clip'].get('url') or j['id']
   parts=re.findall(r'[^/\\]+?\.insv',url,flags=re.I)
   if not parts:continue
   m=re.search(r'\.insvVID_(\d+)_(\d+)\.insv$',url,re.I)
   count=1 if not m else int(m[2])-int(m[1])+1
   if count<1 or count>100:continue
   ret.append((f,Path(parts[0]).stem,count,q))
  except (ValueError,StopIteration,KeyError,OSError,TypeError):
   if s and Path(s).is_file():raise ValueError('Не распознан выбранный проект Studio')
 return ret
def resolve(video,options,projs,raws,v):
 rawPath=options.get('raw','');projPath=options.get('studio','')
 single=bool(rawPath and Path(rawPath).is_file())
 selected=bool(projPath and Path(projPath).is_file())
 def same(a,b):
  t,u=codes(a),codes(b)
  return a.lower()==b.lower() or (t and u and t[1]==u[1] and t[2]==u[2])
 basename=Path(rawPath).stem if single else video.stem
 near=[q for q in projs if selected or same(q[1],basename)]
 potential=[]
 for f,name,split,q in near:
  r=q['roughcut']
  n=r['totalFrames']-r['leftTrim']-r['rightTrim']+1
  if abs(n-int(v['nb_frames']))<=1 and abs(float(q['clip']['fps'])-float(Fraction(v['avg_frame_rate'])))<.001:potential.append((f,name,split,q))
 project=None;pf=None;points=[];rates=[];notes=[]
 if selected and not potential:raise ValueError('У выбранного проекта и MP4 не совпадают длительность или частота кадров')
 if len(potential)>1:raise ValueError('Несколько проектов совпали. Выберите конкретный файл .insprj')
 if potential:
  pf,basename,split,project=potential[0]
  clip=project['clip'];r=project['roughcut']
  rates=clip.get('play_rate_track',{}).get('play_rate_model_list',[])
  for a in rates:
   require(a['minPlayRate']==a['maxPlayRate'] and a['minPlayRate']>=1,'Переменное ускорение не поддерживается')
  if options.get('pan',True):
   for pt in clip.get('key_frame_track',{}).get('node_list',[]):
    if pt['node_type']!=0:
     require(pt.get('type')==1 and pt.get('point1X')==pt.get('point1Y') and pt.get('point2X')==pt.get('point2Y'),'Нелинейный переход Studio. Проверьте проект или отключите перенос ракурсов')
     continue
    require(pt.get('roll',0)==0,'Ключи с креном не поддерживаются')
    points.append([float(pt['time']-r['leftTrim']),float(pt['pan']),float(pt['tilt'])])
   require(all(a[0]<b[0] for a,b in zip(points,points[1:])),'Нарушена последовательность ключей Studio')
  trim=r['leftTrim']
 else:
  split=1;trim=0
  if options.get('pan',True):notes.append('Подходящего проекта Studio нет. Сохраняется направление экспортированной панорамы.')
  m=codes(video.stem)
  if m and m[3] and 0<=int(m[3])-int(m[2])<100:split=1+int(m[3])-int(m[2])
 if single:
  first=Path(rawPath).resolve()
 else:
  matches=[p for p in raws if same(p.stem,basename)]
  if len(matches)>1:raise ValueError('Найдено несколько INSV. Укажите первый файл вручную.')
  first=matches[0] if matches else None
  if not rawPath and not first:
   first=next((x for x in video.parent.glob('*.insv') if same(x.stem,basename)),None)
 if first is None and rawPath and options.get('zoom'):raise ValueError('Не найден соответствующий INSV. Выберите исходный файл или очистите поле INSV для оценки по MP4.')
 chain=[first] if first else []
 if first and split>1:
  label=first.stem.rsplit('_',1)[-1]
  require(label.isdigit(),'Не распознан номер первой части INSV')
  for j in range(1,split):
   f=first.with_name(first.stem[:-len(label)]+str(int(label)+j).zfill(len(label))+first.suffix)
   require(f.is_file(),'Отсутствует часть съёмки '+f.name);chain.append(f)
 if not first and options.get('zoom'):notes.append('Без INSV возможна только приближённая оценка поворота по двум записям. Ненадёжные участки останутся на камере.')
 return dict(raw=[str(f) for f in chain],project=str(pf) if pf else '',keys=points,trim=trim,rates=rates,notes=notes)
def inspect(video,options,projs,raws):
 meta=probe(video);v=video_stream(meta);a=audio_stream(meta)
 require(v.get('codec_name')=='hevc' and v.get('width')==v.get('height',0)*2 and 64<=v['width']<=8192 and v['height']%2==0,'Нужен экспорт Studio HEVC 360° с развёрткой 2:1, до 8192 пикселей по ширине.')
 require(v['pix_fmt'] in ['yuv420p','yuvj420p'] and v.get('color_space','bt709')=='bt709','Нужна 8-битная панорама 4:2:0 BT.709 без HDR.')
 require(check_sound(meta),'Нужна дорожка пространственного звука AmbiX, 4 канала, 48 кГц.')
 require(v.get('nb_frames') and v.get('r_frame_rate')==v.get('avg_frame_rate'),'Нужна постоянная частота кадров.')
 try:tags(moov_of(video))
 except Exception as e:raise ValueError('Не удалось подтвердить Studio 360° и SA3D. В Studio выберите сферический экспорт с пространственным звуком.') from e
 frameRate=Fraction(v['avg_frame_rate'])
 require(10<=float(frameRate)<=60,'Частота кадров за пределами 10–60.')
 n=int(v['nb_frames']);isTest=bool(options.get('test'))
 start=round(float(options.get('at',0))*float(frameRate)) if isTest else 0
 count=min(round(12*float(frameRate)),n-start) if isTest else n
 require(start>=0 and count>=float(frameRate),'До конца ролика меньше секунды. Выберите другую позицию.')
 info=resolve(video,options,projs,raws,v)
 return dict(**info,video=str(video.resolve()),rate=str(frameRate),size=[v['width'],v['height']],range=v.get('color_range','pc' if v['pix_fmt']=='yuvj420p' else 'tv'),timebase=v.get('time_base'),total=n,count=count,start=start,test=isTest)
def sources(options):
 paths=options.get('videos') or []
 require(paths,'Добавьте панораму MP4 или папку с панорамами.')
 require(not options.get('strict') or options.get('zoom'),'Для обязательной пары укажите WAV или папку с записями.')
 videos=list(dict.fromkeys(p for path in paths for p in enum_files(path,{'.mp4'})))
 require(videos,'В папке нет файлов MP4.')
 if len(videos)>1:
  for field in ('raw','studio','zoom'):
   if options.get(field) and Path(options[field]).is_file():raise ValueError('Для очереди из нескольких роликов укажите папки с исходниками.')
 projs=read_projects(options.get('studio',''))
 raws=enum_files(options.get('raw',''),{'.insv'})
 wavs=enum_files(options.get('zoom',''),{'.wav'})
 if options.get('zoom') and not wavs:raise ValueError('В указанном месте нет записей WAV.')
 if options.get('raw') and not raws:raise ValueError('В указанном месте нет INSV.')
 return videos,projs,raws,wavs
