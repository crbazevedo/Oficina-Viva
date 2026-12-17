"""Abre uma cópia vazia e local. Não executa agentes nem acessa o Chaves."""
from pathlib import Path
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError, HTTPError
from urllib.request import Request, build_opener, ProxyHandler


def testar(navegador=False):
    src=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        for nome in ('contratos.py','motor.py','painel.html','voz.py','servidor.py'):
            shutil.copyfile(src/nome, Path(tmp)/nome)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        base=f'http://127.0.0.1:{port}'
        env=dict(os.environ,OFICINA_PORT=str(port))
        srv=subprocess.Popen([sys.executable,'-B','servidor.py'],cwd=tmp,env=env)
        http=build_opener(ProxyHandler({}))
        def get(caminho):
            with http.open(base+caminho,timeout=2) as r:
                return r.read()
        try:
            for _ in range(50):
                if srv.poll() is not None:
                    raise RuntimeError('Servidor não iniciou.')
                try:
                    info=json.loads(get('/saude'))
                    break
                except URLError:
                    time.sleep(.1)
            else:
                raise TimeoutError('Servidor sem resposta.')
            assert info['pid']==srv.pid and info['app']=='oficina'
            assert get('/')==(src/'painel.html').read_bytes()
            assert json.loads(get('/estado'))==dict(jobs=[],active='',seq=0)
            for req,code in ((Request(base+'/dados/estado.json'),404),
                             (Request(base+'/acao',data=b'{}'),403),
                             (Request(base+'/voz',data=b'{}'),403)):
                try:
                    http.open(req,timeout=2).close()
                except HTTPError as e:
                    assert e.code==code,(e.code,code)
                else:
                    raise AssertionError('Rota deveria ser recusada.')
            if navegador:
                subprocess.run(['node',str(src/'smoke.cjs'),base],check=True,timeout=35)
        finally:
            srv.terminate()
            srv.wait(timeout=5)
    print('Estúdio vazio, leitura local e restrições HTTP conferidos.')


if __name__=='__main__':
    testar('--chrome' in sys.argv)
