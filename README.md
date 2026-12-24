# Oficina Viva

A Oficina Viva reúne um estúdio de desenvolvimento e salas de discussão por voz. Na [sala experimental](previa/README.md), uma pessoa conversa com quatro agentes e mantém a decisão final.

## ReCoTurn na Oficina Viva

Se Lia explica uma falha e logo depois conta que a corrigiu, ainda faz sentido Bia interromper? **ReCoTurn (Reflect–Coordinate–Turn)** é o nome de trabalho de um padrão para coordenar a fala enquanto a conversa continua.

1. **Reflect** — Cada ouvinte forma uma impressão com o áudio disponível. Enquanto os outros também avaliam a fala, um novo trecho pode levá-lo a reformular ou retirar um pedido.
2. **Coordinate** — A sala considera os pedidos, quem está falando e a prioridade da pessoa. A escuta continua durante a negociação.
3. **Turn** — A sala revalida a vez. O agente pode desistir. Se falar, os demais passam a ouvi-lo.

Na prévia, sessões Gemini Live transportam voz; avaliações pelo motor de Decisions participam da reflexão e da negociação. Esses componentes e os marcos de análise são escolhas desta implementação, não exigências do padrão.

```mermaid
flowchart LR
  V["Fala em curso"] --> G["Gemini Live<br/>áudio por ouvinte"]
  G --> R["Reflect<br/>análise em marcos"]
  R --> C["Coordinate<br/>pedidos e negociação"]
  C --> T["Turn<br/>revalidação e voz"]
  D["Decisions API<br/>avaliações"] -.-> R
  D -.-> C
  G -. "escuta continua" .-> C
```

### Como os agentes compartilham a palavra

Cada agente participa do ciclo ReCoTurn. A reflexão é individual e a sala coordena o uso do canal de áudio. Neste exemplo da prévia, Alex fala e os quatro agentes ouvem em paralelo. Quando um deles assume a vez, os demais passam a ouvi-lo.

![Alex fala para quatro ouvintes. Lia, Tom e Bia podem rever pedidos enquanto Caio facilita. A sala revalida a vez antes de liberar a próxima voz.](.github/recoturn-sala.svg)

