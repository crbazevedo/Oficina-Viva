"""Voz local do macOS. Cada chamada gera uma oração em PCM mono s16le, 24 kHz."""
from array import array
from functools import lru_cache
from pathlib import Path
import subprocess
import sys
import tempfile
import unicodedata
import wave

TAXA = 24000
LIMITE = 640
VOZES = {
    "produto": "Luciana",
    "engenharia": "Eddy (Portuguese (Brazil))",
    "qualidade": "Shelley (Portuguese (Brazil))",
    "chief": "Reed (Portuguese (Brazil))",
}
_RITMO = {"produto": 183, "engenharia": 192, "qualidade": 188, "chief": 186}
# O volume das vozes do sistema varia. Atenuar as duas mais fortes por um
# fator fixo mantém a dinâmica natural de cada emissor, sem saturar amostras.
_GANHO = {"produto": 0.60, "qualidade": 0.82}
_SAY = "/usr/bin/say"


def _texto(texto):
    if not isinstance(texto, str) or len(texto) > LIMITE:
        raise ValueError("Forneça uma oração de até 640 caracteres.")
    frase = " ".join(unicodedata.normalize("NFKC", texto).split())
    if len(frase) > LIMITE or not any(c.isalnum() for c in frase):
        raise ValueError("Oração vazia ou extensa demais.")
    # O próprio sintetizador reconhece [[...]], mesmo quando não há shell.
    # Remover os delimitadores também impede redefini-los com [[dlim ...]].
    if any(unicodedata.category(c).startswith("C") for c in frase):
        raise ValueError("Caractere de controle na oração.")
    return frase.replace("[", " ").replace("]", " ").strip()


def _curto(voz):
    # Conforme a versão, o macOS lista a mesma voz com ou sem o idioma.
    sufixo = " (Portuguese (Brazil))"
    return voz[:-len(sufixo)] if voz.endswith(sufixo) else voz


@lru_cache(maxsize=1)
def _instaladas():
    # O say pode substituir silenciosamente uma voz inexistente pela padrão.
    lista = subprocess.run([_SAY, "-v", "?"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           check=True, timeout=4).stdout.decode("utf8")
    return frozenset(linha.split("pt_BR")[0].strip()
                     for linha in lista.splitlines() if "pt_BR" in linha)


def _pcm(arquivo, autor):
    with wave.open(str(arquivo), "rb") as w:
        n = w.getnframes()
        if (w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getcomptype()) != (TAXA, 1, 2, "NONE"):
            raise ValueError("Formato de voz local incompatível.")
        if not 0 < n <= 90 * TAXA:
            raise ValueError("Duração de voz local inválida.")
        dados = w.readframes(n)
    if len(dados) != n * 2:
        raise ValueError("Voz local incompleta.")
    amostras = array("h", dados)
    if sys.byteorder != "little":
        amostras.byteswap()
    # Limitar exclusivamente o preenchimento terminal abaixo de −72 dBFS
    # antes de publicar. Preservar o ataque, respiros e todo silêncio interno.
    fim = n
    while fim and abs(amostras[fim - 1]) < 8:
        fim -= 1
    if not fim or not any(abs(x) >= 128 for x in amostras):
        raise ValueError("O sintetizador não produziu voz.")
    limite = fim + TAXA * 65 // 1000
    del amostras[limite:]
    if autor in _GANHO:
        ganho = _GANHO[autor]
        amostras = array("h", (int(x * ganho) for x in amostras))
    if sys.byteorder != "little":
        amostras.byteswap()
    return bytes(2 * TAXA * 10 // 1000) + amostras.tobytes() + bytes(2 * (limite - len(amostras)))


def sintetizar(autor: str, texto: str) -> bytes:
    """Sintetizar sem rede, chave, reprodução automática ou arquivo compartilhado."""
    if not isinstance(autor, str) or autor not in VOZES:
        raise ValueError("Participante sem voz configurada.")
    frase = _texto(texto)
    try:
        if _curto(VOZES[autor]) not in map(_curto, _instaladas()):
            raise RuntimeError("Voz pt_BR ausente no Mac para " + autor)
        with tempfile.TemporaryDirectory(prefix="oficina-voz-") as d:
            arquivo = Path(d) / "voz.wav"
            subprocess.run([_SAY, "-v", VOZES[autor], "-r", str(_RITMO[autor]),
                            "-f", "-", "--file-format=WAVE", "--data-format=LEI16@24000",
                            "-o", str(arquivo)], input=frase.encode("utf8"),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=True, timeout=8)
            return _pcm(arquivo, autor)
    except (OSError, subprocess.SubprocessError, EOFError, wave.Error, ValueError) as erro:
        raise RuntimeError("Falha na síntese local de " + autor) from erro
