"""Use somente a pauta fictícia, sem áudio, servidor ou transporte remoto."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from contexto_gemini import preparar, PAPEIS


class Pauta(unittest.TestCase):
    def setUp(self):
        self.pauta = json.loads((ROOT / 'exemplo/pauta.json').read_bytes())

    def test_preparacao_no_worker_com_entrada_finita(self):
        entrada = json.dumps(dict(id='init', pauta=self.pauta)) + '\n'
        saida = subprocess.run([sys.executable, '-I', '-S', '-B', 'motor/worker.py'],
                               input=entrada, cwd=ROOT, text=True, capture_output=True,
                               check=True, timeout=5)
        ctx = json.loads(saida.stdout)['resultado']
        self.assertEqual((ctx['minutos'], ctx['limiteAvaliacoes']), (10, 225))
        self.assertEqual(set(ctx['instrucoes']), set(PAPEIS))
        self.assertEqual(set(ctx['reflexoes']), set(PAPEIS))

    def test_citacao_inexistente(self):
        self.pauta['agenda']['citacao'] = 'Um resultado inventado.'
        with self.assertRaises(ValueError):
            preparar(self.pauta)

    def test_anexo_restrito_ao_destinatario(self):
        ctx = preparar(self.pauta, {'qualidade': 'MARCADOR_FICTICIO'})
        for tipo in ('instrucoes', 'reflexoes'):
            for autor, texto in ctx[tipo].items():
                self.assertEqual('MARCADOR_FICTICIO' in texto, autor == 'qualidade')


if __name__ == '__main__':
    unittest.main()
