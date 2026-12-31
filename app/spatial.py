"""Local, seekable 4-channel previews; independent of the encoded movie and WAV."""
from common import ff, out, sr, sp, stop, progress, np, warn, require, Paused
import base64

def previews(sources):
    folder=out/'audio'/'ambi'
    step=12*sr
    shoulder=round(.12*sr)
    index={'rate':sr,'seconds':12,'tracks':{}}
    # This optional comparison must never invalidate a successfully mixed master.
    for source_index,(label,pcm,scale) in enumerate(sources):
        try:
            folder.mkdir(exist_ok=True,parents=True)
            count=(len(pcm)+step-1)//step
            for j in range(count):
                stop()
                if not j%5:
                    progress(48+(source_index+j/count)/len(sources),'Звуковое поле · '+str(j+1)+' / '+str(count))
                a=j*step
                b=min(len(pcm),a+step)
                start=max(0,a-shoulder)
                block=np.ascontiguousarray(pcm[start:b+shoulder]*np.float32(scale),dtype='<f4')
                require(block.shape[1]==4 and np.isfinite(block).all(),'Неверный формат AmbiX')
                data=sp.check_output(ff+['-threads','1','-f','f32le','-ar',str(sr),'-channel_layout','quad','-i','pipe:0',
                    '-c:a','libopus','-mapping_family','1','-compression_level','7','-b:a','448k','-vbr','constrained','-f','ogg','pipe:1'],
                    input=block.tobytes())
                require(data.startswith(b'OggS') and b'OpusHead\x01\x04' in data[:128],'Ошибка Opus')
                key=label+'-'+str(j)
                script=('window.atlasAmbi("'+key+'",'+str(a-start)+','+str(b-a)+',"').encode('ascii')+base64.b64encode(data)+b'");'
                dest=folder/(key+'.js')
                part=dest.with_suffix('.part')
                part.write_bytes(script)
                part.replace(dest)
            index['tracks'][label]={'count':count,'samples':len(pcm),'scalar':float(scale)}
        except Paused:
            raise
        except (ValueError,OSError,sp.SubprocessError) as error:
            warn('Для '+label+' доступно только стерео. '+str(error)[:160])
    return index
