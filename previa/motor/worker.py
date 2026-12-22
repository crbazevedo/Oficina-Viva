"""Ponte privada entre o coordenador Node e o motor da Oficina, sem acesso à rede.

Um processo atende uma pauta. O leitor nunca espera pelo modelo. Só o Node
conhece o transporte remoto e os limites da autorização desta sessão.
"""
from concurrent.futures import Future, ThreadPoolExecutor
from itertools import count
import json
from pathlib import Path
import re
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contexto_gemini import preparar, _publico
from motor.mesa import MesaDecisions
from motor.ponderar import LIMITE


class Ponte:
    def __init__(self):
        self.escrita = threading.Lock()
        self.lock = threading.Lock()
        self.sequencia = count(1)
        self.pendentes = {}
        self.fechada = False

    def emitir(self, msg):
        linha = json.dumps(msg, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        with self.escrita:
            sys.stdout.buffer.write(linha.encode('utf-8') + b'\n')
            sys.stdout.buffer.flush()

    def chamar(self, operacao, corpo):
        with self.lock:
            if self.fechada:
                raise RuntimeError('encerrada')
            rpc = 'g' + str(next(self.sequencia))
            f = self.pendentes[rpc] = Future()
        try:
            self.emitir(dict(rpc=rpc, operacao=operacao, corpo=corpo))
            msg = f.result(timeout=LIMITE if operacao == 'decisions' else 12)
            if 'erro' in msg or not isinstance(msg.get('resultado'), dict):
                raise ValueError('provedor')
            rid = msg.get('requestId')
            if not isinstance(rid, str) or not re.fullmatch('[a-zA-Z0-9_+./=:-]{1,256}', rid):
                rid = None
            return msg['resultado'], rid
        finally:
            with self.lock:
                self.pendentes.pop(rpc, None)

    def receber(self, msg):
        with self.lock:
            f = self.pendentes.pop(msg['rpc'], None)
            if f is not None:
                f.set_result(msg)  # resposta tardia ou repetida não tem mais destinatário

    def fechar(self):
        with self.lock:
            self.fechada = True
            for f in self.pendentes.values():
                f.cancel()
            self.pendentes.clear()


def principal():
    ponte = Ponte()
    linhas = iter(sys.stdin.buffer)
    try:
        inicio = json.loads(next(linhas))
        if inicio['id'] != 'init':
            raise ValueError('init')
        pauta = inicio['pauta']
        contexto = preparar(pauta)
        mesa = MesaDecisions(
            lambda corpo: ponte.chamar('decisions', corpo), contexto['objetivo'],
            preleitura=_publico(pauta)['preleitura'], memorias=contexto['memorias'],
            limite=contexto['limiteAvaliacoes'], simulado=False,
            gerar=lambda corpo: ponte.chamar('estruturada', corpo))
    except Exception:
        ponte.emitir(dict(id='init', erro='pauta_invalida'))
        return
    ponte.emitir(dict(id='init', resultado=contexto))
    vagas = threading.BoundedSemaphore(8)

    def atender(msg):
        try:
            res = mesa.post(msg['rota'], msg['corpo'])
            ponte.emitir(dict(id=msg['id'], resultado=res))
        except Exception:
            ponte.emitir(dict(id=msg['id'], erro='operacao_recusada'))
        finally:
            vagas.release()

    with ThreadPoolExecutor(max_workers=8, thread_name_prefix='oficina') as tarefas:
        try:
            for linha in linhas:
                if len(linha) > 262144:
                    break
                msg = json.loads(linha)
                if 'rpc' in msg:
                    ponte.receber(msg)
                elif vagas.acquire(blocking=False):
                    tarefas.submit(atender, msg)
                else:
                    ponte.emitir(dict(id=msg['id'], erro='motor_ocupado'))
        finally:
            ponte.fechar()
            mesa.fechar()


if __name__ == '__main__':
    try:
        principal()
    except Exception:
        # Nem a linha recebida nem detalhes do provedor devem chegar ao Terminal.
        sys.exit(1)
