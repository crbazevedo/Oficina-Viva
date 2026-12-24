# Conselho por Codex

As quatro pessoas da sala são papéis distintos. O Codex da sessão ChatGPT recebe pedidos de texto em paralelo e o Mac sintetiza as vozes. O coletor de áudio e o palco funcionam no Mac. O conteúdo do pré-read e os recortes de contexto são processados pelo serviço Codex. Este modo utiliza a franquia do Codex. O cliente recusa login por chave e não chama Realtime, Decisions API nem TTS de rede.

## Gravar no Mac

Requer Codex CLI com app-server compatível, login ChatGPT, Python 3.9+, Node 22+, Playwright, Chrome, FFmpeg no PATH e as quatro vozes pt_BR indicadas em voz.py. Use somente pautas autorizadas para o Codex. A pasta de saída deve ser nova, privada e externa ao repositório.

Crie um arquivo de missão JSON em UTF-8. Os valores abaixo descrevem os campos e devem ser substituídos pela pauta real.

~~~json
{
  "titulo": "Nome da missão",
  "contexto": "Um parágrafo curto.",
  "objetivo": "A escolha, o dono e os limites de autoridade.",
  "dados": ["Uma observação verificável do projeto, com contexto suficiente para citar.", "O que ainda falta verificar."]
}
~~~

A partir da raiz, confira o login e rode uma sessão.

~~~sh
codex login status
umask 077
make conselho-codex MISSAO="$HOME/Documents/missao.json" SAIDA="$HOME/Documents/conselho-$(date +%Y%m%d-%H%M%S)"
~~~

O comando inicia os modelos. Abra [o palco no Mac](http://127.0.0.1:18764/) assim que aparecer o endereço e use **Ouvir**. O servidor é local e existe durante a sessão. O gravador inicia uma única reunião e usa o mesmo relógio dos ouvintes. O início não depende do navegador do observador. Há um MP4 em sala/Conselho.mp4, um gráfico das pausas em sala/Fluidez.html e arquivos para a ata e o backlog. A interface do modo Codex é de observação. A fala do CEO pelo microfone permanece no modo Live.

Para separar a preparação do início da sala, execute os componentes individualmente. Use uma nova pasta de saída para cada etapa.

~~~sh
python3 -B sidecar/sessao.py "$MISSAO" "$SAIDA/preparo"
python3 -B sidecar/conselho.py "$SAIDA/preparo/pauta.json" "$SAIDA/sala" --gravar
python3 -B sidecar/medir.py "$SAIDA/sala"
~~~

## Limites de informação

- Cada inferência começa numa conversa efêmera sem ferramentas nem memória compartilhada. O controlador mantém a posição de cada participante. O pré-read, os comentários e as respostas são públicos para o conselho.
- As falas chegam como texto incremental. Ao receber a primeira unidade de voz completa, o agente pode iniciar a síntese privada. O coordenador só publica o WAV após validar a resposta completa e conceder o canal. Uma intenção não dá acesso ao áudio.
- Os participantes recebem texto do autor depois da reprodução de cada trecho no relógio comum. Não há reconhecimento de fala, interpretação de prosódia ou confirmação do instante ouvido por cada aparelho. Uma unidade longa atrasa a oportunidade de reação. O navegador pode receber a faixa atual no início de sua reprodução. Os modelos não têm acesso a essa rota.
- As chamadas de escuta são motivadas por trechos concluídos. O agente pode preparar, pedir, esperar, desistir ou solicitar uma pausa. O titular escolhe como responder. A transição acontece no limite entre unidades de voz. Uma concessão depois da última frase não constitui corte.
- O facilitador propõe uma consulta. Só o acordo explícito das três áreas com a mesma proposta e a conferência da fila permitem a síntese final. A reunião é consultiva. A tarefa de acompanhamento fica no registro local.
- Os eventos no palco são SSE. Os arquivos de auditoria são privados e contêm dados da reunião, inclusive rascunhos de fala que não foram emitidos. O histórico de vídeo preserva as pausas. Apenas o quadro do sumário ganha tempo de leitura após a gravação.

**Testes offline.** Rode `make check` e `make check-media`. Para remontar uma captura sem abrir o Codex, use `node sidecar/gravar.cjs --montar --saida "$SAIDA/sala"` somente se o MP4 estiver ausente.

## Conferir a gravação

O comando principal acrescenta um relatório de causalidade e uma ata com vídeo. Para gerar os dois arquivos de novo localmente, mantenha o código da gravação, o pré-read, os eventos, as respostas e a trilha da mesma sessão.

~~~sh
python3 -B sidecar/auditar.py "$SAIDA/sala" --pauta "$SAIDA/preparo/pauta.json"
python3 -B sidecar/ata.py "$SAIDA/sala"
~~~

A auditoria confere a origem dos comandos e horários do servidor. Não prova a interpretação de cada participante. Não confunda quantidade de mãos levantadas com intervenções que alteraram decisões. Uma mudança exige comparar o teor da proposta, o que foi dito e a resposta ou votação posterior.

O medir.py acrescenta ao gráfico das pausas a participação de cada pessoa, inclusive de quem não falou, e as interrupções audíveis com a proposta lida antes e depois. A comparação é textual e mostra apenas a ordem dos fatos. Uma mudança depois de uma interrupção não prova que ela foi a causa. O que falta em registros antigos aparece como `não registrado`.

## Regras da versão 2

- Ao ficar sem candidatos, o facilitador prepara uma reserva em paralelo às últimas escutas. A primeira candidatura válida ganha prioridade. Se todos preferirem ouvir, a reserva ainda precisa corresponder ao mesmo turno e ao mesmo conjunto de trechos públicos.
- Em falas longas, a pontuação permite publicar orações separadas. A recomendação que vai a voto continua inteira. Se o texto votado se repete depois de uma objeção, o autor precisa confirmar que aceita a redação inalterada e justificar a retirada. Um voto sem essa confirmação fica pendente. Esse controle detecta repetição textual, sem garantir equivalência semântica.
- Se a codificação JSON original diferir da versão compacta, o registro privado guarda o texto original para conferir o hash. A ata mostra a objeção e as duas leituras quando a proposta se repete. A auditoria também aceita o formato anterior com as limitações indicadas no relatório.
