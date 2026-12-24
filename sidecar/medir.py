"""Pausas acústicas e integridade da sessão local. Requer ffmpeg no PATH."""
import argparse
from array import array
from bisect import bisect_right
from hashlib import sha256
from html import escape
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
import wave

NOMES = {"produto": "Lia", "engenharia": "Tom", "qualidade": "Bia", "chief": "Caio"}
DB = (-48, -42, -36)


def exigir(condicao, mensagem):
    if not condicao:
        raise ValueError(mensagem)


def hash_arquivo(p):
    h = sha256()
    with p.open("rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def pcm(p):
    exigir(p.is_file() and not p.is_symlink(), "Faixa ausente ou inválida")
    with wave.open(str(p)) as f:
        exigir((f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, 24000),
               "Esperado PCM mono de 16 bits a 24 kHz")
        n = f.getnframes()
        dados = f.readframes(n)
    exigir(len(dados) == 2 * n and n > 0, "PCM incompleto")
    return dados


def conferir(pasta, eventos):
    """Somente falas liberadas têm lugar no barramento, no milissegundo registrado."""
    exigir(eventos and eventos[0]["tipo"] == "inicio" and eventos[-1]["tipo"] == "fim"
           and sum(e["tipo"] == "fim" for e in eventos) == 1, "Sessão sem início ou conclusão únicos")
    mistura = pcm(pasta / "audio.wav")
    trilhas, arquivos = [], set()
    atual = None
    cursor = 0
    for e in eventos:
        if e["tipo"] == "fala":
            a, t, arq = e["ms"], e["turno"], e["arquivo"]
            exigir(type(a) is int and a >= 0 and type(t) is int and e["autor"] in NOMES,
                   "Início, turno ou participante inválido")
            exigir(re.fullmatch(r"[0-9]+[.]wav", arq) and arq not in arquivos,
                   "Nome inválido ou repetido")
            arquivos.add(arq)
            exigir(atual is None and (not trilhas or a >= trilhas[-1]["fim"]), "Sobreposição de vozes")
            if trilhas and t == trilhas[-1]["turno"]:
                exigir(e["autor"] == trilhas[-1]["autor"], "Dois autores no mesmo turno")
            bloco = pcm(pasta / "audio" / arq)
            exigir(any(bloco) and e["duracao_ms"] == math.ceil(len(bloco) / 48),
                   "Duração divergente ou faixa silenciosa")
            inicio = 48 * a
            exigir(inicio >= cursor and not any(mistura[cursor:inicio]), "Som fora da fala publicada")
            cursor = inicio + len(bloco)
            exigir(mistura[inicio:cursor] == bloco, "A fala diverge do áudio do canal")
            atual = dict(inicio=a, fim=a + e["duracao_ms"], arquivo=arq, turno=t, autor=e["autor"],
                         sha256_pcm=sha256(bloco).hexdigest())
        elif e["tipo"] == "fim_fala":
            exigir(atual and e["ms"] == atual["fim"] and all(
                k not in e or e[k] == atual[k] for k in ("autor", "turno", "arquivo")),
                "Fim de fala ausente, trocado ou fora do horário registrado")
            trilhas.append(atual)
            atual = None
    exigir(trilhas and atual is None and eventos[-1]["ms"] >= trilhas[-1]["fim"], "Fala incompleta")
    exigir(not any(mistura[cursor:]), "Som depois da última fala")
    return trilhas


def energia(arquivo):
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(arquivo),
                                   "-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1"])
    s = array("h", raw)
    if sys.byteorder != "little":
        s.byteswap()
    # Uma atividade ocupa pelo menos duas janelas sucessivas de 20 ms.
    medias = [sum(x * x for x in s[i:i + 160]) / 160 for i in range(0, len(s) - 159, 160)]
    pares = [min(a, b) for a, b in zip(medias, medias[1:])]
    saida = {}
    for db in DB:
        limite = 32768**2 * 10**(db / 10)
        saida[db] = [20 * j for j, p in enumerate(pares) if p >= limite]
    return saida


def entre(ativos, a, b):
    meio = (a["fim"] + b["inicio"]) / 2
    i = bisect_right(ativos, meio)
    if i == 0 or i == len(ativos):
        return None
    fim, inicio = ativos[i - 1] + 40, ativos[i]
    # Falta de evidência ou som contínuo não contam como transição instantânea.
    if not a["inicio"] < fim < meio < inicio < b["fim"]:
        return None
    return inicio - fim


