"""Entrada manual de uso único. A verificação offline não consulta credenciais."""
import hashlib
import json
import os
from pathlib import Path
import resource
import select
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'execucao'
MANIFEST = ROOT / 'arquivos.sha256'


def exigir(condicao, motivo):
    if not condicao:
        raise ValueError(motivo)


def conferir():
    """Confere a cópia antes de executar. O inventário local não é uma assinatura."""
    exigir(not MANIFEST.is_symlink(), 'Manifesto inválido.')
    dados = MANIFEST.read_bytes()
    previstos = {MANIFEST}
    for linha in dados.decode().splitlines():
        digest, nome = linha.split('  ', 1)
        p = ROOT / nome
        previstos.add(p)
        exigir(p.resolve() == p and ROOT in p.parents and p.is_file()
               and p.stat().st_nlink == 1 and hashlib.sha256(p.read_bytes()).hexdigest() == digest,
               'Arquivo ausente ou divergente: ' + nome)
    # Não percorrer dependências, histórico Git ou registros privados.
    for pasta, dirs, arquivos in os.walk(ROOT):
        local = Path(pasta)
        if local == ROOT:
            dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', 'execucao')]
        exigir(not any((local / d).is_symlink() for d in dirs), 'Diretório simbólico.')
        exigir(all(local / n in previstos or n in ('.DS_Store', 'package-lock.json')
                   for n in arquivos), 'Arquivo adicional fora do inventário.')
    return hashlib.sha256(dados).hexdigest()


def ambiente():
    node, ffmpeg = shutil.which('node'), shutil.which('ffmpeg')
    faltas = [nome for nome, ok in (
        ('Node', node), ('FFmpeg', ffmpeg), ('Python do sistema', Path('/usr/bin/python3').is_file()),
        ('Chrome', Path('/Applications/Google Chrome.app').is_dir()),
        ('ws', (ROOT / 'node_modules/ws/package.json').is_file()),
        ('Playwright', (ROOT / 'node_modules/playwright/package.json').is_file()),
        ('espaço livre', shutil.disk_usage(ROOT).free >= 1400 * 1024**2),
    ) if not ok]
    exigir(not faltas, 'Pré-requisitos ausentes: ' + ', '.join(faltas))
    exigir(not os.path.lexists(RUN), 'Esta cópia já reservou uma sessão.')
    return node, ffmpeg



def gravador():
    """Motor de vídeo explícito. Vazio: capturas atuais. 'sck': alternativa nativa só de vídeo.

    O binário fica fora da árvore, como o FFmpeg. A permissão é apenas consultada, nunca solicitada.
    """
    motor = os.environ.get('OFICINA_GRAVADOR', '')
    exigir(motor in ('', 'sck'), 'OFICINA_GRAVADOR inválido.')
    if not motor:
        return {}
    binario = Path(os.environ.get('OFICINA_GRAVADOR_BIN', ''))
    exigir(binario.is_absolute() and os.path.lexists(binario) and ROOT not in binario.parents,
           'Gravador nativo inválido.')
    st = binario.lstat()
    exigir(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and not st.st_mode & 0o022
           and st.st_mode & 0o100, 'Gravador nativo inválido.')
    r = subprocess.run([str(binario), '--verificar'], env={}, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=15)
    exigir(r.returncode == 0 and b'"permissao":"concedida"' in r.stdout,
           'Sem permissão de Gravação de Tela para o gravador nativo.')
    return dict(OFICINA_GRAVADOR='sck', OFICINA_GRAVADOR_BIN=str(binario))

