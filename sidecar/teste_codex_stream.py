"""Contratos offline. Nenhum teste inicia o Codex ou exige credenciais."""
import asyncio
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

if __package__:
    from .codex_stream import Codex, FalhaCodex, _ambiente, _verificar_thread, _resposta
else:
    from codex_stream import Codex, FalhaCodex, _ambiente, _verificar_thread, _resposta


def inicio(uid="t", **campos):
    r = dict(isolatedDynamicTools=True, model=Codex.model, modelProvider="openai",
             approvalPolicy="never", cwd=os.getcwd(), instructionSources=[],
             sandbox={"type": "readOnly", "networkAccess": False},
             thread=dict(id=uid, ephemeral=True, turns=[], modelProvider="openai"))
    r.update(campos)
    return r


def sequencia(nome="p", turno="n", texto="texto", fase="final_answer"):
    base = dict(threadId=nome, turnId=turno)
    item = dict(type="agentMessage", phase=fase, id="msg")
    yield "item/started", dict(base, item=item)
    for letra in texto:
        yield "item/agentMessage/delta", dict(base, itemId="msg", delta=letra)
    yield "item/completed", dict(base, item=dict(item, text=texto))
    yield "turn/completed", dict(threadId=nome, turn=dict(id=turno, status="completed"))


def fila(itens):
    f = asyncio.Queue()
    for item in itens:
        f.put_nowait(item)
    return f


class Isolamento(unittest.TestCase):
    def test_ambiente_sem_chaves_ou_provedores(self):
        with patch.dict(os.environ, dict(OPENAI_API_KEY="fora", CODEX_API_KEY="fora",
                                          OPENAI_BASE_URL="fora", CODEX_HOME="fora",
                                          ANTHROPIC_API_KEY="fora", PATH="bin"), clear=True):
            self.assertEqual(_ambiente(), {"PATH": "bin"})

    def test_exigir_confirmacao_isolada(self):
        self.assertEqual(_verificar_thread(inicio(), Codex.model, os.getcwd()), "t")
        for campos in [dict(isolatedDynamicTools=False), dict(instructionSources=["injetado"]),
                       dict(thread=dict(ephemeral=False)), dict(cwd="/"),
                       dict(model="outro"), dict(modelProvider="outro"),
                       dict(approvalPolicy="on-request"),
                       dict(sandbox=dict(type="readOnly", networkAccess=True))]:
            with self.subTest(campos=campos), self.assertRaises(FalhaCodex):
                _verificar_thread(inicio(**campos), Codex.model, os.getcwd())


class Fluxo(unittest.IsolatedAsyncioTestCase):
    async def test_rejeitar_chave_sem_enviar_tarefa(self):
        for tipo in ["apiKey", "headers", None]:
            c = Codex()
            c._escrever = Mock()
            c._rpc = AsyncMock(side_effect=[{}, {"account": {"type": tipo}}])
            with self.assertRaises(FalhaCodex):
                await c._iniciar()
            with self.assertRaises(FalhaCodex):
                await c.ask("teste")
            self.assertEqual(c.calls, 0)
            self.assertEqual(c._rpc.await_count, 2)

    async def test_so_texto_final_na_ordem_do_proprio_turno(self):
        privado = ("item/started", dict(turnId="n", item=dict(type="reasoning", text="interno")))
        outro = list(sequencia(turno="outro"))
        deltas = []
        eventos = [privado] + outro + list(sequencia(texto="ação"))
        self.assertEqual(await _resposta(fila(eventos), "n", deltas.append), "ação")
        self.assertEqual(deltas, list("ação"))

    async def test_recusar_item_errado_antes_de_divulgar(self):
        for eventos in [sequencia(fase="commentary"),
                        [("item/started", dict(turnId="n", item=dict(type="commandExecution")))],
                        [("fim", {})], list(sequencia())[1:]]:
            deltas = []
            with self.assertRaises(FalhaCodex):
                await _resposta(fila(eventos), "n", deltas.append)
            self.assertEqual(deltas, [])

    async def test_texto_divergente_ou_interrupcao_nao_completa(self):
        for adulteracao in ("texto", "turno"):
            eventos = list(sequencia())
            if adulteracao == "texto":
                eventos[-2][1]["item"]["text"] = "outro"
            else:
                eventos[-1][1]["turn"]["status"] = "interrupted"
            with self.assertRaises(FalhaCodex):
                await _resposta(fila(eventos), "n", None)

    async def test_cancelamento_envia_interrupcao_e_desinscreve(self):
        c = Codex()
        c._ativo = True
        c._temp = SimpleNamespace(name=os.getcwd())
        c._escrever = Mock()
        c._rpc = AsyncMock(side_effect=[inicio(), {"turn": {"id": "n"}}])
        task = asyncio.create_task(c.ask("teste"))
        for _ in range(20):
            await asyncio.sleep(0)
            if c._rpc.await_count == 2:
                break
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(c._filas, {})
        self.assertEqual(c.completed, 0)
        msgs = [call.args[0] for call in c._escrever.call_args_list]
        self.assertEqual([m["method"] for m in msgs], ["turn/interrupt", "thread/unsubscribe"])
        self.assertEqual(msgs[0]["params"], {"threadId": "t", "turnId": "n"})

    async def test_intercalar_quatro_threads_e_ignorar_raciocinio(self):
        c = Codex()
        stdout = asyncio.StreamReader()
        c._proc = SimpleNamespace(stdout=stdout)
        c._filas = {nome: asyncio.Queue() for nome in "abcd"}
        def evento(m, params):
            stdout.feed_data((json.dumps(dict(method=m, params=params)) + "\n").encode())
        for nome in "abcd":
            evento("item/reasoning/textDelta", dict(threadId=nome, delta="sigiloso"))
        for linha in zip(*(sequencia(nome=k, texto=k*4) for k in "abcd")):
            for m, p in linha:
                evento(m, p)
        stdout.feed_eof()
        await c._ler()
        for nome, f in c._filas.items():
            deltas = []
            self.assertEqual(await _resposta(f, "n", deltas.append), nome*4)
            self.assertEqual(deltas, [nome]*4)

    async def test_troca_de_conta_interrompe_as_filas(self):
        c = Codex()
        c._ativo = True
        stdout = asyncio.StreamReader()
        c._proc = SimpleNamespace(stdout=stdout)
        c._filas = {"t": asyncio.Queue()}
        stdout.feed_data(b'{"method":"account/updated","params":{"authMode":"apiKey"}}\n')
        stdout.feed_eof()
        await c._ler()
        self.assertFalse(c._ativo)
        self.assertEqual(c._filas["t"].get_nowait(), ("fim", {}))


if __name__ == "__main__":
    unittest.main()
