"""Codex da sessão ChatGPT por stdio. Uma thread efêmera e isolada por observação."""
import asyncio
import itertools
import json
import os
import tempfile


class FalhaCodex(RuntimeError):
    """Erro local sem incluir prompt, conta, segredo ou mensagens brutas do servidor."""


def _ambiente():
    chaves = ("HOME", "PATH", "TMPDIR", "USER", "LOGNAME", "LANG", "LC_ALL",
              "SHELL", "__CF_USER_TEXT_ENCODING")
    return {k: os.environ[k] for k in chaves if k in os.environ}


def _verificar_thread(r, modelo, pasta):
    t, s = r.get("thread") or {}, r.get("sandbox") or {}
    if not (r.get("isolatedDynamicTools") is True and t.get("ephemeral") is True
            and r.get("instructionSources") == [] and t.get("turns") == []
            and t.get("modelProvider") == r.get("modelProvider") == "openai"
            and r.get("model") == modelo and r.get("approvalPolicy") == "never"
            and s.get("type") == "readOnly" and s.get("networkAccess") is False
            and os.path.realpath(r.get("cwd") or ".") == os.path.realpath(pasta)):
        raise FalhaCodex("O Codex não confirmou o isolamento da sessão.")
    return t["id"]


async def _resposta(fila, turno, on_delta):
    """Uma fala pública. Não encaminha raciocínio, comentários ou ferramentas."""
    partes, item, final = [], None, None
    while True:
        metodo, p = await fila.get()
        if metodo == "fim":
            raise FalhaCodex("Conexão local do Codex interrompida.")
        if (p.get("turnId") or (p.get("turn") or {}).get("id")) != turno:
            continue
        if metodo in ("item/started", "item/completed"):
            i = p["item"]
            if i["type"] in ("userMessage", "reasoning"):
                continue
            if i["type"] != "agentMessage" or i.get("phase") != "final_answer":
                raise FalhaCodex("Item inesperado na resposta isolada.")
            if metodo == "item/started" and item is None:
                item = i["id"]
            elif metodo == "item/completed" and i["id"] == item and final is None:
                final = i["text"]
            else:
                raise FalhaCodex("Sequência de resposta inválida.")
        elif metodo == "item/agentMessage/delta":
            if not item or p["itemId"] != item or final is not None:
                raise FalhaCodex("Fragmento de texto sem vínculo com a fala.")
            partes.append(p["delta"])
            if on_delta is not None:
                on_delta(p["delta"])
        elif metodo == "turn/completed":
            if p["turn"]["status"] != "completed":
                raise FalhaCodex("O turno do Codex não terminou com sucesso.")
            if not final or "".join(partes) != final:
                raise FalhaCodex("O texto final não confere com o fluxo recebido.")
            return final


