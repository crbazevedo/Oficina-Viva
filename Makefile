PYTHON ?= python3
.PHONY: check check-media live studio chaves

check:
	$(PYTHON) -B -m unittest discover -s live -p 'teste_*.py'
	$(PYTHON) -B -m protocolo.teste
	$(PYTHON) -B estudio/smoke.py
	node --test estudio/teste-verificar.cjs
	@for f in live/*.js; do node --input-type=module --check < "$$f" || exit 1; done
	node --check protocolo/registro/gravar.cjs

check-media: check
	$(PYTHON) -B estudio/smoke.py --chrome
	$(PYTHON) -B protocolo/registro/testar.py

live:
	$(PYTHON) -B live/servidor.py

studio:
	$(PYTHON) -B estudio/servidor.py

chaves:
	clang -fobjc-arc -framework Cocoa -framework Security estudio/Chaves.m -o estudio/OficinaChaves