Durante a fala de outro agente, a [negociação de uma intervenção](previa/sala/impressoes.js#L113-L162) pode resultar em uma concessão provisória. Uma nova leitura pode invalidar o acordo. Para interromper, a sala ainda verifica a pausa e a prioridade humana. Na [troca de turno](previa/sala/conselho.js#L768-L776), o agente pode desistir.

Na prévia, [a ponte de áudio](previa/sala/gemini.js#L166-L187) encaminha cada bloco à sessão de voz e guarda uma cópia para análise.

```js
this.rt(p,{audio:{mimeType:'audio/pcm;rate=16000',data:b64(pcm)}})
this.bytes+=pcm.byteLength;this.blocos.push(pcm.slice())
```

O envio é contínuo durante a fala. A [análise parcial](previa/sala/escuta.js#L118-L150) ocorre em momentos selecionados. O [artigo do GitHub Pages](https://crbazevedo.github.io/Oficina-Viva/) explica o padrão e os limites da evidência. A [fonte do artigo](docs/index.html) fica em `docs/`. A reunião é um caso de uso experimental. Os testes locais exercitam regras de coordenação e ainda mostram falhas na atribuição de áudio. A confiabilidade ponta a ponta desta prévia ainda não foi demonstrada em uso real.

### Trecho: reservas e acessibilidade

https://github.com/user-attachments/assets/e517042b-0a51-4978-a539-0e229e2fabc7

Neste trecho de 58 segundos, num piloto de reservas para uma biblioteca, Lia (produto) propõe ampliar o serviço mantendo o balcão como rede de apoio. Bia (qualidade) contrapõe uma condição: o fluxo precisa funcionar pelo teclado antes da ampliação. Caio reúne as posições e pede viabilidade a Tom (engenharia), que oferece um teste.

O diário local registra a fala de Lia de 02:32,8 a 02:40,8. Por volta de 02:43,6–02:43,7, registra engenharia em `refletir`, com postura `manter`, e uma resposta de Decisions para qualidade com ação `pedir` por acessibilidade do teclado; o pedido entra na fila antes da fala de Bia. Esses eventos vêm após o fim registrado da fala de Lia: mostram uma avaliação e um pedido, não provam que a avaliação ocorreu durante a fala nem que uma impressão foi revista.

ReCoTurn separa reflexão, coordenação e tomada de vez, permitindo formar e negociar um pedido sem esperar o fim da fala. Na prévia atual, [live.js](previa/sala/live.js#L319-L322) encaminha áudio aos ouvintes; [escuta.js](previa/sala/escuta.js#L118-L145) avalia em marcos sujeitos a limites; e [impressoes.js](previa/sala/impressoes.js#L33-L45) mantém referências para revisão. A dificuldade é manter coerentes áudio, avaliações e fila concorrentes: uma resposta pode envelhecer enquanto chega mais fala, e blocos tardios precisam ser atribuídos corretamente.

O corte vem de uma sessão real com Gemini da versão `0ec58a2`, anterior à prévia deste repositório. O ensaio terminou sem decisão final após Bia, Lia e Tom ficarem indisponíveis. O trace local não confirma recepção remota; o vídeo e os eventos não validam compreensão semântica nem o ciclo ponta a ponta.

## Escolha por onde começar

A prévia tem seu próprio cliente, coordenador Node e motor Python. Para seguir o artigo, comece em [previa/](previa/README.md). Os comandos de Live abaixo executam outra sala, em [live/](live/README.md).

| Para | Entrada | O que acontece |
|---|---|---|
| Reunir pelo Codex com voz do Mac | [Modo Codex](sidecar/README.md) · porta 18764 | A conta ChatGPT do CLI produz texto incremental. O Mac dá voz aos participantes. Não requer chave de API. |
| Abrir a sala Live | [live](live/README.md) · porta 18763 | Produto, Engenharia, Qualidade e Chief of Staff com sessões de voz separadas. |
| Preparar uma pauta ou gravar o palco em MP4 | [protocolo](protocolo/README.md) | Pré-leitura, comentários, respostas, prioridade e ferramentas de captura. |
| Criar uma ferramenta web | [estudio](estudio/README.md) · porta 18743 | Fluxo local com Codex, planejamento, execução e testes de interface. |
| Explorar a prévia experimental | [Sala experimental com Gemini](previa/README.md) | Pauta fictícia e exemplos offline. Voz sem validação nesta prévia. |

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

Os serviços escutam no endereço de loopback. O acesso móvel e o início automático do servidor ficam fora desta distribuição. A página deve permanecer aberta durante a sessão. Os registros da reunião ficam no Mac. O Live envia contexto e áudio ao provedor de voz para inferência. Use somente dados autorizados.

## Verificação

A prévia tem [testes offline próprios](previa/README.md#experimente-uma-conversa-sem-abrir-a-sala), fora de `make check`.

- Cada pull request roda `make check` e os testes offline da prévia no GitHub, sem chaves nem modelos. Os testes que usam as vozes do Mac só rodam no Mac. As quatro falhas conhecidas da prévia aparecem no registro, sem bloquear.
- `make check` testa os contratos, a preparação simulada e o Estúdio. Os testes de navegador exigem as dependências indicadas na [instalação do Estúdio](estudio/README.md).
- `make check-media` acrescenta o navegador e a conversão de mídia com FFmpeg. Não chama modelos.
- [Gravar uma sessão](protocolo/README.md#gravar-uma-sessão-live) inicia chamadas reais. Use uma pasta de captura nova por sessão.

Não versione chaves, bancos locais, arquivos de configuração pessoal, atas, capturas ou transcrições. O repositório contém os fontes e os testes reproduzíveis.
