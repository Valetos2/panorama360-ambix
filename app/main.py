"""Portable batch front end. One process per video keeps CUDA, memory and caches isolated."""
from common import *
import argparse,msvcrt
from index import sources,inspect
def publish(dest,output,label,summary):
 signal_status('done',folder=str(dest),text=label,summary=summary)
 try:
  from atlas import index_folder
  atlas=index_folder(output)
  if atlas:signal_status('atlas',path=str(atlas))
 except Exception as e:signal_status('warning',text='Атлас не обновился. '+str(e))
def launch(options,scan=False):
 videos,projects,raws,wavs=sources(options)
 output=Path(options['output']).expanduser().resolve()
 if not scan:output.mkdir(parents=True,exist_ok=True)
 k=0
 for i,video in enumerate(videos):
  stop()
  signal_status('item',path=str(video),number=i+1,total=len(videos))
  try:
   job=inspect(video,options,projects,raws)
   job.update(wavs=list(map(str,wavs)),explicitWav=bool(options.get('zoom') and Path(options['zoom']).is_file()),
    strict=bool(options.get('strict')),eq=options.get('eq',True),repair=options.get('repair','auto'),seam=options.get('seam',True),
    backend=options.get('backend','auto'),bitrate=int(options.get('bitrate',120)),version='1.0.0')
   require(job['backend'] in ('auto','gpu','cpu') and job['repair'] in ('auto','filter','off') and 15<=job['bitrate']<=240,'Проверьте параметры экспорта.')
   code=key([job,[stamp(p) for p in [video,*job['raw'],*wavs]],stamp(job['project']) if job['project'] else None])
   dest=output/(video.stem[:66].strip('. ')+(' - test ' if job['test'] else ' - 360 ')+code[:9])
   # Leave the render identity unchanged for resume and older finished folders.
   job.update(out=str(dest),cache=str(output/'.panorama-index'),identity=code,playerVersion='1.2.1')
   signal_status('info',desc='%d × %d · %d INSV · %d WAV · %d ключей'%(*job['size'],len(job['raw']),len(wavs),len(job['keys'])),folder=str(dest))
   if scan:continue
   if dest.exists() and not (dest/'p360-job.json').exists():
    require(not any(dest.iterdir()),'Выходная папка уже содержит чужие файлы.')
   dest.mkdir(parents=True,exist_ok=True)
   with (dest/'.lock').open('ab') as lock:
    lock.seek(0)
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:raise RuntimeError('Эта запись уже обрабатывается.')
    task=dest/'p360-job.json'
    if task.exists():require(read(task)['identity']==code,'Эти результаты относятся к другому заданию.')
    else:save(task,job)
    if (dest/'ready.json').is_file():
     ok=read(dest/'ready.json')
     require(all((dest/f).is_file() and (dest/f).stat().st_size==size for f,size in ok['sizes'].items()),'Готовый результат перемещён или изменён. Выберите другую папку вывода.')
     publish(dest,output,'Уже готово',ok['summary']);continue
    status=0
    with (dest/'process.log').open('a',encoding='utf8') as log:
     with sp.Popen([sys.executable,'-B','-u',str(here/'worker.py')],stdout=sp.PIPE,stderr=sp.STDOUT,env=dict(os.environ,P360_JOB=str(task)),encoding='utf8',errors='replace') as p:
      for line in p.stdout:
       log.write(line);log.flush()
       if line.startswith('@360 '):print(line.rstrip())
      status=p.wait()
    if status==3:raise Paused()
    if status!=0 or not (dest/'ready.json').exists():
     err=read(dest/'error.json')['message'] if (dest/'error.json').is_file() else 'Не завершён этап. Подробности в process.log'
     raise RuntimeError(err)
    publish(dest,output,'Готово',read(dest/'ready.json')['summary'])
  except Paused:raise
  except Exception as e:
   k+=1;signal_status('error',path=str(video),text=str(e) or type(e).__name__)
 signal_status('finished',errors=k,total=len(videos))
 return 1 if k else 0
def main():
 a=argparse.ArgumentParser(description='Panorama360 · offline 360° processing')
 for name in ['config','pause','raw','studio','zoom','output']:a.add_argument('--'+name)
 a.add_argument('--video',action='append')
 for name in ['test','strict','scan','no-pan','no-eq','no-seam']:a.add_argument('--'+name,action='store_true')
 a.add_argument('--at',type=float,default=0);a.add_argument('--bitrate',type=int,default=120)
 a.add_argument('--backend',default='auto');a.add_argument('--repair',default='auto')
 args=a.parse_args()
 if args.pause:os.environ['P360_PAUSE']=str(Path(args.pause).resolve())
 opts=read(args.config) if args.config else dict(vars(args),videos=args.video,pan=not args.no_pan,eq=not args.no_eq,seam=not args.no_seam)
 require(opts.get('output'),'Укажите, куда сохранять результаты.')
 return launch(opts,args.scan)
if __name__=='__main__':
 try:sys.exit(main())
 except Paused:signal_status('paused',text='Приостановлено');sys.exit(3)
 except Exception as e:signal_status('error',text=str(e) or type(e).__name__);sys.exit(2)
