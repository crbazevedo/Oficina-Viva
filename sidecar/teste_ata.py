"""Caderno de sessão. Nenhum arquivo de reunião é alterado nos testes."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

if __package__:
    from .ata import montar, tempo
else:
    from ata import montar, tempo


def caderno(proposta='Versão A', voto='ressalva', turno=1):
    dados = dict(recomendacao=proposta, resumo='', proximo='', votos={}, falas=[],
                 metricas=dict(chamadas=0, impressoes=0, pedidos=0, interrupcoes=0, buscas=0))
    eventos = [dict(tipo='inicio', titulo='Exemplo', contexto='')]
    for n, texto in enumerate(('Versão A', proposta), 1):
        inicio = 60000*n - 480
        frase = dict(texto=texto, autor='chief', turno=n, fim=inicio+5050)
        dados['falas'].append(frase)
        eventos.extend([
            dict(tipo='fala', ms=inicio, autor='chief', turno=n),
            dict(tipo='legenda', ms=frase['fim']+1, **frase),
            dict(tipo='consulta', ms=frase['fim']+2, proposta=texto, turno=n),
        ])
        if n == 1:
            eventos.append(dict(tipo='voto', ms=frase['fim']+100, autor='qualidade',
                                turno=turno, voto=voto, motivo='Evidência <pendente>'))
    eventos.append(dict(tipo='fim', ms=130000))
    fontes = [json.dumps(dados), '\n'.join(map(json.dumps, eventos))]
    with patch.object(Path, 'read_text', side_effect=fontes), patch.object(Path, 'write_text') as salvar:
        montar(Path('.'))
    salvar.assert_called_once()
    return salvar.call_args.args[0]


class Caderno(unittest.TestCase):
    def test_literal_e_ressalva_anterior(self):
        s = caderno()
        self.assertEqual(s.count('PROPOSTA REPETIDA'), 1)
        self.assertIn('Bia · Ressalva registrada', s)
        self.assertIn('Evidência &lt;pendente&gt;', s)
        self.assertIn('Consulta 2 · Ouvir a mesma proposta', s)

    def test_normalizacao_nao_substitui_identidade(self):
        for outra in ('Versão A ', 'versão A', 'Versão A.', 'Versão B'):
            self.assertNotIn('PROPOSTA REPETIDA', caderno(outra))

    def test_ressalva_precisa_ser_da_consulta_em_questao(self):
        self.assertNotIn('PROPOSTA REPETIDA', caderno(voto='sim'))
        self.assertNotIn('PROPOSTA REPETIDA', caderno(turno=0))

    def test_marca_arredondada_busca_e_intervalo_real(self):
        self.assertEqual(tempo(59499), '00:59')
        self.assertEqual(tempo(59500), '01:00')
        s = caderno()
        self.assertIn('data-t="59.22" data-inicio="59520" data-fim="64570"><time>01:00', s)
        self.assertIn('data-t="119.22"><time>02:00</time><strong>Consulta 2', s)


if __name__ == '__main__':
    unittest.main()