def fornecer(canal):
    """Somente após o clique, a reserva exclusiva e a solicitação do coordenador."""
    base = Path.home() / '.oficina-viva'
    exigir(base.resolve() == base and base.stat().st_uid == os.getuid()
           and stat.S_IMODE(base.stat().st_mode) == 0o700, 'Diretório privado inválido.')
    fd = os.open(base / 'chave', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    valor = bytearray(514)
    try:
        st = os.fstat(fd)
        exigir(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and st.st_nlink == 1
               and stat.S_IMODE(st.st_mode) == 0o600 and 20 <= st.st_size <= 513,
               'Arquivo privado inválido.')
        n = os.readv(fd, [valor])
        exigir(n == st.st_size, 'Leitura incompleta.')
        if valor[n-1] == 10:
            n -= 1
        exigir(20 <= n <= 512 and all(33 <= valor[i] <= 126 for i in range(n)),
               'Formato de entrada inválido.')
        canal.write(memoryview(valor)[:n])
        canal.close()
    finally:
        valor[:] = bytes(len(valor))
        os.close(fd)


def registrar(nome, **campos):
    with (RUN / nome).open('x') as arquivo:
        json.dump(dict(hora=datetime.now(timezone.utc).isoformat(), **campos), arquivo)


def pausa_sck(entrada=None):
    """Modo SCK: o balão de tradução do Chrome é uma segunda janela e a gravação é recusada.
    O operador fecha o balão manualmente; a verificação de janela única do helper continua valendo."""
    print('Na janela da Oficina, feche somente o balão de tradução do Chrome (canto superior direito).')
    print('Com o balão aberto, o vídeo nativo é recusado. Não clique em Reunião Live antes de fechá-lo.')
    print('O prazo total de 3 min para clicar em Reunião Live já está correndo desde a inicialização.')
    return (entrada or input)('Balão fechado? Enter para prosseguir, qualquer outra tecla e Enter para cancelar: ') == ''


def iniciar(node, ffmpeg, digest, motor):
    exigir(all(os.isatty(i) for i in range(3)), 'Use um terminal interativo.')
    print('Vídeo: ' + ('alternativa nativa (ScreenCaptureKit), somente vídeo.' if motor else 'capturas da aba.'))
    print('Sessão paga e gravada. Google recebe voz, pauta, reflexões e intervenções.')
    print('Quatro canais, até 12 min, 245 Decisions e 260 pedidos de texto. Sem teto de custo.')
    print('Use fones. Confirme consentimento, cotas e privacidade. Atribuição de áudio incerta.')
    if input('Para autorizar uma sessão paga digite RECIBO35B: ') != 'RECIBO35B':
        return
    exigir(conferir() == digest, 'A cópia mudou.')
    clique = 'Clique em Reunião Live em até 3 min. Não recarregue. Mantenha o terminal aberto.'
    if not motor:
        print(clique)
    env = dict(PATH='/usr/bin:/bin', LANG='en_US.UTF-8', OFICINA_FFMPEG=ffmpeg, **motor)
    with subprocess.Popen([node, 'pessoal.mjs'], cwd=ROOT, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            if motor:
                exigir(pausa_sck(), 'Cancelado pelo operador antes da reserva.')
                print('Clique em Reunião Live agora: o prazo total de 3 min começou na inicialização e inclui '
                      'a abertura da sala e esta pausa. Não recarregue. Mantenha o terminal aberto.')
            exigir(select.select([proc.stdout], [], [], 200)[0]
                   and proc.stdout.readline() == b'SOLICITAR\n', 'Sala indisponível ou cancelada.')
            exigir(RUN.resolve() == RUN and RUN.is_dir() and RUN.stat().st_uid == os.getuid()
                   and stat.S_IMODE(RUN.stat().st_mode) == 0o700, 'Reserva inválida.')
            registrar('consumido.json', manifesto=digest, segundos=720, canais=4,
                      decisions=245, estruturadas=260, fatura=None)
            fornecer(proc.stdin)
            exigir(select.select([proc.stdout], [], [], 960)[0], 'Tempo esgotado.')
            ok = proc.stdout.readline() == b'SALVA\n'
            estado = RUN / 'estado.json'
            mp4 = json.loads(estado.read_bytes()).get('mp4') if estado.is_file() else None
            registrar('resultado-final.json', concluida=ok, exportado=mp4, fatura=None)
            print('Gravação salva.' if ok else 'Registro parcial ou inconclusivo.')
            print('Feche a janela após consultar. Preserve execucao/ em privado.')
            proc.wait(timeout=1250)
            exigir(ok, 'Sessão incompleta.')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    proc.kill()


def main():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    exigir(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,
           'Use python3 -I -S -B iniciar.py --conferir')
    digest = conferir()
    print('Inventário conferido.')
    if sys.argv[1:] == ['--conferir']:
        return
    exigir(sys.argv[1:] in (['--prevoo'], ['--real']), 'Use --conferir, --prevoo ou --real.')
    node, ffmpeg = ambiente()
    motor = gravador()
    if sys.argv[1:] == ['--real']:
        iniciar(node, ffmpeg, digest, motor)
    else:
        print('Vídeo: ' + ('alternativa nativa, permissão consultada.' if motor else 'capturas da aba.'))
        print('Pré-requisitos encontrados. Compatibilidade e acesso remoto não testados.')


if __name__ == '__main__':
    try:
        main()
    except ValueError as erro:
        sys.exit(str(erro))
    except (OSError, KeyboardInterrupt, EOFError, subprocess.SubprocessError):
        sys.exit('Entrada interrompida. Verifique a reserva antes de qualquer nova ação.')
