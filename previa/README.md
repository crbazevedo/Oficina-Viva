# Oficina Viva

**Quando um pedido de fala deixa de fazer sentido?** No [artigo sobre ReCoTurn](https://crbazevedo.github.io/Oficina-Viva/), Bia quer perguntar sobre o acesso por teclado. Enquanto ela prepara a pergunta, Lia pode esclarecer o ponto. Esta sala experimental com Gemini explora como rever uma intenção a tempo de deixar Lia continuar.

![Uma impressão pode gerar um pedido. A sala revalida a vez quando a resposta chega. Uma retirada ou intervenção humana impede a concessão.](docs/turno.svg)

**Prévia privada para revisão** · Base experimental `e5b4ddd`, provisória. Cenário fictício. O uso com voz é pago e gravado. Há quatro falhas conhecidas no aceite sintético de áudio.

[Guia ilustrado](docs/index.html) · [Origem e evidências](REVISAO.md) · [Vídeo opcional no macOS](gravador-macos/README.md)

## Experimente uma conversa sem abrir a sala

A partir da raiz do repositório, com Node 24 ou superior e Python 3.9+, execute os comandos abaixo. Não precisam de pacotes externos, credenciais, microfone ou rede.

```sh
cd previa
python3 -I -S -B iniciar.py --conferir
node --test testes/conversa.mjs
python3 -I -S -B testes/pauta.py
```

Procure os três casos de **concessão durante negociação**. A resposta programada é sempre “ceder”. Apenas o primeiro concede a vez. Nos demais, a pessoa interveio ou o pedido foi retirado enquanto a resposta estava em trânsito.

O [guia local](docs/index.html) abre sem servidor. A [fonte do artigo do GitHub Pages](../docs/index.html) fica em `docs/` na raiz do repositório.

## ReCoTurn passo a passo

A entrada de voz [iniciar.py](iniciar.py) chama [pessoal.mjs](pessoal.mjs), que carrega a pauta fictícia da biblioteca. O [servidor local](local.mjs) entrega o [cliente da sala](sala/cliente-real.js). O navegador controla o som. O [coordenador Node](sessao.mjs) encaminha consultas ao [motor Python](motor/mesa.py) e dá acesso aos modelos pelo [provedor](provedor.mjs). A sala da pasta [live/](../live/README.md) tem outra implementação.

**Reflect · ouvir e rever.** Durante a fala, [Gemini Live recebe áudio](sala/gemini.js#L166-L199). Em paralelo, cada ouvinte pode analisar o áudio acumulado até aquele momento com Flash-Lite. A [escuta](sala/escuta.js#L118-L150) mantém uma tarefa por ouvinte.

```js
const trilhas=ouvintes.map(c=>({c,fragmento:0,marco:0,pendente:null}))
```

[Tempo, carga e análises pendentes](sala/escuta.js#L190-L201) limitam as leituras. Uma fala pode terminar antes do primeiro marco de 3,1 segundos. O [motor](motor/ponderar.py) usa Decisions para avaliar a atitude. Uma [revisão sobre o mesmo ponto](sala/impressoes.js#L73-L95) pode retirar um pedido sem cancelar os demais.

**Coordinate · negociar a vez.** O motor consulta Decisions em nome do orador e [confere se a versão continua válida](motor/mesa.py#L140-L169). Ao receber a resposta, o [navegador](sala/impressoes.js#L113-L133) também compara a última leitura com a que iniciou a negociação. Estas são duas das condições para aceitar a resposta.

```js
ultimo()===leitura&&e.item===leitura?.item
```

O prazo de 800 ms cobre apenas a negociação. Um novo fragmento registrado pode invalidar a resposta mesmo que apenas repita a informação anterior.

**Turn · passar a palavra.** Para interromper, a sala ainda [verifica a pausa, a prioridade humana e novas leituras](sala/impressoes.js#L143-L162). Na [escolha do próximo participante](sala/conselho.js#L768-L776), a [revisão final](sala/impressoes.js#L172-L193) pode descartar a candidatura. O agente pode desistir sem mudar seu voto.

## Siga uma pergunta pelo código

| Pergunta | Onde ler |
| --- | --- |
| Quem sabe o quê no início? | [Pauta da biblioteca](exemplo/pauta.json) → [preparação por papel](contexto_gemini.py) → [instruções](sala/skills/debate-coletivo/SKILL.md) |
| Que fragmento chegou a cada ouvinte? | [Escuta](sala/escuta.js) e [canal](sala/canal.js). O registro local não comprova compreensão remota. |
| Vale pedir a vez? | [Avaliação](motor/ponderar.py) e [registro, revisão e negociação](sala/impressoes.js) |
| Quem tem prioridade? | [Mesa](sala/live.js) e [casos executáveis](testes/conversa.mjs) |
| A consulta pode fechar? | [Conselho](sala/conselho.js) e [consenso](motor/consenso.py) |
| Como conferir o pacote? | [Entrada](iniciar.py) e [inventário](arquivos.sha256) |

## Uma sessão de voz por fala (opcional)

Por padrão, cada agente usa a mesma conexão de voz durante toda a reunião. A opção **Uma sessão de voz por fala**, desligada por padrão na tela de entrada, encerra a conexão depois de cada fala ou corte e abre outra para escutar a sala. O que chegar atrasado da anterior é descartado pela origem, sem depender de tempo ou conteúdo.

- Três das quatro falhas sintéticas deixam de ocorrer. Um bloco repetido dentro da mesma conexão ainda toca duas vezes.
- A nova sessão recebe a pré-leitura e o histórico em texto. O som ouvido antes da última fala ou corte do agente não é reenviado.
- Se a reabertura passar de cinco segundos ou falhar, o agente sai da reunião, como em outras quedas de voz.
- São mais conexões por reunião. Custo, demora e efeito na conversa não foram medidos com voz real.

## O que os testes demonstram

Em [conversa.mjs](testes/conversa.mjs#L38-L63), o teste fornece a atitude de Bia e a resposta à negociação. Ele verifica a retirada do pedido. Saber se um modelo percebeu a correção pelo áudio exigiria comparar falas com e sem correção sob o mesmo atraso.

Ainda em `previa/`, execute `node --test testes/aceite-persistencia.mjs` para reproduzir as [quatro falhas sintéticas](testes/aceite-persistencia.mjs). Depois de uma nova concessão, um bloco de áudio ou sinal de término anterior pode ser atribuído à fala seguinte. O registro de envio local não comprova recepção nem compreensão remota. O teste [sessao-isolada.mjs](testes/sessao-isolada.mjs) repete os casos com a opção ligada. Esses testes não validam uma reunião de ponta a ponta nem a eficácia geral do padrão.
