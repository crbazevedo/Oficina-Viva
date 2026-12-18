"""Controles fora de reunião. A amostra e cada adulteração existem só em memória."""
from copy import deepcopy
import unittest

if __package__:
    from . import auditar as aud
else:
    import auditar as aud
from sessao import TODOS, AREAS, hashtexto, serial


def amostra():
    pauta = dict(titulo="Teste", contexto="X", objetivo="Y", dados=["A"], agenda={})
    v = hashtexto(serial(pauta))
    pauta.update(versao=v, leituras={a: {"versao": v} for a in TODOS}, respostas={a: {} for a in TODOS},
                 prioridade="X")
    base = {k: pauta[k] for k in ("objetivo", "dados", "leituras", "respostas", "prioridade")}
    eventos, inferencias, ditas = [], [], []
    anteriores, votos = {}, {}
    turno, agora = 0, 0

    def ev(tipo, **dados):
        nonlocal agora
        agora += 10
        eventos.append(dict(tipo=tipo, ms=agora, **dados))

    def chamada(a, k, r, **campos):
        i = 1 + len(inferencias)//2
        d = dict(pauta=base, eu=a, ouvidas=list(ditas), corte=len(ditas), anterior=anteriores.get(a), pedidos=[],
                 turno=turno, orador=None, segundos_restantes=100, consultas_anteriores=[], **campos)
        ev("codex", autor=a, categoria=k, chamada=i)
        entrada = dict(tipo="inicio", id=i, autor=a, categoria=k, entrada=d, inicio=agora)
        assinar(entrada)
        inferencias.append(entrada)
        ev("stream", autor=a, chamada=i, deltas=1, caracteres=len(serial(r)))
        inferencias.append(dict(tipo="fim", id=i, duracao_ms=10, stream_confere=True, resultado=r,
                                hash_resposta=hashtexto(serial(r)), deltas=[[10, len(serial(r))]]))

    def vez(a, acao, n):
        nonlocal turno
        turno += 1
        ev("concessao", turno=turno, autor=a, acao=acao, base=n)

    def falar(a, texto):
        nonlocal agora
        ev("fala", autor=a, turno=turno, duracao_ms=200, arquivo=f"{len(ditas)+1:03d}.wav")
        agora += 190
        ev("fim_fala", autor=a, turno=turno)
        obj = dict(id=len(ditas)+1, autor=a, turno=turno, fim=agora, texto=texto)
        ev("legenda", **obj)
        ditas.append(obj)

    ev("inicio", leituras=list(TODOS))
    chamada("produto", "fala", dict(fala=["Primeira", "Segunda"]))
    vez("produto", "abrir", 0)
    falar("produto", "Primeira")
    r = dict(acao="pedir", fala=["Comentário", "Condição"], alvo="A", posicao="Sob análise")
    chamada("qualidade", "escuta", r)
    anteriores["qualidade"] = {k: r.get(k, "") for k in aud.CAMPOS}
    ev("impressao", autor="qualidade", acao="pedir", base=1)
    ev("pedido", autor="qualidade", acao="pedir", base=1)
    falar("produto", "Segunda")
    vez("qualidade", "pedir", 1)
    chamada("qualidade", "revisão", dict(acao="manter"), minha_reserva=list(r["fala"]), base_reserva=1)
    falar("qualidade", "Comentário")
    ev("reavaliacao", autor="qualidade", acao="manter", turno=2)
    falar("qualidade", "Condição")
    chamada("chief", "fala", dict(acao="consultar", fala=["Proposta", "Votem"]))
    vez("chief", "consultar", 4)
    falar("chief", "Proposta")
    ev("consulta", turno=3, proposta="Proposta")
    for a in AREAS:
        chamada(a, "voto", dict(voto="sim", motivo="Teste", acao="ouvir"), proposta="Proposta")
        votos[a] = dict(voto="sim", motivo="Teste", base=5)
        ev("voto", autor=a, turno=3, **votos[a])
    chamada("chief", "síntese", dict(fala=["Fim"], resumo="Resumo", proximo="Tarefa"),
            proposta="Proposta", votos=deepcopy(votos))
    falar("chief", "Votem")
    vez("chief", "fechar", 5)
    falar("chief", "Fim")
    met = dict(chamadas=8, turnos=4, buscas=0, impressoes=1, pedidos=1, interrupcoes=0, consultas=1, votos=3)
    resultado = dict(status="recomendação", resumo="Resumo", proximo="Tarefa", metricas=met)
    ev("fim", decisao="Proposta", **resultado)
    ata = dict(falas=ditas, decisao_ceo=None, recomendacao="Proposta", votos=votos, historico=[], **resultado)
    return deepcopy(eventos), deepcopy(inferencias), deepcopy(ata), deepcopy(pauta)


