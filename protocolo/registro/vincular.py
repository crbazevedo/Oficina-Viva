"""Vincula uma cópia do MP4 conferido ao registro local de origem."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import tempfile


def digest(p):
    h=sha256()
    with p.open('rb') as f:
        for bloco in iter(lambda:f.read(1024*1024),b''):
            h.update(bloco)
    return h.hexdigest()


def vincular(captura,video,provas,registros):
    meta=captura/'meta.json'
    uid=json.loads(meta.read_bytes())['id']
    if not re.fullmatch('[a-f0-9]{24}',uid):
        raise ValueError('ID de sessão inválido')
    p=registros/uid
    if p.is_symlink() or not (p/'resultado.json').is_file():
        raise ValueError('Registro local incompleto')
    rel=json.loads((provas/'verificacao.json').read_bytes())
    if (rel['original']['meta_sha256']!=digest(meta)
        or rel['original']['audio_webm']['sha256']!=digest(p/'voz.webm')
        or rel['original']['indice_sha256']!=digest(captura/'frames.jsonl')):
        raise ValueError('O som ou os quadros pertencem a outra captura')
    alvo=p/'palco.mp4'
    with tempfile.TemporaryDirectory(dir=p) as tmp:
        f=Path(tmp)/'palco.mp4'
        shutil.copyfile(video,f)
        f.chmod(0o600)
        if digest(f)!=rel['mp4']['sha256']:
            raise ValueError('O vídeo diverge da verificação')
        os.link(f,alvo)
    return alvo


if __name__=='__main__':
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('captura',type=Path)
    cli.add_argument('video',type=Path)
    cli.add_argument('provas',type=Path)
    cli.add_argument('--registros',type=Path,default=Path(__file__).resolve().parents[2]/'live/registros')
    print(vincular(**vars(cli.parse_args())))
