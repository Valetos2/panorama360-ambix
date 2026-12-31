"""Build from a clean source tree. No downloads, SDK, media or existing project folders."""
from pathlib import Path
import argparse, base64, html, os, re, shutil, subprocess, zipfile, hashlib

root = Path(__file__).resolve().parent
out = root / 'build' / 'Panorama360'
site = root / 'build' / 'web'
app = out / 'app'
version = '1.2.1'
inputs = ('atlas.py boxes.py common.py fingerprint.py gpu.py index.py main.py match.py mix.py '
          'orient.py packaging360.py profile.json report.html report.py seam.cu spatial.py '
          'speed.py sphere.cu sync.py video.py worker.py').split()

def read(path):
    return (root/path).read_text(encoding='utf-8-sig')

def write(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(data,encoding='utf-8',newline='\n')

def copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(root/src,dst)

def field():
    css='\n'.join(read('player/'+f+'.css') for f in ('panel','field','view'))
    license_text=read('player/LICENSE-Omnitone.txt')
    js=[read('player/'+f+'.js') for f in ('omnitone-foa','output','field-dsp','field','view')]
    def inline(extra):
        return ('<style>'+css+'</style>\n<script type="text/plain" id="panorama-license">'+read('LICENSE')+
                '</script>\n<script type="text/plain" id="omnitone-license">'+license_text+
                '</script>\n'+''.join('<script>\n'+s+'\n</script>\n' for s in js+extra))
    write(app/'field.inc',inline([read('player/ambi.js')]))
    player=read('player.html').replace('<!--AUDIO_PLAYER-->',inline([]))
    write(out/'AmbiX.html',player)
    write(site/'AmbiX.html',player)
    # Keep network playback separate from the offline player and the ZIP.
    examples=read('web/examples.html').replace('<!--AUDIO_PLAYER-->',inline([]))
    examples=examples.replace('/*EXAMPLE_CSS*/',read('web/examples.css'))
    write(site/'examples.html',examples.replace('/*EXAMPLE_JS*/',read('web/examples.js')))

def desktop(gpu):
    dotnet=Path(os.environ['WINDIR'])/'Microsoft.NET'/'Framework64'/'v4.0.30319'
    def compile_cs(name,target,refs,resources):
        subprocess.run([str(dotnet/'csc.exe'),'/nologo','/target:'+target,'/platform:x64','/optimize+',
                        '/codepage:65001','/out:'+str(out/(name+'.exe')),'/win32manifest:app.manifest',
                        '/win32icon:panorama.ico']+['/resource:'+f+','+f for f in resources]+
                       ['/r:'+str(f) for f in refs]+['Window.cs' if name=='Panorama360' else name+'.cs'],
                       cwd=root,check=True)
    refs=['System.Xaml.dll','System.Windows.Forms.dll','System.Web.Extensions.dll','System.Drawing.dll']
    refs += [dotnet/'WPF'/f for f in ('WindowsBase.dll','PresentationCore.dll','PresentationFramework.dll')]
    compile_cs('Panorama360','winexe',refs,['Window.xaml'])
    compile_cs('Setup','exe',['System.IO.Compression.dll','System.IO.Compression.FileSystem.dll'],['dependencies.txt'])
    subprocess.run(['cmd.exe','/d','/c','build-cpu.cmd'],cwd=root,check=True)
    copy('app/PanoramaCPU.dll',app/'PanoramaCPU.dll')
    if gpu:
        import build_gpu
        build_gpu.gpu()
    elif (app/'sphere.ptx').exists():
        raise SystemExit('GPU build present. Move build/ aside before building CPU only.')
    for f in ['dependencies.txt','THIRD-PARTY.txt','LICENSE']:
        copy(f,out/f)
    copy('player/LICENSE-Omnitone.txt',out/'LICENSE-Omnitone.txt')

def guide():
    blocks=[]
    for p in read('GUIDE.md').strip().split('\n\n'):
        if p.startswith('    '):
            blocks.append('<pre><code>'+html.escape(p.strip())+'</code></pre>')
        elif p.startswith('#'):
            level=p.split(' ',1)[0].count('#')
            blocks.append('<h{0}>{1}</h{0}>'.format(level,html.escape(p.lstrip('# '))))
            if p.startswith(('## Плеер','## Быстрый старт')):
                name='player' if p.startswith('## Плеер') else 'windows'
                alt='Направление тестового шума в плеере' if name=='player' else 'Главное окно Panorama360'
                image=base64.b64encode((root/'docs'/(name+'.png')).read_bytes()).decode('ascii')
                blocks.append(f'<img style="display:block;width:100%;border-radius:12px;margin:1.4em auto" alt="{alt}" loading="lazy" src="data:image/png;base64,{image}">')
        elif p.startswith('- ') or p.startswith('1. '):
            tag='ul' if p.startswith('- ') else 'ol'
            rows=[html.escape(re.sub(r'^(-|\d+\.) ','',line)) for line in p.splitlines() if line.strip()]
            blocks.append('<'+tag+'><li>'+'</li><li>'.join(rows)+'</li></'+tag+'>')
        else:
            blocks.append('<p>'+html.escape(p)+'</p>')
    page=read('web/guide.html').replace('<!--GUIDE-->','\n'.join(blocks))
    write(out/'guide.html',page)
    write(site/'guide.html',page)

def website():
    # The allowlist intentionally excludes downloads, local engines, projects and logs.
    for f in inputs:
        copy('app/'+f,app/f)
    if read(out/'dependencies.txt')!=read('dependencies.txt'):
        raise SystemExit('Manifest changed. Rebuild Setup.exe before publishing.')
    files=['Panorama360.exe','Setup.exe','guide.html','AmbiX.html','LICENSE','LICENSE-Omnitone.txt',
           'THIRD-PARTY.txt','dependencies.txt']
    files+=['app/'+f for f in inputs+['PanoramaCPU.dll','field.inc']]
    if (app/'sphere.ptx').exists():
        files+=['app/sphere.ptx']+['app/'+f.name for f in sorted(app.glob('sphere*.cubin')) if re.fullmatch(r'sphere\d+\.cubin',f.name)]
    archive=site/f'Panorama360-{version}-win-x64.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for f in files:
            entry=zipfile.ZipInfo('Panorama360/'+f)
            entry.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(entry,(out/f).read_bytes(),compresslevel=9)
    copy('panorama.ico',site/'panorama.ico')
    for f in ('THIRD-PARTY.txt','LICENSE-Omnitone.txt'):
        copy(out/f,site/f)
    copy('LICENSE',site/'LICENSE.txt')
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    index=read('web/index.html').replace('@@VERSION@@',version).replace('@@ZIP@@',archive.name)
    index=index.replace('/*STYLE*/',read('web/site.css')).replace('/*GLOBE*/',read('web/globe.js'))
    index=index.replace('@@SIZE@@',str(round(archive.stat().st_size/1024))).replace('@@HASH@@',digest)
    write(site/'index.html',index)
    checks=[]
    for f in [archive,site/'AmbiX.html']:
        checks.append(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name)
    write(site/'SHA256SUMS.txt','\n'.join(checks)+'\n')
    print(site)

if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--player',action='store_true',help='Only build the standalone HTML player and guide')
    args.add_argument('--gpu',action='store_true',help='Also compile CUDA kernels using local NVRTC')
    args.add_argument('--web',action='store_true',help='Update static site using existing desktop binaries')
    flags=args.parse_args()
    field()
    guide()
    if not flags.player:
        if not flags.web:
            desktop(flags.gpu)
        website()
