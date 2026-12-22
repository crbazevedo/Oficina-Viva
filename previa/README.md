# Oficina Viva

**Quando um pedido de fala deixa de fazer sentido?** Enquanto uma pessoa fala, quatro agentes acompanham a conversa. Cada ouvinte pode rever o que pensou. Antes de conceder a vez, a sala confere o que ainda vale.

![Uma impressão pode gerar um pedido. A sala revalida a vez quando a resposta chega. Uma retirada ou intervenção humana impede a concessão.](docs/turno.svg)

**Prévia privada para revisão** · Base experimental `e5b4ddd`, provisória. Cenário fictício. O uso com voz é pago e gravado. Há quatro falhas conhecidas no aceite sintético de áudio.

[Guia ilustrado](docs/index.html) · [Origem e evidências](REVISAO.md) · [Vídeo opcional no macOS](gravador-macos/README.md)

## Experimente uma conversa sem abrir a sala

Na raiz, com Node 24 e Python 3.9+, execute os comandos abaixo. Não precisam de pacotes externos, credenciais, microfone ou rede.

```sh
python3 -I -S -B iniciar.py --conferir
node --test testes/conversa.mjs
python3 -I -S -B testes/pauta.py
```

Procure os três casos de **concessão durante negociação**. A resposta programada é sempre “ceder”. Apenas o primeiro concede a vez. Nos demais, a pessoa interveio ou o pedido foi retirado enquanto a resposta estava em trânsito.

Abra [docs/index.html](docs/index.html) no navegador local para explorar o exemplo. A documentação funciona sem servidor. Para uma futura configuração de Pages, a raiz do site é `docs/`. Nenhum destino foi configurado.

## Siga uma pergunta pelo código

| Pergunta | Onde ler |
| --- | --- |
| Quem sabe o quê no início? | [Pauta da biblioteca](exemplo/pauta.json) → [preparação por papel](contexto_gemini.py) → [instruções](sala/skills/debate-coletivo/SKILL.md) |
| Que fragmento chegou a cada ouvinte? | [Escuta](sala/escuta.js) e [canal](sala/canal.js). O registro local não comprova compreensão remota. |
| Vale pedir a vez? | [Avaliação](motor/ponderar.py) e [registro, revisão e negociação](sala/impressoes.js) |
| Quem tem prioridade? | [Mesa](sala/live.js) e [casos executáveis](testes/conversa.mjs) |
| A consulta pode fechar? | [Conselho](sala/conselho.js) e [consenso](motor/consenso.py) |
| Como conferir o pacote? | [Entrada](iniciar.py) e [inventário](arquivos.sha256) |

O aceite de atribuição de áudio é separado. Veja [os quatro casos](testes/aceite-persistencia.mjs) antes de avaliar uso real. A aprovação dos testes acima cobre regras locais e preparação de contexto.
