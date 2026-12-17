"""Testes isolados do conversor. Som e imagem sintéticos. Não lê a captura do conselho."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from montar import ff, HERE


def run(frames, offset, finish, audio, folder, expect=None):
    for file in (folder/'frames').glob('*.jpg'):
        file.unlink()
    lines=[]
    for i,stamp in enumerate(frames):
        name=f'frames/{i+1:06}.jpg'
        os.link(folder.parent/f'imagem{i%8+1:02}.jpg',folder/name)
        lines.append(json.dumps(dict(ms=stamp,file=name)))
    (folder/'frames.jsonl').write_text('\n'.join(lines)+'\n')
    (folder/'meta.json').write_text(json.dumps(dict(audio_ms=offset,fim_ms=finish)))
    ff('-y','-f','lavfi','-i',audio,'-c:a','libopus','-live','1',folder/'audio.webm')
    out=folder/'resultado com espaços.mp4'
    log=folder/'provas'
    start=time.monotonic()
    command=[sys.executable,'-B',str(HERE/'montar.py'),str(folder),str(out),'--provas',str(log)]
    p=subprocess.run(command,capture_output=True,text=True)
    if expect:
        assert p.returncode and expect in p.stderr and not out.exists(),p.stderr
        return
    assert p.returncode==0,p.stderr
    seconds=round(time.monotonic()-start,2)
    d=json.loads((log/'verificacao.json').read_text())
    v=d['mp4']
    assert v['video']['pacotes']>=len(frames) and v['erro_maximo_pts_ms']<1
    assert v['faststart'] and v['resolucao']=='1440x900'
    assert v['audio']['codec']=='aac' and v['video']['codec']=='h264'
    assert len(list(log.glob('quadro-*.jpg')))==5
    check=subprocess.run(command,capture_output=True,text=True)
    assert check.returncode and 'Destino ocupado' in check.stderr
    out.unlink()
    print(f"Dados sintéticos, {len(frames)} quadros, {v['duracao_s']} s. Conversão e conferência em {seconds} s.",flush=True)
    return v


if __name__=='__main__':
    os.umask(0o077)
    with TemporaryDirectory(dir=HERE) as cwd:
        folder=Path(cwd)/"dados de teste"
        (folder/'frames').mkdir(parents=True)
        ff('-f','lavfi','-i','testsrc2=size=1440x900:rate=8:d=1','-q:v','3',Path(cwd)/'imagem%02d.jpg')
        pts=[5.4,138.2,511.3,1191.1,1784.2,2117,2699,3111]
        v=run(pts,900,3400,'sine=frequency=880:r=48000:d=1.4',folder)
        gaps=v['silencios_48dB_650ms']
        assert abs(gaps[0]['fim_s']-.9)<.02 and abs(gaps[-1]['inicio_s']-2.3)<.02
        assert abs(v['duracao_s']-3.4)<.03
        v=run(pts,0,3200,'sine=frequency=660:r=48000:d=3.85',folder)
        assert abs(v['duracao_s']-3.85)<.03
        run(pts,0,3200,'anullsrc=r=48000:cl=stereo:d=3',folder,'Sem sinal audível')
        run(pts[::-1],0,3200,'sine=frequency=660:r=48000:d=3',folder,'fora de ordem')
        print('Início e fim tardios preservados, recusa de silêncio total, ordem inversa e sobrescrita.',flush=True)
        if '--longo' in sys.argv:
            v=run([i*200+(11*i)%18+.239 for i in range(1200)],0,240000,
                  'sine=frequency=330:r=48000:d=240',folder)
            assert abs(v['duracao_s']-240)<.03
