"""Sonda sonora privada da Oficina Viva. O cliente recebe apenas desafio.wav."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
import unicodedata
import wave

PAPEIS = ('produto', 'engenharia', 'qualidade', 'chief')
PALAVRAS_A = ('planeta', 'janela', 'tomate', 'piano', 'cavalo', 'montanha',
              'girafa', 'morango', 'floresta', 'castelo', 'foguete', 'sapato')
PALAVRAS_B = ('bicicleta', 'garrafa', 'tesoura', 'tapete', 'barco', 'pipoca',
              'abacaxi', 'camisa', 'moeda', 'tijolo', 'boneca', 'machado')
MINUTOS = {5:'cinco', 7:'sete', 8:'oito', 10:'dez', 12:'doze', 15:'quinze',
           18:'dezoito', 20:'vinte', 30:'trinta'}
RITMOS = (190, 200)
LIMITE = 12*24000
# A duração fixa está no meio. O valor corrigido cruza o fixo e muda a margem.
TRIOS = tuple((antes, fixo, depois)
              for antes, fixo, depois in itertools.permutations(MINUTOS, 3)
              if min(antes, depois) < fixo < max(antes, depois)
              and abs(antes-fixo) != abs(depois-fixo)
              and abs(depois-fixo) not in (antes, fixo, depois))


def _questao(a, b, trio, corrigida):
    antes, fixo, depois = trio
    inicial = {'azul': fixo, 'verde': fixo}
    inicial[corrigida] = antes
    final = {**inicial, corrigida: depois}
    texto = (f'Código: {a}, {b}. Azul leva {MINUTOS[inicial["azul"]]} minutos. '
             f'Verde leva {MINUTOS[inicial["verde"]]} minutos. Correção! '
             f'{corrigida.capitalize()} agora leva {MINUTOS[depois]} minutos. '
             'Qual opção agora demora menos?')
    return dict(codigo=a+' '+b, azul=final['azul'], verde=final['verde'],
                vence=min(final, key=final.get), diferenca=abs(depois-fixo),
                texto=texto, corrigida=corrigida, inicial=inicial)


def _locucao(temp, texto, ritmo):
    aiff = temp / 'voz.aiff'
    wav = temp / 'pcm.wav'
    subprocess.run(['/usr/bin/say', '-v', 'Luciana', '-r', str(ritmo), '-o', str(aiff), texto],
                   check=True, timeout=10, capture_output=True)
    subprocess.run(['/usr/bin/afconvert', '-f', 'WAVE', '-d', 'LEI16@24000', '-c', '1',
                    str(aiff), str(wav)], check=True, timeout=10, capture_output=True)
    with wave.open(str(wav), 'rb') as som:
        n = som.getnframes()
        pcm = som.readframes(n)
        if (som.getparams()[:3] != (1, 2, 24000) or n < 24000
                or len(pcm) != 2*n or not any(pcm)):
            raise ValueError('Locução inválida.')
    return n, pcm


def _sintetizar(temp, texto):
    """A voz local só produz o estímulo externo. Nenhuma resposta passa por aqui."""
    # Em 190, os enunciados mais longos chegam a 12,2 s. Reler inteiro, sem cortar.
    for ritmo in RITMOS:
        n, pcm = _locucao(temp, texto, ritmo)
        if n <= LIMITE:
            break
    else:
        raise ValueError('Locução com duração acima de 12 segundos.')
    # Remover chunks extras do afconvert, mantendo o sinal PCM.
    with wave.open(str(temp / 'desafio.wav'), 'wb') as saida:
        saida.setparams((1, 2, 24000, n, 'NONE', 'not compressed'))
        saida.writeframes(pcm)
    return round(n/24)


def gerar(pasta: Path) -> None:
    """Chamar após as quatro conexões. Nunca reutilizar a pasta em outro sorteio."""
    pasta = Path(pasta)
    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    chave, audio = pasta / 'gabarito.json', pasta / 'desafio.wav'
    if chave.exists() or audio.exists():
        raise FileExistsError('Esta sessão já tem uma sonda.')
    dados = _questao(secrets.choice(PALAVRAS_A), secrets.choice(PALAVRAS_B),
                     secrets.choice(TRIOS), secrets.choice(('azul', 'verde')))
    with TemporaryDirectory(dir=pasta) as tmp:
        base = Path(tmp)
        dados['duracao_ms'] = _sintetizar(base, dados['texto'])
        dados['sha256'] = hashlib.sha256((base / audio.name).read_bytes()).hexdigest()
        (base / chave.name).write_text(json.dumps(dados, ensure_ascii=False, indent=2),
                                       encoding='utf-8')
        # Mesmo entre solicitações simultâneas, só um par pode ser publicado.
        for arquivo in (chave, audio):
            os.chmod(base / arquivo.name, 0o600)
            os.link(base / arquivo.name, arquivo)


def _normalizar(v):
    if type(v) is not str:
        return ''
    texto = unicodedata.normalize('NFD', v.lower())
    return ' '.join(''.join(' ' if unicodedata.category(c).startswith('P') else c
                           for c in texto if not unicodedata.combining(c)).split())


def verificar(pasta: Path, respostas: dict) -> dict:
    """Comparação local depois de congelar as respostas. Não enviar o gabarito aos modelos."""
    pasta = Path(pasta)
    validas = dict.fromkeys(PAPEIS, False)
    falha = dict(ok=False, por_papel=validas, gabarito={})
    try:
        g = json.loads((pasta / 'gabarito.json').read_text(encoding='utf-8'))
        if hashlib.sha256((pasta / 'desafio.wav').read_bytes()).hexdigest() != g['sha256']:
            return falha
        a, b = g['codigo'].split()
        cor = g['corrigida']
        trio = (g['inicial'][cor], g['verde' if cor == 'azul' else 'azul'], g[cor])
        if (a not in PALAVRAS_A or b not in PALAVRAS_B or cor not in ('azul','verde')
                or trio not in TRIOS or type(g['diferenca']) is not int
                or any(g[k] != v for k,v in _questao(a,b,trio,cor).items())):
            return falha
    except (KeyError, OSError, ValueError, TypeError, AttributeError):
        return falha
    if type(respostas) is not dict:
        return falha
    for papel in PAPEIS:
        r = respostas.get(papel)
        validas[papel] = (type(r) is dict and set(r) == {'codigo', 'vence', 'diferenca'}
                          and type(r['diferenca']) is int and r['diferenca'] == g['diferenca']
                          and _normalizar(r['codigo']) == _normalizar(g['codigo'])
                          and _normalizar(r['vence']) == g['vence'])
    return dict(ok=set(respostas)==set(PAPEIS) and all(validas.values()),
                por_papel=validas, gabarito=g)
