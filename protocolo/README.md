# Pré-leitura, rito e registro

Execute a partir da raiz com Python 3.9 ou superior em POSIX com dados de fuso horário. O teste usa um modelo local simulado. Verifica leitura, comentários, respostas, confirmação dos quatro participantes, agenda e recusa de leitura pendente.

```sh
python3 -B -m protocolo.teste
```

Para preparar uma pauta própria, crie uma pasta exclusiva em `preparo-local/` com `entrada.json`. O exemplo abaixo contém um único horário ilustrativo. Substitua o conteúdo e use horários futuros com fuso explícito. A revisão deve ser um inteiro positivo. Cada seção precisa de texto suficiente para citação literal de 20 a 200 caracteres.

```json
{
  "id": "pauta-exemplo",
  "missao": "exemplo",
  "titulo": "Avaliar a navegação",
  "revisao": 1,
  "slots": ["2035-05-04T10:00:00-03:00"],
  "fontes": {},
  "secoes": [
    {"id": "meta", "titulo": "Objetivo", "texto": "Comparar duas opções de navegação em uma página fictícia."}
  ]
}
```

As próximas etapas requerem Codex CLI autenticado. Enviam a pauta ao modelo e usam a cota da conta.

```sh
python3 -B -m protocolo.worker --tick preparo-local/exemplo
python3 -B -m protocolo.agenda preparo-local/exemplo
```

O primeiro comando prepara a pauta com uma reserva local, comentários e réplicas. Persiste a evolução em SQLite e em `preparo.json`. Confira a fase e eventuais erros. Uma execução adicional de `--tick` pode retomar uma tarefa incompleta dentro do orçamento de 24 chamadas por pasta. O segundo comando requer fase pronta e quatro leituras, fixa `pauta.json` e gera `inicial.json` com a priorização. Cada nova pauta confirmada precisa de uma nova pasta. Não há envio de convite, serviço permanente ou abertura automática da reunião.

Os módulos mesa, atores, secretaria e rastros preservam a implementação de referência do conselho consultivo em texto. São uma biblioteca separada da [sala Live](../live/). A preparação acima não habilita sozinha uma reunião na sala.

## Gravar uma sessão Live

Requer Node e Playwright como descrito no [Estúdio](../estudio/README.md), Chrome e FFmpeg com libopus, H.264 e AAC no PATH. Para testar o conversor sem rede nem chamada de voz, execute `python3 -B protocolo/registro/testar.py`.

O comando de captura **inicia uma sessão paga e grava a aba**. Use apenas com autorização. A sala local precisa estar em execução no mesmo checkout. Substitua a porta pelo valor mostrado pela sala. Use uma pasta de captura nova e mantenha os registros fora do Git.

```sh
node protocolo/registro/gravar.cjs --url http://127.0.0.1:18763/ --modo prova --saida captura-ensaio
python3 -B protocolo/registro/montar.py captura-ensaio ensaio.mp4 --provas captura-ensaio/verificacao
```

Use `--modo reuniao` somente para uma reunião autorizada e habilitada. O padrão abre o Chrome em segundo plano com saída de som silenciada. Acrescente `--visivel` para ver a aba. O capturador clica uma vez no botão do modo escolhido e observa as marcas de início e fim. Não ativa o microfone. Ele salva quadros JPEG com os tempos observados, aguarda a confirmação do envio local e exige que o identificador do áudio gravado corresponda ao da sessão. Em falha, preserve os dados e confira a sala antes de uma nova tentativa. O conversor compara os tempos e decodifica o arquivo final. A integridade da mídia não comprova a compreensão pelos agentes.

Para disponibilizar uma cópia local verificada na sala, execute na raiz e recarregue a página da Oficina. O comando confere os hashes do áudio, do índice de quadros, dos metadados e do vídeo. Um vídeo já vinculado fica preservado.

~~~sh
python3 -B protocolo/registro/vincular.py captura-ensaio ensaio.mp4 captura-ensaio/verificacao
~~~
