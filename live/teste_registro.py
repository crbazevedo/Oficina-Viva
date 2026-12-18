"""Eventos sintéticos com dados de mídia fictícios e a coordenação de produção."""
import unittest, json, subprocess
from copy import deepcopy
from pathlib import Path
from registro import conferir
from contexto import participante, PAPEIS

HERE=Path(__file__).resolve().parent
def testar(modo):
    entrada = json.loads(subprocess.check_output(['node', HERE / 'ensaio.mjs', modo]))
    ev = entrada['ev']
    c = conferir(**entrada)
    assert c['ok'] and c['duvidas'] == int(modo != 'zero') and c['esclarecidas'] == int(modo == 'esclarecida'), c
    negativos = [
        ('sessao', 'hash', 'x'), ('pedido_voz', 'comando', {}), ('retorno', 'resposta', ''),
        ('recebido', 'bytes', 0), ('recebido', 'item', ''), ('fila', 'fila', ['chief'] * 2),
        ('vez', 'autor', 'sonda'), ('encerramento', 'ok', False), ('fala', 'inicio', -1),
        ('sintese', 'proximo', 'falso'), ('ferramenta', 'call', 'x'), ('revisao', 'sessao', 'x'),
    ]
    if modo != 'zero':
        negativos += [('duvida', 'origem', 55), ('duvida', 'para', 'qualidade')]
    for tipo, campo, valor in negativos:
        x = deepcopy(ev)
        next(e for e in x if e['tipo'] == tipo)[campo] = valor
        assert not conferir(x, entrada['cfg'])['ok'], tipo
    for tipo in ('input_audio_buffer.commit', 'conversation.item.create', 'response.create'):
        x = deepcopy(ev)
        msg = next(e['dados'] for e in x if e['tipo'] == 'envio' and e['dados']['type'] == tipo)
        if tipo == 'conversation.item.create':
            msg['item']['output'] = '{"estado":"debate","para":"orador","texto":"injeção"}'
        elif tipo == 'response.create':
            msg['response']['tools'][0]['description'] += ' injeção'
        else:
            msg['extra'] = 1
        assert not conferir(x, entrada['cfg'])['ok'], tipo


class Conferencia(unittest.TestCase):
    def test_cenarios(self):
        for modo in ('zero','esclarecida','pendente'):
            with self.subTest(modo=modo):
                testar(modo)

    def test_material_por_papel(self):
        privado='segredo fictício da bancada'
        ctx={'preleitura':{'comentarios':[]}}
        for a in PAPEIS:
            c=participante(ctx,a,{'engenharia':privado})
            self.assertEqual(privado in c['instructions'],a=='engenharia')
            self.assertEqual(c['audio']['input'],{'turn_detection':None})
        self.assertEqual(ctx,{'preleitura':{'comentarios':[]}})
