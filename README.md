# Oficina Viva

Um estúdio de desenvolvimento e uma sala em que quatro agentes discutem uma proposta em voz. O titular acompanha, intervém e mantém a decisão final.

| Para | Entrada | O que acontece |
|---|---|---|
| Reunir pelo Codex com voz do Mac | [Modo Codex](sidecar/README.md) · porta 18764 | A conta ChatGPT do CLI produz texto incremental. O Mac dá voz aos participantes. Não requer chave de API. |
| Abrir a sala Live | [live](live/README.md) · porta 18763 | Produto, Engenharia, Qualidade e Chief of Staff com sessões de voz separadas. |
| Preparar uma pauta ou gravar o palco em MP4 | [protocolo](protocolo/README.md) | Pré-leitura, comentários, respostas, prioridade e ferramentas de captura. |
| Criar uma ferramenta web | [estudio](estudio/README.md) · porta 18743 | Fluxo local com Codex, planejamento, execução e testes de interface. |
| Explorar a prévia experimental | [Sala 35B](previa/README.md) | Pauta fictícia e exemplos offline. Voz sem validação nesta prévia. |

## Primeira execução no Mac

Para o [modo Codex](sidecar/README.md), siga as instruções próprias da sala. Os comandos de configuração de chave abaixo são para o modo Live.

Requer Python 3.9+, Node moderno, Chrome, Command Line Tools do macOS e a voz local Luciana em português do Brasil. Para gerar código e preparar pautas, configure o Codex CLI. O Live usa a API da OpenAI e tem cobrança própria. A sala pode ser aberta sem iniciar uma chamada.

~~~sh
npm install --no-save --no-package-lock playwright@1.62.1
make check
make chaves
./estudio/OficinaChaves salvar
make live
~~~

Se a chave já estiver configurada, pule o comando de salvamento. Abra [Oficina Viva no Mac](http://127.0.0.1:18763/) e selecione **Ensaio de escuta** para iniciar um ensaio gravado e pago com quatro sessões. O ensaio é opcional. Uma pauta preparada libera a reunião diretamente. Os agentes podem pedir esclarecimentos e responder uns aos outros em voz. Para iniciar o [Estúdio](http://127.0.0.1:18743/), rode `make studio` em outro terminal.

## Antes da primeira reunião

Confira [o contrato de voz e seus limites](live/README.md). O teste verifica a capacidade de usar uma informação transmitida apenas por áudio. A discussão é consultiva. Uma prova aprovada não atesta que toda sugestão é boa ou que todo enunciado foi compreendido.

Os serviços escutam no endereço de loopback. O acesso móvel e o início automático do servidor ficam fora desta distribuição. A página deve permanecer aberta durante a sessão. Áudio, dados de execução e documentos da reunião ficam no Mac. O contexto e o áudio do encontro são enviados ao provedor de voz para inferência. Use somente dados autorizados.

## Verificação

- `make check` testa os contratos, a preparação simulada e o Estúdio. Os testes de navegador exigem as dependências indicadas na [instalação do Estúdio](estudio/README.md).
- `make check-media` acrescenta o navegador e a conversão de mídia com FFmpeg. Não chama modelos.
- [Gravar uma sessão](protocolo/README.md#gravar-uma-sessão-live) inicia chamadas reais. Use uma pasta de captura nova por sessão.

Não versione chaves, bancos locais, arquivos de configuração pessoal, atas, capturas ou transcrições. O repositório contém os fontes e os testes reproduzíveis.
