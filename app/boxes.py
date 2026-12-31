"""Package the rotated HEVC and AmbiX recording for a monoscopic 360° player."""
import json,struct,sys,os,subprocess
from pathlib import Path

from struct import pack,unpack_from
def u32(b,i=0):return unpack_from('>I',b,i)[0]
def u64(b,i=0):return unpack_from('>Q',b,i)[0]
def box(name,body):return pack('>I4s',len(body)+8,name)+body
def kind(b):return b[4:8]
def top(path):
    with path.open('rb') as f:
        end=path.stat().st_size
        while f.tell()<end:
            i=f.tell()
            data=f.read(16)
            s=u32(data)
            if s==1:s=u64(data,8)
            elif not s:s=end-i
            assert 8<=s<=end-i,(s,i,end)
            yield kind(data),i,s
            f.seek(i+s)
def children(data,offset=8):
    i=offset
    while i<len(data):
        n=u32(data,i)
        assert 8<=n<=len(data)-i,(kind(data),i,n,len(data))
        yield data[i:i+n]
        i+=n
def child(b,t,start=8):
    hit=[raw for raw in children(b,start) if kind(raw)==t]
    assert len(hit)==1,(kind(b),t,len(hit))
    return hit[0]
def moov_of(path):
    _,pos,size=next(x for x in top(path) if x[0]==b'moov')
    with path.open('rb') as f:
        f.seek(pos);return f.read(size)
def track(moov,hdlr):
    return next(t for t in children(moov) if kind(t)==b'trak' and child(child(t,b'mdia'),b'hdlr')[16:20]==hdlr)
def stbl(t):return child(child(child(t,b'mdia'),b'minf'),b'stbl')
def sample(t):
    return next(children(child(stbl(t),b'stsd'),16))
def tags(moov):
    v,a=track(moov,b'vide'),track(moov,b'soun')
    assert kind(sample(v))==b'hvc1' and kind(sample(a))==b'mp4a'
    metadata=[child(sample(v),b'st3d',86),child(sample(v),b'sv3d',86),child(v,b'uuid'),child(sample(a),b'SA3D',36)]
    assert metadata[0][8:]==bytes(5)
    proj=child(metadata[1],b'proj')
    assert child(proj,b'equi')[8:]==bytes(20) and child(proj,b'prhd')[8:]==bytes(16)
    assert metadata[2][8:24]==bytes.fromhex('ffcc8263f8554a938814587a02521fdd') and b'equirectangular' in metadata[2]
    assert metadata[3][8:]==pack('>BBIBBIIIII',0,0,1,0,0,4,0,1,2,3)
    return metadata
def fix_moov(src,meta):
    st3d,sv3d,uuid,sa3d=meta
    def change(b):
        name=kind(b)
        if name in (b'hvc1',b'mp4a'):
            return box(name,b[8:]+(st3d+sv3d if name==b'hvc1' else sa3d))
        if name not in (b'moov',b'trak',b'mdia',b'minf',b'stbl',b'stsd'):return b
        off=16 if name==b'stsd' else 8
        new=b[8:off]+b''.join(change(c) for c in children(b,off))
        if name==b'trak' and child(child(b,b'mdia'),b'hdlr')[16:20]==b'vide':new+=uuid
        return box(name,new)
    return change(src)