def estatisticas(trocas, campo):
    valores = [t[campo] for t in trocas if t[campo] is not None]
    return dict(total=len(trocas), ate_1s=sum(0 <= n <= 1000 for n in valores),
                acima_1s=sum(n > 1000 for n in valores), indeterminadas=len(trocas) - len(valores),
                mediana_ms=median(valores) if valores else None, maximo_ms=max(valores, default=None))


def resumo(trocas):
    return dict(**estatisticas(trocas, "pausa_ms"), mp4=estatisticas(trocas, "mp4_ms"),
                sensibilidade={str(db): estatisticas(trocas, f"db{db}") for db in DB})


def mudou(antes, depois):
    """Compara só o texto, sem caixa nem espaços. None quando falta uma das propostas."""
    textos = [p and p["texto"] for p in (antes, depois)]
    if not all(textos):
        return None
    a, b = (" ".join(str(t).casefold().split()) for t in textos)
    return a != b


def participacao(eventos, trilhas):
    """Tempo de voz e propostas em torno de cada corte. Mostra sequência, nunca causa."""
    voz = {a: sum(t["fim"] - t["inicio"] for t in trilhas if t["autor"] == a) for a in NOMES}
    total = sum(voz.values())
    propostas, cortes, lendo = [], [], None
    for i, e in enumerate(eventos):
        tipo, turno = e["tipo"], e.get("turno")
        if tipo == "concessao":
            lendo = turno if e.get("acao") == "consultar" else None
        elif tipo == "legenda" and lendo is not None and turno == lendo:
            # A primeira frase da consulta é a proposta, mesmo se um corte impedir a votação.
            propostas.append(dict(indice=i, turno=turno, texto=e.get("texto"), votada=False))
            lendo = None
        elif tipo == "consulta":
            if propostas and not propostas[-1]["votada"] and propostas[-1]["turno"] == turno:
                propostas[-1].update(votada=True, texto=e.get("proposta") or propostas[-1]["texto"])
            else:
                propostas.append(dict(indice=i, turno=turno, texto=e.get("proposta"), votada=True))
        elif tipo == "interrupcao":
            cortes.append((i, e))
    lista = []
    for i, e in cortes:
        # O corte só é audível se a próxima voz do canal for a de quem interrompeu.
        seguinte = next((f for f in eventos[i:] if f["tipo"] == "fala"), None)
        antes = next((p for p in reversed(propostas) if p["indice"] < i), None)
        depois = next((p for p in propostas if p["indice"] > i), None)
        lista.append(dict(ms=e["ms"], autor=e.get("autor"), titular=e.get("titular"),
                          audivel=bool(seguinte and seguinte["autor"] == e.get("autor")),
                          antes=antes, depois=depois, mudou=mudou(antes, depois)))
    contadas = (eventos[-1].get("metricas") or {}).get("interrupcoes")
    # Sem eventos, só a contagem do fim distingue nenhum corte de um registro antigo.
    return dict(voz_total_ms=total,
                participantes=[dict(autor=a, voz_ms=n, parcela=n / total) for a, n in voz.items()],
                interrupcoes=lista if lista or contadas == 0 else None, contadas_no_fim=contadas)


def analisar(pasta):
    eventos = [json.loads(s) for s in (pasta / "eventos.jsonl").read_text(encoding="utf8").splitlines()]
    partes = conferir(pasta, eventos)
    original, video = pasta / "audio.wav", pasta / "Conselho.mp4"
    hashes = {p.name: hash_arquivo(p) for p in (original, video, pasta / "eventos.jsonl")}
    prova = pasta / "provas-mp4" / "verificacao.json"
    if prova.exists():
        v = json.loads(prova.read_text(encoding="utf8"))
        exigir(v["original"]["audio_sha256"] == hashes[original.name]
               and v["mp4"]["sha256"] == hashes[video.name], "Áudio ou vídeo alterado após a montagem")
    wav, mp4 = energia(original), energia(video)
    for canal in (wav, mp4):
        for p in partes:
            i = bisect_right(canal[-42], p["inicio"] - 1)
            exigir(i < len(canal[-42]) and canal[-42][i] + 40 <= p["fim"],
                   "Sem atividade verificável em " + p["arquivo"])
    trocas = []
    for a, b in zip(partes, partes[1:]):
        limites = {f"db{db}": entre(wav[db], a, b) for db in DB}
        trocas.append(dict(de=a["turno"], para=b["turno"], autor=a["autor"], destino=b["autor"],
                           interna=a["turno"] == b["turno"], fim_ms=a["fim"], inicio_ms=b["inicio"],
                           canal_ms=b["inicio"] - a["fim"], pausa_ms=limites["db-42"],
                           mp4_ms=entre(mp4[-42], a, b), **limites))
    return dict(estado=eventos[-1].get("status", "Fim registrado"), fim_ms=eventos[-1]["ms"],
                sha256=hashes, prova_montagem=prova.exists(), segmentos=partes,
                sem_sobreposicao=True, metodo="RMS em duas janelas consecutivas de 20 ms a −42 dBFS, mono a 8 kHz.",
                entre_turnos=resumo([x for x in trocas if not x["interna"]]),
                internas=resumo([x for x in trocas if x["interna"]]), transicoes=trocas,
                participacao=participacao(eventos, partes))


