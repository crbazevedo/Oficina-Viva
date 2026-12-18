"""Reprodução somente leitura da origem e disponibilidade de cada entrada do conselho."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import conselho as c
    import sessao as s
finally:
    if __package__:
        sys.path.pop(0)


BASE = {"pauta", "eu", "ouvidas", "corte", "anterior", "pedidos", "turno", "orador",
        "segundos_restantes", "consultas_anteriores"}
EXTRAS = {"negociação": {"pedido", "intencao"}, "voto": {"proposta"},
          "síntese": {"proposta", "votos"}, "revisão": {"minha_reserva", "base_reserva"}}
CAMPOS = ("acao", "alvo", "posicao", "certeza", "urgencia", "perda", "rever")
CHIEF = s.CHIEF


def exigir(ok, motivo):
    if not ok:
        raise ValueError(motivo)


def instrucoes(autor, categoria):
    # O hash contempla inclusive o papel, o texto fixo da ferramenta e o JSON.
    if categoria == "fala" and autor == "produto":
        return [c.ABRIR]
    if categoria == "reserva" and autor == CHIEF:
        return [c.RESERVA]
    if categoria == "fala" and autor == CHIEF:
        return [c.ORADOR + c.FACILITAR + """
Agora ninguém está na fila. Decida se é hora de consultar as áreas sobre uma recomendação completa e fiel ou facilitar um ponto realmente aberto. {"acao":"consultar|pedir","fala":["...","..."]}"""]
    if categoria == "síntese" and autor == CHIEF:
        return [c.FECHAR, c.IMPASSE]
    if categoria == "voto" and autor in s.AREAS:
        return [c.VOTAR]
    if categoria == "escuta":
        return [c.ESCUTAR + (c.FACILITAR if autor == CHIEF else "")]
    if categoria == "conferência" and autor in s.AREAS:
        return [c.ESCUTAR + "\nO Chief está concluindo. Se houve distorção material ou ponto novo relevante, você ainda pode agir. Se o resumo é fiel, não recapitule."]
    return {"revisão": [c.REVER], "negociação": [c.NEGOCIAR], "devolução": [c.RETOMAR]}.get(categoria, [])


def digest(a, instrucao, entrada):
    return s.hashtexto(s.BASE + s.FUNCOES[a] + "\n" + instrucao + "\nDados\n" + s.serial(entrada))


def reunir(inferencias, eventos):
    """Os relógios podem empatar. A ordem dos dois diários também deve coincidir."""
    ids = [(e["tipo"], e["chamada"]) for e in eventos if e["tipo"] in ("codex", "stream")]
    exigir(ids == [({"inicio": "codex", "fim": "stream"}[x["tipo"]], x["id"]) for x in inferencias],
           "Os diários de inferência e da sala divergem")
    ini, fim = {}, {}
    for e in inferencias:
        i = e["id"]
        if e["tipo"] == "inicio":
            exigir(type(i) is int and i == len(ini) + 1, "Sequência de chamadas inválida")
            ini[i] = e
        else:
            exigir(i in ini and i not in fim, "Resposta duplicada ou sem pedido")
            fim[i] = e
    exigir(ini and ini.keys() == fim.keys(), "Faltam respostas")
    return ini, fim


def conferir(eventos, inferencias, ata, pauta):
    c.conferir_pauta(pauta)
    def unidades(r):
        return c.frases(r, partir=v2)
    base = {k: pauta[k] for k in ("objetivo", "dados", "leituras", "respostas", "prioridade")}
    ini, fim = reunir(inferencias, eventos)
    v2 = eventos[0].get("protocolo", 1) == 2
    exigir(eventos[0]["tipo"] == "inicio" and eventos[-1]["tipo"] == "fim" and
           sum(e["tipo"] in ("inicio", "fim") for e in eventos) == 2, "Limites da sessão inválidos")
    exigir(eventos[0]["leituras"] == list(pauta["leituras"]), "Leituras não confirmadas")
    fila, anteriores, ultimas, votos = {}, {}, {}, {}
    falas, versoes, historico, provas, partes = [], [], [], [], []
    turnos, finalizadas, fontes = {}, {}, {}
    proposta = tocando = aguardando = acordo = titular = None
    tempo_fim = 0
    total = Counter()
    nao_reproduzidas = []
    etapas = Counter(e["tipo"] for e in eventos)
    resultados = {i: x.get("resultado", {}) for i, x in fim.items()}

    def fonte(a, categorias, turno=None):
        i = next((i for i in reversed(finalizadas) if ini[i]["autor"] == a and
                  ini[i]["categoria"] in categorias and
                  (turno is None or ini[i]["entrada"]["turno"] == turno)), None)
        exigir(i and resultados[i], "Ausência de resposta anterior para " + a)
        return i

    def validar_entrada(i, e):
        cmd = ini[i]
        d, a, k = cmd["entrada"], cmd["autor"], cmd["categoria"]
        inicio, n, corte = cmd["inicio"], d["turno"], d["corte"]
        exigir(e["autor"] == a == d["eu"] and k == e["categoria"] and 0 <= inicio <= e["ms"],
               "Autor, categoria ou instante incorretos")
        exigir(set(d) == BASE | EXTRAS.get(k, set()) and d["pauta"] == base, "Dado extra ou pauta divergente")
        exigir(type(corte) is int and 0 <= corte <= len(falas) and d["ouvidas"] == falas[:corte],
               "Contexto diferente do prefixo público disponível")
        exigir(not corte or falas[corte-1]["fim"] <= inicio, "Áudio futuro entrou no contexto")
        exigir(type(d["segundos_restantes"]) is int and d["segundos_restantes"] >= 0,
               "Tempo de pauta inválido")
        # A tarefa pode estar na fila do semáforo. Validar o estado na captura
        # do contexto, que pode preceder o instante do envio ao Codex.
        exigir(any(v[0] <= inicio and v[1] == corte and v[2] == n and v[3] == d["pedidos"]
                   and v[4].get(a) == d["anterior"] and v[5] == d["consultas_anteriores"]
                   for v in versoes), "Fila, impressão anterior ou histórico não existiam neste corte")
        dono = turnos.get(n, {}).get("autor")
        exigir(d["orador"] in (None, dono), "Orador divergente")
        if k == "revisão":
            vez = turnos[n]
            exigir(a == dono and d["base_reserva"] == vez["base"] and
                   d["minha_reserva"] == list(unidades(resultados[fontes[n]])),
                   "Acesso a uma reserva não atribuída ao próprio autor")
        if k == "negociação":
            b = d["pedido"]["autor"]
            pedir = ultimas.get(b)
            exigir(a == dono and d["intencao"] == turnos[n]["acao"] and pedir and
                   d["pedido"] == {"autor": b, "alvo": pedir["alvo"]} and pedir["acao"] == "intervir",
                   "A negociação expôs material além do pedido")
        if k in ("síntese", "voto"):
            exigir(d["proposta"] == proposta and (k != "voto" or proposta),
                   "Proposta não publicada pelo titular")
        if k == "síntese":
            exigir(d["votos"] == votos, "A síntese usou votos indisponíveis")
        opcoes = instrucoes(a, k)
        if v2 and k == "voto" and c.reitera(historico, a, proposta):
            opcoes = [c.CONFIRMAR]
        instrucao = next((x for x in opcoes if digest(a, x, d) == cmd["hash_prompt"]), None)
        exigir(instrucao is not None, "Hash do prompt não reproduzido")
        if k == "síntese" and instrucao == c.FECHAR:
            exigir(set(votos) == set(s.AREAS) and all(v["voto"] == "sim" for v in votos.values()),
                   "Fechamento proposto sem apoio integral")
        provas.append(dict(id=i, autor=a, categoria=k, inicio_ms=inicio, corte=corte,
                           fim_publicado_ms=falas[corte-1]["fim"] if corte else None,
                           durante_audio=bool(tocando and tocando["ms"] <= inicio < tempo_fim),
                           hash_prompt=cmd["hash_prompt"]))

    for e in eventos:
        t, a, ms = e["tipo"], e.get("autor"), e["ms"]
        if t == "codex":
            try:
                validar_entrada(e["chamada"], e)
            except ValueError as exc:
                raise ValueError(f"Chamada {e['chamada']} · {exc}") from exc
        elif t == "stream":
            i = e["chamada"]
            r, f = resultados[i], fim[i]
            marcas = f["deltas"]
            exigir(a == ini[i]["autor"] and ms >= ini[i]["inicio"] and len(marcas) == e["deltas"]
                   and sum(q[1] for q in marcas) == e["caracteres"], "Fluxo de texto não confere")
            if "erro" not in f:
                exigir(f["stream_confere"] is True and marcas, "A resposta não corresponde ao fluxo")
                total["respostas"] += 1
                if s.hashtexto(s.serial(r)) != f["hash_resposta"]:
                    nao_reproduzidas.append(i)
                if v2:
                    bruto = f.get("texto_original", s.serial(r))
                    exigir(s.hashtexto(bruto) == f["hash_resposta"] and json.loads(bruto) == r
                           and len(bruto) == e["caracteres"], "Resposta bruta não confere")
                if ini[i]["categoria"] == "síntese" and (r.get("divergencia") or not unidades(r)):
                    historico.append(dict(revisar=r.get("divergencia", "Síntese ausente")))
            finalizadas[i] = ms
        elif t == "voto_pendente":
            i = fonte(a, {"voto"}, e["turno"])
            exigir(v2 and e["turno"] == len(turnos) and c.reitera(historico, a, proposta)
                   and c.sem_confirmacao(resultados[i]), "Pendência de voto inválida")
        elif t in ("impressao", "voto"):
            i = fonte(a, {"voto"} if t == "voto" else {"escuta", "conferência"})
            r, d = resultados[i], ini[i]["entrada"]
            exigir(e["base"] == d["corte"] and len(turnos) == d["turno"], "Decisão de outro corte")
            if t == "voto":
                if v2 and c.reitera(historico, a, proposta):
                    exigir(not c.sem_confirmacao(r), "Objeção retirada sem confirmação")
                exigir(a in s.AREAS and a not in votos and e["turno"] == len(turnos)
                       and e["voto"] == r["voto"] and e["motivo"] == r.get("motivo", "")
                       and proposta and proposta == d["proposta"], "Voto sem origem ou duplicado")
                votos[a] = {k: e[k] for k in ("voto", "motivo", "base")}
            else:
                exigir(e["acao"] == r.get("acao"), "Atitude diferente do resultado")
                anteriores[a] = {k: r.get(k, "") for k in CAMPOS}
        elif t in ("pedido", "revisao"):
            i = fonte(a, {"escuta", "conferência", "voto"})
            r = resultados[i]
            acao = r.get("acao")
            if r.get("voto", "sim") != "sim" and ini[i]["categoria"] == "voto" and acao != "intervir":
                acao = "pedir"
            if acao == "consultar" and (a != CHIEF or len(unidades(r)) < 2):
                acao = "pedir"
            exigir((a in fila) == (t == "revisao") and unidades(r) and acao == e["acao"]
                   and e["base"] == ini[i]["entrada"]["corte"], "Pedido sem intenção correspondente")
            fila[a] = ultimas[a] = dict(acao=acao, id=i, alvo=r.get("alvo") or r.get("motivo", ""))
            if acordo and acordo[0] == a:
                acordo = None
        elif t == "retirada":
            exigir(a in fila, "Retirada sem pedido")
            del fila[a]
            if acordo and acordo[0] == a:
                acordo = None
        elif t == "negociacao":
            i = fonte(a, {"negociação"}, e["turno"])
            b = e["solicitante"]
            exigir(ini[i]["entrada"]["pedido"]["autor"] == b and resultados[i]["acao"] == e["acao"],
                   "Cessão diferente do parecer do titular")
            if e["aplicada"]:
                exigir(a == titular and b in fila and e["turno"] == len(turnos), "Cessão inválida")
                if e["acao"] in ("ceder", "breve"):
                    acordo = (b, e["acao"])
        elif t == "interrupcao":
            exigir(acordo == (a, e["acordo"]) and e["titular"] == titular and partes
                   and a in fila and not tocando, "Interrupção sem autorização ou sem continuação")
            aguardando = a
            partes.clear()
            if turnos[len(turnos)]["acao"] in ("consultar", "fechar"):
                historico.append(dict(proposta=proposta, estado="interrompida"))
                proposta = None
        elif t == "reabertura":
            if turnos[len(turnos)]["acao"] == "consultar":
                historico.append(dict(proposta=proposta, votos=dict(votos), estado="reaberta"))
            partes.clear()
        elif t == "concessao":
            n, acao = e["turno"], e["acao"]
            exigir(n == len(turnos)+1 and not partes and not tocando and aguardando in (None, a),
                   "Concessão fora de ordem")
            titular, acordo, aguardando = a, None, None
            if acao == "consultar":
                proposta, votos = None, {}
            pedido = fila.pop(a, None)
            if acao in ("fechar", "impasse"):
                i = fonte(a, {"síntese"})
            elif acao == "retomar":
                i = fonte(a, {"devolução"})
                exigir(resultados[i].get("acao") == "retomar", "Retomada não solicitada")
            elif pedido:
                exigir(pedido["acao"] == acao, "Concessão de outra ação")
                i = pedido["id"]
            else:
                if v2 and a == CHIEF:
                    i = fonte(a, {"reserva"}, n-1)
                    exigir(not fila and e["base"] == len(falas), "Reserva sem prioridade ou validade")
                else:
                    i = fonte(a, {"fala"})
            exigir(e["base"] == ini[i]["entrada"]["corte"] and i not in fontes.values(),
                   "Reuso ou origem divergente da fala")
            fontes[n], turnos[n] = i, e
            partes = list(unidades(resultados[i]))
            exigir(partes, "Reserva sem voz")
        elif t == "fala":
            exigir(e["autor"] == titular and e["turno"] == len(turnos) and partes and
                   not tocando and ms >= tempo_fim and "texto" not in e, "Voz antecipada ou sobreposta")
            tocando = e
            tempo_fim = ms + e["duracao_ms"]
        elif t == "fim_fala":
            exigir(tocando and e["turno"] == tocando["turno"] and e["autor"] == titular
                   and ms == tempo_fim, "Fim inválido")
            tocando = None
        elif t == "legenda":
            exigir(not tocando and partes and ms >= tempo_fim and e["fim"] == tempo_fim and
                   e["texto"] == partes.pop(0) and e["autor"] == titular and e["turno"] == len(turnos)
                   and e["id"] == len(falas)+1, "Legenda precoce, duplicada ou sem autoria")
            falas.append({k: e[k] for k in ("id", "autor", "texto", "turno", "fim")})
        elif t == "reavaliacao":
            i = fonte(a, {"revisão"}, e["turno"])
            r = resultados[i]
            exigir(a == titular and e["acao"] == r["acao"], "Revisão sem origem")
            if e["acao"] == "retirar":
                partes.clear()
            elif e["acao"] == "revisar" and unidades(r) and sum(x["turno"] == e["turno"] for x in falas) == 1:
                partes = list(unidades(r))
        elif t == "consulta":
            exigir(titular == CHIEF and turnos[len(turnos)]["acao"] == "consultar"
                   and e["turno"] == len(turnos) and falas[-1]["texto"] == e["proposta"]
                   and falas[-1]["turno"] == e["turno"] and ms >= falas[-1]["fim"], "Consulta não audível")
            proposta = e["proposta"]
        versoes.append((ms, len(falas), len(turnos), list(fila), dict(anteriores), list(historico)))
    fim_sala = eventos[-1]
    exigir(not tocando and not aguardando and not partes and len(falas) == etapas["fala"]
           == etapas["legenda"] == etapas["fim_fala"] and falas == ata["falas"], "Ata ou voz incompleta")
    exigir(historico == ata["historico"] and ata["votos"] == votos, "Histórico ou votos divergentes")
    exigir(ata["status"] in ("recomendação", "impasse") and not fila and titular == CHIEF
           and ata["decisao_ceo"] is None, "Sessão sem encerramento verificável")
    encerramento = turnos[len(turnos)]
    r = resultados[fontes[len(turnos)]]
    exigir(ata["resumo"] == r.get("resumo", "") == fim_sala["resumo"] and
           ata["proximo"] == r.get("proximo", "Revisar a sessão incompleta antes de retomar.") == fim_sala["proximo"]
           and ata["status"] == fim_sala["status"], "Resumo não sustentado pelo Chief")
    if ata["status"] == "recomendação":
        exigir(encerramento["acao"] == "fechar" and proposta == ata["recomendacao"] == fim_sala["decisao"]
               and set(votos) == set(s.AREAS) and all(v["voto"] == "sim" for v in votos.values()),
               "Recomendação sem consenso verificável")
    else:
        exigir(encerramento["acao"] == "impasse" and ata["recomendacao"] is None, "Impasse inconsistente")
    metricas = dict(chamadas=len(ini), turnos=len(turnos), buscas=0, impressoes=etapas["impressao"],
                    pedidos=etapas["pedido"], interrupcoes=etapas["interrupcao"],
                    consultas=etapas["consulta"], votos=etapas["voto"])
    exigir(metricas == ata["metricas"] == fim_sala["metricas"], "Contagens divergentes")
    return dict(ok=True, estado=ata["status"], versao=pauta["versao"], **metricas,
                frases=len(falas), deltas=sum(len(x["deltas"]) for x in fim.values()),
                prompts_reproduzidos=len(provas), respostas_em_fluxo=total["respostas"],
                respostas_compactas_reproduzidas=total["respostas"] - len(nao_reproduzidas),
                hashes_brutos_nao_reproduzidos=[] if v2 else nao_reproduzidas,
                erros_ou_cancelamentos=len(ini)-total["respostas"],
                durante_audio=sum(p["durante_audio"] for p in provas), revisoes=etapas["reavaliacao"],
                negociacoes=etapas["negociacao"], retiradas=etapas["retirada"],
                origens_dos_turnos=fontes, entradas=provas, limites=[
                    "Conferência de consistência local. Os registros não são assinados pelo provedor.",
                    "O fim registrado é o do canal. A auditoria de mídia verifica separadamente os arquivos. Não mede quando o fone de cada pessoa reproduziu o áudio.",
                    "A negociação recebe o alvo declarado no pedido. A revisão pode consultar a reserva do próprio autor. Não se exclui coincidência verbal com dados já disponíveis.",
                    "Compara as entradas ao pré-read e aos eventos anteriores. Não prova a compreensão, o efeito causal de uma objeção nem o isolamento interno do modelo.",
                    "O diário conserva tamanhos dos deltas e o resultado estruturado. Só se reproduz o hash bruto quando a serialização coincide."
                ])


def auditar(pasta, arquivo_pauta):
    def carregar(p):
        return json.loads(p.read_bytes())

    def linhas(nome):
        return [json.loads(linha) for linha in (pasta / nome).read_bytes().splitlines()]

    ata, pauta = carregar(pasta / "ata.json"), carregar(arquivo_pauta)
    r = conferir(linhas("eventos.jsonl"), linhas("inferencias.jsonl"), ata, pauta)
    arquivos = [arquivo_pauta, pasta / "ata.json", pasta / "eventos.jsonl", pasta / "inferencias.jsonl"]
    backlog = pasta / "backlog.json"
    if backlog.exists():
        b = carregar(backlog)
        exigir(b["owner"] == CHIEF and b["pauta"] == pauta["versao"] and b["tarefa"] == ata["proximo"]
               and b["enviado"] is False, "Backlog divergente")
        arquivos.append(backlog)
    r["sha256"] = {p.name: sha256(p.read_bytes()).hexdigest() for p in arquivos}
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pasta", type=Path)
    p.add_argument("--pauta", type=Path, required=True)
    args = p.parse_args()
    destino = args.pasta / "causalidade.json"
    try:
        r = auditar(args.pasta, args.pauta)
    except (ValueError, KeyError, TypeError, IndexError, OSError) as erro:
        s.gravar(destino, dict(ok=False, erro=str(erro)))
        raise
    s.gravar(destino, r)
    print(s.serial({k: v for k, v in r.items() if type(v) in (bool, str, int)}))


if __name__ == "__main__":
    main()
