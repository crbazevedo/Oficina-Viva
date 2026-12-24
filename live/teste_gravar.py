from email.message import Message
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,main
from unittest.mock import patch
import servidor as s


class Gravar(TestCase):
    def test_envio_interrompido_e_recusado_e_pode_ser_repetido(self):
        uid='a'*24
        audio=b'\x1aE\xdf\xa3'+bytes(6000)
        with TemporaryDirectory() as t:
            destino=Path(t)/uid/'voz.webm'
            destino.parent.mkdir()
            def enviar(corpo):
                # O cabeçalho anuncia o áudio inteiro, mesmo que o corpo pare antes.
                req=s.Sala.__new__(s.Sala)
                req.path='/gravar'
                req.rfile=BytesIO(corpo)
                req.headers=Message()
                for k,v in [('Host',s.ORIGEM[7:]),('Origin',s.ORIGEM),('X-Oficina','nativa'),
                            ('X-Registro',uid),('Content-Length',str(len(audio)))]:
                    req.headers[k]=v
                req.dar=lambda dados,code=200:code
                with patch('builtins.print'):
                    return req.do_POST()
            with patch.object(s,'REG',Path(t)),patch.dict(s.active,{uid:dict(t=s.time.monotonic())}):
                self.assertEqual(enviar(audio[:100]),409)
                self.assertFalse(destino.exists())
                self.assertEqual(enviar(audio),200)
                self.assertEqual(destino.read_bytes(),audio)


if __name__=='__main__':
    main()
