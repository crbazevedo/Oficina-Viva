PYTHON ?= python3
.PHONY: check check-media live studio chaves conselho-codex

check:
	$(PYTHON) -B -m unittest discover -s sidecar -p 'teste_*.py'
	$(PYTHON) -B -m unittest discover -s live -p 'teste_*.py'
	$(PYTHON) -B -m protocolo.teste
	$(PYTHON) -B estudio/smoke.py
	node --test estudio/teste-verificar.cjs
	node --test live/teste_dialogo.mjs live/teste_conselho.mjs live/teste_escuta.mjs live/teste_pressao.mjs live/teste_paralelo.mjs live/teste_reserva.mjs live/teste_prioridade_reserva.mjs live/teste_intervencao.mjs
	@for f in live/*.js; do node --input-type=module --check < "$$f" || exit 1; done
	node --check protocolo/registro/gravar.cjs

check-media: check
	node sidecar/teste_palco.cjs
	$(PYTHON) -B estudio/smoke.py --chrome
	$(PYTHON) -B protocolo/registro/testar.py

live:
	$(PYTHON) -B live/servidor.py

studio:
	$(PYTHON) -B estudio/servidor.py

chaves:
	clang -fobjc-arc -framework Cocoa -framework Security estudio/Chaves.m -o estudio/OficinaChaves

# Usa a sessão do Codex CLI. Os arquivos do conselho ficam fora da distribuição.
conselho-codex:
	@test -n "$(MISSAO)" && test -n "$(SAIDA)" || (echo "Defina MISSAO e SAIDA"; exit 1)
	$(PYTHON) -B sidecar/sessao.py "$(MISSAO)" "$(SAIDA)/preparo"
	$(PYTHON) -B sidecar/conselho.py "$(SAIDA)/preparo/pauta.json" "$(SAIDA)/sala" --gravar
	$(PYTHON) -B sidecar/medir.py "$(SAIDA)/sala"
	$(PYTHON) -B sidecar/auditar.py "$(SAIDA)/sala" --pauta "$(SAIDA)/preparo/pauta.json"
	$(PYTHON) -B sidecar/ata.py "$(SAIDA)/sala"
