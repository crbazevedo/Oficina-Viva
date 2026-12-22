# Registro da prévia privada

**Origem provisória** · `e5b4ddd43f257699832e477296b3025d5d9b0dd6`, branch experimental `experimento/gravador-sck-avassetwriter`. Exportação local por `git archive`, sem histórico herdado, remoto, merge ou aprovação de release.

| Referência | Diferença relevante |
| --- | --- |
| Distribuição privada da sala experimental | A distribuição herdou do candidato a biblioteca fictícia, Alex, o fundo em gradiente e a entrada pessoal independente. Não inclui a pauta original, capa, painel, política externa do Companion ou registros privados. Não há equivalência demonstrada de autorização ou controle financeiro. |
| Candidato local `0d4c0ef` | O inventário de 52 itens coincide com o candidato GitHub. A evolução experimental acrescenta vídeo SCK opcional, viewport nativo nesse modo, pausa do operador, espera por preparo, diagnóstico de falhas e testes. A captura da aba continua padrão. |
| Ensaio `0ec58a2` | A cópia de preparo atual acrescenta identificação do ramo de falha em `live_resposta` e testes. O diagnóstico não identifica retroativamente a causa do ensaio. |
| Exportação original da prévia | Documentação, exclusões de artefatos em `.gitignore` e inventário atualizado. Código, pauta fictícia, dependências declaradas e testes preservados byte a byte. |

## Evidência por origem

- **Aqui, offline** · Node 24.24.0 e Python 3.9.6. `node --test testes/conversa.mjs` passou 6/6. `python3 -I -S -B testes/pauta.py` passou 3/3. Avaliações programadas e contexto fictício. Sem provedor, microfone ou captura.
- **Anterior, sintética** · O registro do ensaio integrado informa 0/4 em [aceite-persistencia](testes/aceite-persistencia.mjs) em ambas as revisões, 0ec58a2 e e5b4ddd. O teste injeta PCM tardio, PCM após cancelamento, terminal tardio e PCM duplicado. A ponte não recebe a identificação de origem usada pelo teste. Falhas em aberto, sem atribuição causal à degradação real. Não repetido nesta rodada.
- **Anterior, real** · Segundo o registro da operação de 0ec58a2 com a entrada original, houve interrupção aos 5min31s, três agentes indisponíveis, registro parcial, transcrições nulas e nenhuma decisão final. Integridade do áudio não verificada. Não se examinou mídia. Não há validação real desta prévia.

## Revisão de documentação sobre `d642e3d`

Após a exportação, foram revistos textos, comentários e o inventário. Em `previa/`, `node --test testes/conversa.mjs testes/persistencia.mjs testes/live-ramos.mjs` passou 29/29 e `python3 -I -S -B testes/pauta.py` passou 3/3. O aceite separado (`node --test testes/aceite-persistencia.mjs`) continuou em 0/4. O [marcador local](provedor.mjs#L122-L124) identifica a concessão despachada. [Duas origens distintas](testes/persistencia.mjs#L56) podem produzir os mesmos eventos observáveis. Antes de uso real, distinguir essas origens e repetir o aceite. Sem chamada de voz ou mudança funcional.

## Dependências e distribuição

O [lockfile v3](package-lock.json) foi copiado byte a byte da worktree SCK. O original continua não rastreado. SHA-256 `cafbce6de29f7017fc9feb6cba9226d3a7f1b6bde8b3ef3a458355b5023390c3`.

- **Conferência local.** Nome, requisito Node ≥24 e dependências da raiz coincidem com [package.json](package.json). Playwright e core 1.62.1, ws 8.23.4 dentro de ^8.18.3 e fsevents 2.3.2 opcional no macOS. Os pares de ws são opcionais. Os quatro registros coincidem com o inventário instalado na origem. Foram comparados nomes, versões, dependências e demais campos compartilhados com os manifestos locais.
- **Limite.** URLs do registro npm e formato dos valores SHA-512 conferidos. O lock indica script de instalação de fsevents. Nenhum script de pacote foi executado. Não houve download, consulta ao registro, instalação ou conferência do conteúdo dos pacotes contra os hashes. A reprodução em ambiente limpo continua sem validação.

Manter em revisão privada até definir origem definitiva, destino e visibilidade. Confirmar titularidade de código, textos, marca e interface, termos dos serviços e avisos de dependências antes de distribuir. Nenhuma licença foi atribuída. O aceite de áudio permanece pendente para uso real.

## Manutenção

O site estático em [docs](docs/index.html) usa caminhos relativos, sem build ou recursos externos. Ao mudar uma regra, atualize o exemplo, o teste correspondente e a evidência desta página. Revise a lista positiva antes de recalcular hashes. Não gere o inventário a partir de uma pasta usada.

Conferência local com `git diff --stat 0d4c0ef e5b4ddd`, `git ls-tree -r`, comparação de blobs, inspeção de textos e links, `git diff --cached --check` e `python3 -I -S -B iniciar.py --conferir`. O inventário cobre os arquivos distribuídos exceto ele próprio. Não assina a origem nem cobre dependências instaladas.