def assinar(chamada):
    a = chamada["autor"]
    chamada["hash_prompt"] = aud.digest(a, aud.instrucoes(a, chamada["categoria"])[0], chamada["entrada"])


class Integridade(unittest.TestCase):
    def setUp(self):
        self.base = amostra()
        self.ev, self.diario, self.ata, self.pauta = self.base

    def _entrada(self, indice, esperado, **novos):
        chamada = self.diario[2*(indice-1)]
        chamada["entrada"].update(novos)
        # Conferir mesmo com um novo hash válido para a entrada adulterada.
        assinar(chamada)
        with self.assertRaisesRegex(ValueError, esperado):
            aud.conferir(*self.base)

    def test_trilha(self):
        r = aud.conferir(*self.base)
        self.assertEqual((r["chamadas"], r["frases"], r["votos"], r["revisoes"]), (8, 7, 3, 1))

    def test_legenda_futura(self):
        self._entrada(2, "prefixo", corte=2, ouvidas=self.ata["falas"][:2])

    def test_fim_posterior_ao_envio(self):
        self.diario[2]["inicio"] = self.ata["falas"][0]["fim"]-1
        with self.assertRaisesRegex(ValueError, "Áudio futuro"):
            aud.conferir(*self.base)

    def test_legenda_prematura(self):
        next(e for e in self.ev if e["tipo"] == "legenda")["ms"] = 20
        with self.assertRaisesRegex(ValueError, "Legenda precoce"):
            aud.conferir(*self.base)

    def test_historico_futuro(self):
        self._entrada(2, "histórico", consultas_anteriores=[{"revisar": "Proposta futura"}])

    def test_anterior_de_outro_agente(self):
        self._entrada(5, "impressão", anterior=self.diario[4]["entrada"]["anterior"])

    def test_fila_futura(self):
        self._entrada(2, "Fila", pedidos=["qualidade"])

    def test_reserva_alheia(self):
        self._entrada(3, "reserva", minha_reserva=["Proposta", "Votem"])

    def test_dado_extra(self):
        self._entrada(2, "Dado extra", legenda_em_reproducao="Segunda")

    def test_pauta_alterada(self):
        self.pauta["objetivo"] = "Outro"
        with self.assertRaisesRegex(ValueError, "Documento"):
            aud.conferir(*self.base)

    def test_consulta_divergente(self):
        self._entrada(5, "Proposta", proposta="Proposta diferente")

    def test_voto_reescrito(self):
        falso = deepcopy(self.ata["votos"])
        falso["produto"]["voto"] = "nao"
        self._entrada(8, "votos", votos=falso)

    def test_resumo_reescrito(self):
        self.ata["resumo"] = self.ev[-1]["resumo"] = "Mudança posterior"
        with self.assertRaisesRegex(ValueError, "Resumo"):
            aud.conferir(*self.base)

    def test_hash_nao_confere(self):
        self.diario[0]["hash_prompt"] = "outro"
        with self.assertRaisesRegex(ValueError, "Hash"):
            aud.conferir(*self.base)

    def test_id_de_chamada(self):
        self.diario[3]["id"] = 1
        with self.assertRaisesRegex(ValueError, "diários"):
            aud.conferir(*self.base)


if __name__ == "__main__":
    unittest.main()
