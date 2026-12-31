from common import *
def report(s,check,method):
 info={k:cfg[k] for k in ('video','raw','project','size','start','test','keys','seam','repair','rate','bitrate')}
 if info['project']:info['project']=str(Path(info['project']).resolve())
 info.update(method=method,fps=fps,mux={k:v for k,v in check.items() if k!='keys'},warnings=warnings,zoom=(out/'audio'/'take-zoom.m4a').exists())
 data=json.dumps(dict(job=info,a=s),ensure_ascii=False,allow_nan=False).replace('<','\\u003c')
 html=(here/'report.html').read_text(encoding='utf8').replace('<!--AUDIO_PLAYER-->',(here/'field.inc').read_text(encoding='utf8')).replace('/*PAYLOAD*/',data)
 temp=tmp/'report.tmp'
 temp.write_text(html,encoding='utf8');temp.replace(out/'report.html')
 return dict(zoom=s['coverage'],swap=s['seconds']['swap'],method=method,warnings=warnings)
