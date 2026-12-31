"""Run with build/Panorama360/engine/python.exe -B tests/roundtrip.py [cpu|gpu].

Temporary, synthetic media only. Use the same entry points as a real export.
The .insv stand-in is a regular MP4 with unrotated audio. It does not exercise
camera-specific metadata or the lens stitching performed by Studio.
"""
import json
from pathlib import Path
import subprocess as sp
from struct import pack
import sys
import tempfile

import numpy as np
from scipy.io.wavfile import write
from scipy.spatial.transform import Rotation
from boxes import box, fix_moov, moov_of, tags, top

engine = Path(sys.executable).parent
sr = 48000


def spherical_boxes():
    projection = box(b'proj', box(b'prhd',bytes(16)) + box(b'equi',bytes(20)))
    sphere = box(b'sv3d', box(b'svhd',bytes(4)+b'Panorama360 test\0') + projection)
    xml = (b'<rdf:SphericalVideo xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
           b'xmlns:GSpherical="http://ns.google.com/videos/1.0/spherical/">'
           b'<GSpherical:Spherical>true</GSpherical:Spherical>'
           b'<GSpherical:Stitched>true</GSpherical:Stitched>'
           b'<GSpherical:StitchingSoftware>test</GSpherical:StitchingSoftware>'
           b'<GSpherical:ProjectionType>equirectangular</GSpherical:ProjectionType>'
           b'</rdf:SphericalVideo>')
    uuid = box(b'uuid',bytes.fromhex('ffcc8263f8554a938814587a02521fdd')+xml)
    sa3d = box(b'SA3D',pack('>BBIBBIIIII',0,0,1,0,0,4,0,1,2,3))
    return [box(b'st3d',bytes(5)), sphere, uuid, sa3d]


def generate(path, audio):
    args = [engine/'ffmpeg.exe','-v','error','-n','-f','lavfi','-i',
            'testsrc2=s=1024x512:r=30000/1001:d=18','-f','f32le',
            '-channel_layout','4.0','-ar',str(sr),'-i','-',
            '-vf','scale=out_range=pc:flags=bilinear','-color_range','pc',
            '-colorspace','bt709','-pix_fmt','yuv420p','-tag:v','hvc1',
            '-c:v','libx265','-preset','ultrafast','-x265-params',
            'pools=3:log-level=error:bframes=0:range=full','-c:a','aac',
            '-b:a','512k','-moov_size','524288','-f','mp4',path]
    sp.run(args,input=audio.tobytes(),check=True)
    atoms = list(top(path))
    i = next(i for i,item in enumerate(atoms) if item[0]==b'moov')
    (_,start,size),(name,pad,padsize) = atoms[i:i+2]
    assert name==b'free' and pad==start+size
    moov=fix_moov(moov_of(path),spherical_boxes())
    with path.open('r+b') as dst:
        dst.seek(start)
        dst.write(moov+box(b'free',bytes(size+padsize-len(moov)-8)))


def run(folder, mode):
    n = 18*sr
    x = np.random.default_rng(42).normal(size=(n,4)).astype('f')*.036
    t = np.arange(n)/sr
    x[:,0]*=2
    x[:,1:]+=x[:,0:1]*np.array([.22,.19,.25])
    camera = x.copy()
    for i in range(0,n,sr):
        v=t[i:i+sr]
        rot=Rotation.from_euler('zy',np.column_stack((.44*np.sin(.44*v),.27*np.cos(.72*v))))
        camera[i:i+sr,[3,1,2]]=rot.apply(x[i:i+sr,[3,1,2]])
    generate(folder/'sphere.mp4',camera)
    generate(folder/'rig.insv',x)
    recorder = np.zeros((n+3*sr,4),dtype='f')
    clip = recorder[2*sr:2*sr+n]
    clip[:]=x
    clip[:,[3,1,2]]=Rotation.from_euler('z',-13.,degrees=True).apply(x[:,[3,1,2]])
    clip[4*sr:6*sr,0]+=.21*np.sin(2*np.pi*39*t[:2*sr])
    clip[10*sr:11*sr,:]=np.clip(clip[10*sr:11*sr,:]+1.5*np.sin(2*np.pi*53*t[:sr,None]),-1.,1.)
    write(folder/'rec.wav',sr,recorder)
    cmd = [sys.executable,'-B',engine.parent/'app'/'main.py','--video',folder/'sphere.mp4',
           '--raw',folder/'rig.insv','--zoom',folder/'rec.wav','--studio',folder,
           '--strict','--bitrate','15','--backend',mode,'--output',folder/'out']
    sp.run(cmd,check=True)
    assert (folder/'out'/'Atlas360.html').is_file()
    job = next((folder/'out').glob('*/ready.json')).parent
    audio=json.loads((job/'data'/'take.audio.json').read_text(encoding='utf-8'))
    s=audio['segments'][0]
    assert abs(s['z']['offset']/sr-2)<.01 and s['mode']=='SO3'
    assert abs(s['mount']-13)<3 and s['poseValid']>.8
    assert audio['seconds']['swap']>0 and audio['coverage']>95
    assert tags(moov_of(job/'Panorama.mp4'))==spherical_boxes()
    assert (job/'AmbiX.wav').stat().st_size>n*15
    assert 'omnitone-license' in (job/'report.html').read_text(encoding='utf-8')
    print('OK',mode,round(s['z']['offset']/sr,4),'s',round(s['mount'],2),'deg')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='p360-test-') as name:
        run(Path(name),sys.argv[1] if len(sys.argv)>1 else 'cpu')