def segundos(n):
    return "—" if n is None else f"{n / 1000:.2f} s".replace(".", ",")


_CABECALHO = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Entre vozes · Oficina Viva</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(ellipse at 90% 0,#18354a,transparent 62%),#071421;
color:#eff6ff;font:16px/1.5 system-ui}
main{max-width:860px;margin:auto;padding:32px 5vw 60px}a{color:#94e7ce}header,article{display:grid;gap:8px}
h1,h2,b{letter-spacing:-.04em;line-height:1.15}h1{font-size:clamp(30px,6vw,55px);margin:10px 0}
h2{font-size:24px;margin:32px 0 9px}
p,small{color:#b4c9d8;margin:0}small{font-size:13px}
article{padding:16px;border-radius:16px;background:#0e2334d9;margin-top:18px}
.row,a.row{display:grid;grid-template-columns:1fr auto;align-items:center;gap:4px 10px}
a.row{border-top:1px solid #233b4c;padding:11px 0;text-decoration:none;font-size:15px}
a.row:hover,a.row:focus-visible{background:#173449}
a.row b{font-size:19px;color:var(--ink)}
.bar{display:block;grid-column:1/-1;background:#273d4c;border-radius:20px;position:relative;height:7px;margin:4px 0}
.bar:after{content:'';background:#eef9ff;width:1px;height:13px;position:absolute;left:var(--meta);top:-3px}
.bar i{display:block;height:100%;border-radius:20px;background:var(--ink)}
.voz .bar:after{display:none}.corte{border-top:1px solid #233b4c;padding-bottom:12px}.corte p{overflow-wrap:anywhere}
.hora{font-variant-numeric:tabular-nums;font-size:13px;color:#9daeba}
footer{margin-top:28px}footer a{display:block;margin:8px 0}
</style><main><header><a href="Conselho.mp4">▶ Assistir ao conselho</a>"""


def painel_participacao(p):
    partes = ['<h2>Participação</h2><article class="voz">'
              f'<small>Parcela de {segundos(p["voz_total_ms"])} de voz, sem contar as pausas</small>']
    for v in p["participantes"]:
        parcela = f'{100 * v["parcela"]:.1f}'
        partes.append(f"""<div class="row" style="--ink:#94e7ce"><span>{NOMES[v["autor"]]}</span>
<b>{segundos(v["voz_ms"])} · {parcela.replace(".", ",")}%</b><span class="bar"><i style="width:{parcela}%"></i></span></div>""")
    partes.append("</article><h2>Interrupções audíveis</h2>")
    lista, contadas = p["interrupcoes"], p["contadas_no_fim"]
    if lista is None:
        return "".join(partes) + "<p>não registrado</p>"

    def nome(a):
        return "não registrado" if a is None else escape(NOMES.get(a, str(a)))

    def proposta(rotulo, q):
        texto = escape(str(q["texto"])) if q and q["texto"] else "não registrado"
        nota = " (lida, sem ir a voto)" if q and not q["votada"] else ""
        return f"<p><b>{rotulo}{nota}:</b> {texto}</p>"
    audiveis = [c for c in lista if c["audivel"]]
    if audiveis:
        partes.append("<article><small>Toque para ouvir · A ordem dos fatos não prova a causa</small>")
    else:
        partes.append("<p>Nenhuma interrupção audível no registro.</p>")
    for c in audiveis:
        ponto = c["ms"] // 1000
        leitura = {None: "O registro não basta para dizer se a proposta mudou.",
                   True: "O texto da proposta mudou depois da interrupção. O registro não mostra por quê.",
                   False: "O texto da proposta seguinte é o mesmo."}[c["mudou"]]
        partes.append(f"""<div class="corte"><a class="row" style="--ink:#f6bf79;border:0"
href="Conselho.mp4#t={max(0, c["ms"] / 1000 - 2.5):.3f}"><span>{nome(c["autor"])} interrompeu · Falava: {nome(c["titular"])}</span>
<b>{ponto//60:02}:{ponto%60:02}</b></a>{proposta("Antes", c["antes"])}{proposta("Depois", c["depois"])}<small>{leitura}</small></div>""")
    if audiveis:
        partes.append("</article>")
    if len(audiveis) < len(lista):
        partes.append(f"<p>Cortes sem a voz de quem interrompeu logo em seguida: {len(lista) - len(audiveis)}.</p>")
    if contadas is not None and contadas != len(lista):
        partes.append(f"<p>O fim da sessão conta {escape(str(contadas))} e o registro mostra {len(lista)}. "
                      "A lista pode estar incompleta.</p>")
    return "".join(partes)


def painel(r):
    def grupo(chave, titulo):
        g = r[chave]
        internas = chave == "internas"
        if not g["total"]:
            return f"<h2>{titulo}</h2><p>Nenhuma pausa desse tipo.</p>"
        partes = [f'<h2>{titulo}</h2><p>{g["ate_1s"]} de {g["total"]} em até 1 s · '
                  f'Mediana {segundos(g["mediana_ms"])} · Maior {segundos(g["maximo_ms"])}</p>']
        escala = max(1500, g["maximo_ms"] or 0)
        partes.append(f'<article style="--meta:{100000 / escala:.3f}%"><small>Toque para ouvir · Linha branca em 1 s</small>')
        for t in r["transicoes"]:
            if t["interna"] != internas:
                continue
            ponto = t["fim_ms"] // 1000
            salto = max(0, t["fim_ms"] / 1000 - 2.5)
            n = t["pausa_ms"]
            cor = "#9daeba" if n is None else "#94e7ce" if n <= 1000 else "#f6bf79"
            par = NOMES[t["autor"]] + (" · mesma vez" if internas else " → " + NOMES[t["destino"]])
            partes.append(f"""<a class="row" href="Conselho.mp4#t={salto:.3f}" style="--ink:{cor}">
<span>{par}</span><b>{segundos(n)}</b>
<span class="bar"><i style="width:{100*(n or 0)/escala:.3f}%"></i></span>
<small>{ponto//60:02}:{ponto%60:02} · Canal {t["canal_ms"]} ms</small>
<small>MP4 {segundos(t["mp4_ms"])}</small></a>""")
        sensibilidade = " · ".join(f"−{abs(k)} dBFS {g['sensibilidade'][str(k)]['ate_1s']}/{g['total']}" for k in DB)
        partes.append(f'<small>{sensibilidade}</small><small>Indeterminadas {g["indeterminadas"]} · '
                      f'MP4 em até 1 s {g["mp4"]["ate_1s"]}/{g["total"]}</small></article>')
        return "".join(partes)
    return (_CABECALHO + f'<small>Oficina Viva · {escape(str(r["estado"]))}</small>'
            '<h1>O tempo entre as vozes</h1>'
            f'<p>{len(r["segmentos"])} trechos conferidos no canal, sem sobreposição.</p></header>'
            + painel_participacao(r["participacao"]) + grupo("entre_turnos", "Passagens de turno") + grupo("internas", "Dentro do mesmo turno")
            + '<footer><p>As barras mostram o intervalo audível no WAV original. O relógio do canal mede '
            'apenas a distância entre arquivos. O MP4 tem uma segunda medição após a codificação.</p>'
            f'<p>{r["metodo"]} O traço indica uma pausa indeterminada.</p>'
            '<a href="pausas.json">Abrir medições e verificações de integridade</a></footer></main></html>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pasta", type=Path)
    pasta = parser.parse_args().pasta
    relatorio = analisar(pasta)
    html = painel(relatorio)
    (pasta / "pausas.json").write_text(json.dumps(relatorio, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    (pasta / "Fluidez.html").write_text(html, encoding="utf8")
    for chave in ("entre_turnos", "internas"):
        g = relatorio[chave]
        print(chave, g["ate_1s"], "de", g["total"], "em até 1 s, mediana",
              segundos(g["mediana_ms"]), "máxima", segundos(g["maximo_ms"]))


if __name__ == "__main__":
    main()
