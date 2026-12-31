"""An offline, relocatable overview of finished jobs only."""
from common import *
from html import escape
from urllib.parse import quote
head="""<!doctype html><!--Panorama360 local atlas v1--><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Panorama360 · Атлас</title><style>
*{box-sizing:border-box}body{max-width:1180px;background:#f1f5f3;margin:auto;padding:45px 24px;color:#153a39;font:15px/1.5 "Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
header,nav,article{display:flex;align-items:center;gap:14px;flex-wrap:wrap}header{justify-content:space-between}h1{font-size:30px;font-weight:650;margin:3px 0}
p,small{color:#52716c;margin:0}b,a{color:#0a7062}input,select{background:white;border:1px solid #c7d7d2;border-radius:8px;padding:10px;font:inherit;color:inherit}
input{flex:1;min-width:180px}nav{margin:28px 0 18px}article{padding:18px 22px;background:white;border-radius:14px;margin-bottom:12px;border:1px solid #dde7e3}
article[hidden]{display:none}article div{flex:1;min-width:280px;overflow-wrap:anywhere}h2{font-size:17px;margin:3px 0}article span{min-width:92px}article span b{display:block;font-size:19px}
a{font-weight:600;text-decoration:none;padding:9px 13px;background:#e6f4f0;border-radius:8px}a:last-child{background:#08685f;color:white}a:hover{opacity:.82}
@media(max-width:600px){body{padding:19px 12px}article{padding:14px}article div{min-width:100%}article span{min-width:70px}}
</style><header><div><b>PANORAMA 360°</b><h1>Атлас записей</h1><p>Откройте отчёт, чтобы послушать источники и сравнить изменения.</p></div><b id="total"></b></header>
<nav><input id="query" type="search" placeholder="Поиск по названию MP4 или WAV" aria-label="Поиск"><select id="filter" aria-label="Отбор"><option value="">Все записи</option><option value="full">Полные</option><option value="test">Пробы</option><option value="cam">Только камера</option><option value="replaced">С подменой</option></select></nav>"""
tail="""<script>
let q=document.getElementById('query'),s=document.getElementById('filter');
function show(){let n=0;for(let el of document.querySelectorAll('article')){el.hidden=!el.className.includes(s.value)||!el.innerText.toLowerCase().includes(q.value.toLowerCase().trim());if(!el.hidden)n++}document.getElementById('total').textContent='Записей · '+n}
q.oninput=s.onchange=show;show()
</script></html>"""
def index_folder(root):
 rows=[]
 for path in sorted(root.glob('*/ready.json'),key=lambda p:p.stat().st_mtime,reverse=True):
  d=path.parent
  if d.is_symlink() or not (d/'p360-job.json').is_file():continue
  try:
   job=read(d/'p360-job.json');s=read(d/'data'/'take.audio.json');ok=read(path)
   if not all((d/k).is_file() and (d/k).stat().st_size==ok['sizes'][k] for k in ('report.html','AmbiX.wav','Panorama.mp4')):continue
   name=escape(Path(job['video']).name)
   sources=' · '.join(dict.fromkeys(escape(x['label']) for x in s['sources'])) or 'Звук камеры'
   seconds=s['seconds'];length=int(round(s['duration']));dur='%d:%02d'%(length//60,length%60)
   method=escape(ok['summary']['method']);folder=quote(d.name,safe='')
   kind='test' if job['test'] else 'full'
   label=('Проба с %.2f с'%(job['start']/float(Fraction(job['rate'])))).replace('.',',') if job['test'] else 'Полная запись'
   group=kind+(' cam' if s['coverage']==0 else '')+(' replaced' if seconds['swap'] or seconds['low'] else '')
   def num(v):return ('%.2f'%v).rstrip('0').rstrip('.').replace('.',',')
   x,y=map(int,job['size'])
   rows.append(f"""<article class="{group}"><div><small>{label} · {dur} · {x} × {y} · {method}</small><h2>{name}</h2><p>{sources}</p></div>
<span>Пара WAV<b>{num(s['coverage'])} %</b></span><span>Подмес НЧ<b>{num(seconds['low'])} с</b></span><span>Подмена<b>{num(seconds['swap'])} с</b></span><a href="{folder}/Panorama.mp4">MP4</a><a href="{folder}/report.html">Отчёт ↗</a></article>""")
  except (KeyError,ValueError,OSError,TypeError):continue
 if not rows:return
 dest=root/'Atlas360.html'
 if dest.exists():
  with dest.open('rb') as f:require(f.read(48).startswith(b'<!doctype html><!--Panorama360 local atlas v1-->'),'В папке уже есть другой Atlas360.html. Он сохранён без изменений.')
 tmpfile=root/('.atlas-%s.tmp'%os.getpid())
 tmpfile.write_text(head+'\n'.join(rows)+tail,encoding='utf-8')
 tmpfile.replace(dest)
 return dest