class Codex:
    """Processo compartilhado, sem memória ou permissões compartilhadas entre pedidos."""
    model = "gpt-6-luna"

    def __init__(self):
        self._proc = self._leitor = self._temp = None
        self._ids = itertools.count(1)
        self._pedidos, self._filas = {}, {}
        self._ativo = False
        self.calls = self.completed = 0

    async def __aenter__(self):
        self._temp = tempfile.TemporaryDirectory(prefix="oficina-codex-")
        try:
            self._proc = await asyncio.create_subprocess_exec(
                "codex", "app-server", "--stdio",
                "-c", 'approval_policy="never"', "-c", 'model_provider="openai"',
                "-c", 'web_search="disabled"', "-c", 'sandbox_mode="read-only"',
                "--disable", "plugins", "--disable", "apps", "--disable", "memories",
                "--disable", "multi_agent", "--disable", "shell_tool",
                cwd=self._temp.name, env=_ambiente(), start_new_session=True,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, limit=4*1024*1024)
            self._leitor = asyncio.create_task(self._ler())
            await asyncio.wait_for(self._iniciar(), 20)
            return self
        except BaseException:
            await self.__aexit__(None, None, None)
            raise

    async def _iniciar(self):
        await self._rpc("initialize", {
            "clientInfo": {"name": "oficina_viva", "title": "Oficina Viva", "version": "1.0.0"},
            "capabilities": {"experimentalApi": True}})
        self._escrever({"method": "initialized", "params": {}})
        conta = await self._rpc("account/read", {"refreshToken": False})
        if (conta.get("account") or {}).get("type") != "chatgpt":
            raise FalhaCodex("Entre no Codex com ChatGPT. Este modo não aceita chave de API.")
        self._ativo = True

    async def __aexit__(self, *_):
        self._ativo = False
        if self._proc and self._proc.returncode is None:
            self._proc.stdin.close()
            try:
                await asyncio.wait_for(self._proc.wait(), 1.5)
            except asyncio.TimeoutError:
                if self._proc.returncode is None:
                    self._proc.kill()
                await self._proc.wait()
        if self._leitor:
            self._leitor.cancel()
            await asyncio.gather(self._leitor, return_exceptions=True)
        if self._temp:
            self._temp.cleanup()

    def _escrever(self, dados):
        if self._leitor.done() or self._proc.stdin.is_closing():
            raise FalhaCodex("Codex local indisponível.")
        self._proc.stdin.write(json.dumps(dados, ensure_ascii=False).encode() + b"\n")

    async def _rpc(self, metodo, params):
        n = next(self._ids)
        futuro = self._pedidos[n] = asyncio.get_running_loop().create_future()
        try:
            self._escrever({"id": n, "method": metodo, "params": params})
            await self._proc.stdin.drain()
            return await futuro
        finally:
            self._pedidos.pop(n, None)

    async def _ler(self):
        try:
            async for linha in self._proc.stdout:
                d = json.loads(linha)
                if "method" not in d:
                    f = self._pedidos.get(d.get("id"))
                    if f and not f.done():
                        if "error" in d:
                            f.set_exception(FalhaCodex("O Codex local recusou a operação."))
                        else:
                            f.set_result(d["result"])
                    continue
                if "id" in d:  # Nenhum pedido de ferramenta, credencial ou aprovação.
                    self._escrever({"id": d["id"], "error": {"code": -32601, "message": "Indisponível"}})
                    continue
                m, p = d["method"], d.get("params") or {}
                if m == "account/updated" and p.get("authMode") != "chatgpt":
                    return
                fila = self._filas.get(p.get("threadId"))
                if fila is not None and m in ("item/started", "item/completed",
                                              "item/agentMessage/delta", "turn/completed"):
                    fila.put_nowait((m, p))
        finally:
            self._ativo = False
            for f in self._pedidos.values():
                if not f.done():
                    f.set_exception(FalhaCodex("Codex local indisponível."))
            for fila in self._filas.values():
                fila.put_nowait(("fim", {}))

    async def ask(self, prompt, on_delta=None, timeout=35):
        """on_delta recebe str em ordem no loop asyncio. Não bloqueie o callback."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt vazio.")
        return await asyncio.wait_for(self._perguntar(prompt, on_delta), timeout)

    async def _perguntar(self, prompt, on_delta):
        if not self._ativo:
            raise FalhaCodex("Sessão ChatGPT do Codex indisponível.")
        r = await self._rpc("thread/start", {
            "ephemeral": True, "isolatedDynamicTools": True, "dynamicTools": [],
            "environments": [], "model": self.model,
            "baseInstructions": "Você é um participante da Oficina Viva, em português brasileiro.",
            "developerInstructions": "Use apenas o contexto fornecido. Siga o formato pedido. "
                                     "Sem ferramentas ou raciocínio privado na resposta."})
        uid = _verificar_thread(r, self.model, self._temp.name)
        if uid in self._filas or not self._ativo:
            raise FalhaCodex("Thread indisponível.")
        fila = self._filas[uid] = asyncio.Queue()
        turno = None
        try:
            self.calls += 1
            t = await self._rpc("turn/start", {"threadId": uid, "effort": "low",
                                  "input": [{"type": "text", "text": prompt}]})
            turno = t["turn"]["id"]
            saida = await _resposta(fila, turno, on_delta)
            turno = None
            self.completed += 1
            return saida
        finally:
            self._filas.pop(uid, None)
            if self._ativo:
                if turno:
                    self._escrever({"id": next(self._ids), "method": "turn/interrupt",
                                    "params": {"threadId": uid, "turnId": turno}})
                self._escrever({"id": next(self._ids), "method": "thread/unsubscribe",
                                "params": {"threadId": uid}})
