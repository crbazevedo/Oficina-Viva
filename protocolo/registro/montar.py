"""Empacota a captura de uma página de reunião em MP4. Python 3.9 ou mais recente."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
import shutil
FF = Path(shutil.which('ffmpeg') or 'ffmpeg')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def ff(*args, info=False):
    command = [str(FF), '-hide_banner', '-nostdin', '-nostats',
               '-v', 'info' if info else 'error', '-xerror', *map(str, args)]
    p = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       encoding='utf-8', errors='replace')
    if p.returncode:
        raise ValueError(p.stderr[-1800:] or 'Falha do ffmpeg.')
    return p.stderr if info else p.stdout


def digest(path):
    h = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def faststart(path):
    with path.open('rb') as f:
        while True:
            size, kind = int.from_bytes(f.read(4), 'big'), f.read(4)
            if kind == b'moov':
                return True
            if not kind or kind == b'mdat':
                return False
            header = 8
            if size == 1:
                size, header = int.from_bytes(f.read(8), 'big'), 16
            if size < header:
                return False
            f.seek(size-header, 1)


def measure(path, audio_only=False):
    # O cabeçalho do WebM ao vivo pode não informar duração. Usar os PTS decodificados.
    maps = ['-map', '0:a:0', '-c:a', 'pcm_s16le'] if audio_only else [
        '-map', '0:v:0', '-map', '0:a:0', '-c', 'copy']
    raw = ff('-protocol_whitelist', 'file', '-i', path, *maps, '-f', 'framecrc', '-')
    keys = dict(re.findall(r'^#([a-z_]+ [01]): (.+)$', raw, re.M))
    streams = ['audio'] if audio_only else ['video', 'audio']
    tb = [float(Fraction(keys['tb '+str(i)])) for i in range(len(streams))]
    stamps = [[] for _ in streams]
    for row in raw.splitlines():
        if not row or row[0] == '#':
            continue
        i, _, pts, duration = map(int, row.split(',')[:4])
        stamps[i].append((pts*tb[i], (pts+duration)*tb[i]))
    report = dict(sha256=digest(path), bytes=path.stat().st_size,
                  hz=int(keys['sample_rate '+str(len(streams)-1)]))
    for i, name in enumerate(streams):
        ts = stamps[i]
        check(ts, 'Trilha vazia: '+name)
        report[name] = dict(codec=keys['codec_id '+str(i)], pacotes=len(ts),
            primeiro_pts_s=round(ts[0][0], 6), fim_s=round(max(b for a,b in ts), 6),
            intervalo_maximo_pts_s=round(max((b[0]-a[0] for a,b in zip(ts,ts[1:])), default=0), 6))
    if not audio_only:
        report['resolucao'] = keys['dimensions 0']
    return report, [a for a,b in stamps[0]]


def ms(value):
    check(type(value) in (float,int) and math.isfinite(value), 'Tempo inválido.')
    return round(value)


def read_capture(src):
    meta = json.loads((src/'meta.json').read_text())
    start, finish = ms(meta['audio_ms']), ms(meta['fim_ms'])
    shots = []
    index = src/'frames.jsonl'
    chain = sha256()
    for line in index.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        name, t = row['file'], ms(row['ms'])
        check(re.fullmatch(r'frames/[A-Za-z0-9._-]+[.]jpe?g', name, re.I), 'Nome de quadro inesperado.')
        path = src/name
        check(path.resolve().parent == src/'frames' and path.is_file() and path.stat().st_size,
              'Quadro ausente ou externo: '+name)
        check(not shots or shots[-1][0] < t, 'Carimbos de vídeo fora de ordem: '+name)
        chain.update(f'{name} {digest(path)}\n'.encode())
        shots.append((t, name))
    check(len(shots) >= 2, 'Menos de dois quadros na captura.')
    audio = src/'audio.webm'
    check(audio.is_file() and not audio.is_symlink(), 'Falta o áudio local da captura.')
    stats, _ = measure(audio, audio_only=True)
    length = ms(1000*(stats['audio']['fim_s']-stats['audio']['primeiro_pts_s']))
    # Preservar ambas as caudas se o último pacote chegar depois do encerramento lógico.
    origin = min(0, start, shots[0][0])
    end = max(finish, shots[-1][0]+1, start+length) - origin
    check(0 < end <= 3600000 and length > 0 and finish > 0, 'Duração da captura inválida.')
    record = dict(quadros=len(shots), primeiro_ms=shots[0][0], ultimo_ms=shots[-1][0],
                  intervalo_maximo_ms=max(b[0]-a[0] for a,b in zip(shots,shots[1:])),
                  meta_sha256=digest(src/'meta.json'), indice_sha256=digest(index),
                  quadros_sha256=chain.hexdigest(), audio_webm=stats, audio_ms=start,
                  fim_ms=finish, origem_ms=origin, duracao_prevista_ms=end)
    frames = [(t-origin,name) for t,name in shots]
    if frames[0][0] > 0:
        frames.insert(0,(0,frames[0][1]))
    if frames[-1][0] < end-1:
        frames.append((end-1,frames[-1][1]))
    return audio, start-origin, frames, end, record


def render(src, audio, delay, frames, end, video):
    # A lista só referencia nomes controlados dentro da captura. Caminhos externos não vão ao concat.
    (video.parent/'frames').symlink_to(src/'frames', target_is_directory=True)
    files = video.parent/'lista.ffconcat'
    with files.open('w') as f:
        f.write('ffconcat version 1.0\n')
        for i, (t,name) in enumerate(frames):
            f.write(f"file '{name}'\noption framerate 1000\n")
            if i+1 < len(frames):
                f.write(f'duration {(frames[i+1][0]-t)/1000:.3f}\n')
    # A precisão é de 1 ms. 24 é apenas a taxa nominal do SPS do H.264, não há reamostragem do vídeo.
    ff('-protocol_whitelist','file','-f','concat','-safe','0','-i',files,
       '-protocol_whitelist','file','-i',audio,'-map','0:v:0','-map','1:a:0','-map_metadata','-1',
       '-vf','scale=in_range=pc:out_range=tv,setsar=1','-fps_mode','vfr','-enc_time_base:v','1:1000',
       '-video_track_timescale','12000','-c:v','libx264','-x264-params','fps=24/1:force-cfr=0',
       '-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-threads:v','6','-g','12','-bf','0',
       '-af',f'asetpts=PTS-STARTPTS+{delay/1000:.3f}/TB,aresample=48000:async=1:first_pts=0,apad=whole_dur={end/1000:.3f}',
       '-c:a','aac','-b:a','160k','-movflags','+faststart',video)


def verify(video, frames, end, checks):
    out, times = measure(video)
    out['duracao_s'] = max(out[k]['fim_s'] for k in ['video','audio'])
    out['faststart'] = faststart(video)
    check(out['faststart'] and out['video']['codec']=='h264' and out['audio']['codec']=='aac'
          and out['hz']==48000, 'Formato de saída incorreto.')
    check(len(times)==len(frames), 'Contagem de quadros diverge da captura.')
    error = max(abs(t*1000-f[0]) for t,f in zip(times,frames))
    out['erro_maximo_pts_ms'] = round(error,6)
    check(error < 1, 'Divergência de tempos dos quadros.')
    check(all(abs(out[k]['fim_s']*1000-end) < 100 for k in ('audio','video')),
          'Duração divergente entre as trilhas e a captura.')
    points = sorted(set(min(range(len(times)), key=lambda i:abs(times[i]-end*p/100000))
                        for p in (5,25,50,75,95)))
    selected = '+'.join(f'eq(n\\,{i})' for i in points)
    log = ff('-y','-i',video,'-map','0:v:0','-vf','select='+selected,'-fps_mode','vfr',
             '-q:v','2',checks/'quadro-%02d.jpg','-map','0:a:0',
             '-af','silencedetect=n=-48dB:d=0.65,volumedetect','-f','null','-',info=True)
    (checks/'decodificacao.log').write_text(log)
    out['amostras_s'] = [round(times[i],3) for i in points]
    check(all((checks/f'quadro-{i+1:02}.jpg').stat().st_size for i in range(len(points))),
          'Amostra indecodificável.')
    out['silencios_48dB_650ms'] = [
        dict(inicio_s=round(float(b)-float(d),4),fim_s=round(float(b),4),duracao_s=round(float(d),4))
        for b,d in re.findall(r'silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)',log)]
    out['volume_dBFS'] = {k:float(v) for k,v in re.findall(r'(mean_volume|max_volume): ([-0-9.]+) dB',log)}
    return out


def main(src, dest, checks):
    check(not dest.exists() and not dest.is_symlink(), 'Destino ocupado. Escolha outro arquivo.')
    check(dest.suffix.lower()=='.mp4', 'O destino deve ser um arquivo MP4.')
    audio, delay, frames, end, inp = read_capture(src)
    print('Captura',inp['quadros'],'quadros e',end/1000,'segundos.',flush=True)
    checks.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        video=Path(temp)/'verificada.mp4'
        render(src,audio,delay,frames,end,video)
        out=verify(video,frames,end,checks)
        report=dict(original=inp,mp4=out,ffmpeg=ff('-version').splitlines()[0])
        (checks/'verificacao.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        check(out['volume_dBFS'].get('max_volume',-100)>-48, 'Sem sinal audível. Verifique a captura.')
        # Não sobrescrever uma gravação se o nome tiver sido ocupado durante a verificação.
        os.link(video,dest)
    print(str(dest),out['resolucao'],out['duracao_s'],'s, SHA-256',out['sha256'])


if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('captura',type=Path)
    p.add_argument('saida',type=Path)
    p.add_argument('--provas',type=Path,default=HERE/'registros')
    args=p.parse_args()
    main(args.captura.resolve(),args.saida.absolute(),args.provas.resolve())
