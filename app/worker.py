"""Resume only completed phases, publish the final MP4 after quality checks."""
from common import *
def process():
 for name in [tmp,out/'data',out/'audio']:name.mkdir(exist_ok=True,parents=True)
 for line in cfg['notes']:warn(line)
 progress(1,'Проверка исходников и свободного места')
 length=Nframes/fps
 room(out,1.1e9+length*(cfg['bitrate']*1.e6/8*3.4+5.e6))
 task='take'
 metadata=out/'data'/'take.audio.json'
 if not metadata.is_file():
  from mix import export
  s=export(task)
 else:
  s=read(metadata)
  for line in s['warnings']:warn(line)
 from video import render
 from packaging360 import finish
 from report import report
 parts,method=render()
 progress(89,'Сборка HEVC и пространственного AAC')
 check=finish(parts)
 progress(98,'Проверка и подготовка отчёта')
 summary=report(s,check,method)
 names=['Panorama.mp4','AmbiX.wav','report.html','audio/take-mix.m4a','audio/take-camera.m4a','data/take.audio.json','data/container.json']
 if (out/'audio'/'take-zoom.m4a').is_file():names.append('audio/take-zoom.m4a')
 for label,track in s.get('spatial',{}).get('tracks',{}).items():
  names.extend('audio/ambi/'+label+'-'+str(j)+'.js' for j in range(track['count']))
 save(out/'ready.json',dict(summary=summary,sizes={q:(out/q).stat().st_size for q in names}))
 if (out/'error.json').is_file():
  try:(out/'error.json').replace(out/'previous-error.json')
  except OSError:pass
 for f in tmp.iterdir():
  if f.is_file() and not f.is_symlink() and f.resolve().parent==tmp.resolve() and (re.fullmatch(r'part-\d{7}\.hevc',f.name) or re.fullmatch(r'(takeh|cam[a-z0-9]+i|wav[a-z0-9]+)\.f32',f.name)):
   try:f.unlink()
   except OSError:pass
 progress(100,'Готово')
if __name__=='__main__':
 try:process()
 except Paused:sys.exit(3)
 except Exception as e:
  traceback.print_exc()
  msg=str(e) or 'Не пройдена проверка. Подробности в process.log'
  save(out/'error.json',dict(message=msg,when=str(dt.datetime.now())))
  sys.exit(1)
