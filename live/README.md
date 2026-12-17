# Sala de voz nativa

Inicie com `make live` na raiz e abra [a sala local](http://127.0.0.1:18763/). O serviço usa o helper compilado em `estudio/OficinaChaves`. A chave da API permanece no Chaves do Mac. O navegador recebe a negociação de mídia. Veja [a instalação](../README.md).

## Dois modos

**Prova de escuta** usa dados fictícios e reserva uma fala para cada área para exercitar todos os microfones. O debate é gerado ao vivo. A ordem de cobertura e o tempo são controlados. A simulação não produz uma decisão oficial.

**Reunião Live** exige uma pauta própria. Prepare as leituras e os comentários conforme [o protocolo](../protocolo/README.md). Revise localmente e copie o documento validado para a entrada da sala.

~~~sh
cp preparo-local/exemplo/pauta.json live/proxima.json
~~~

Recarregue a página. O serviço verifica a fase, as quatro confirmações e as citações da pauta. O servidor registra qual contexto inicial foi entregue em cada conexão. A preparação pode usar o Codex. As contribuições faladas na sala nativa dependem somente da sessão Live de cada papel. Os controles da sala de texto são separados. Uma pauta por vez. Remova a entrada após o uso para não reabrir a mesma pauta.

A reunião usa Produto como responsável pela abertura. Todas as áreas recebem o som, inclusive fora da fila. As intenções de falar são revistas entre turnos. O Chief produz sínteses, escolhe entre prosseguir, intervir e fechar, e encerra com a ação de acompanhamento. A sala limita o tempo e o número de turnos. O botão de voz do titular só abre o microfone após um gesto e usa a próxima janela de fala. Aguarde a indicação de que recebeu a palavra. Ao soltar, a trilha é encerrada. O botão de parada interrompe a sessão.

## O que a conferência verifica

1. Quatro sessões WebRTC separadas do modelo `gpt-realtime-2.1`. Cada uma recebe um papel, uma voz e o pré-read. Sem detecção automática de turno ou transcrição da entrada habilitada pela aplicação.
2. As quatro sessões recebem a mesma pergunta de controle sem som. O código e o vencedor devem vir vazios, e as durações e a diferença devem ser zero.
3. O Mac sorteia duas palavras, dois valores e uma correção que inverte a opção vencedora. A voz local Luciana produz somente o estímulo. A página envia o áudio, sem enunciado escrito e sem gabarito. Cada sessão responde em privado, antes da liberação do resultado. O servidor exige o código, os dois tempos corrigidos, a opção mais curta e a diferença, sem tolerância numérica. Em caso de erro, nenhum debate é iniciado. O teste é removido do áudio de entrada da conversa antes da abertura.
4. O comando de voz permite somente modalidade de áudio, limite, escolha de ferramenta desativada e número do turno. Comandos auxiliares têm formato fixo. O único conteúdo de ferramenta devolvido à sessão é um estado de coordenação. O aplicativo não reinsere legendas no modelo. Os agentes ouvem os outros pelo próprio áudio. Uma contribuição começa a ser gerada com a concessão da palavra. A reavaliação da fila ocorre depois de cada intervenção.
5. O registro liga a autorização, o evento enviado, o identificador de resposta, a transcrição de saída do provedor, o sinal captado, os bytes de transporte e o item de áudio aceito por cada destinatário. Na ausência de resposta válida ou som, a execução é interrompida ou marcada inconclusiva. Não há substituição por locução.

O teste mede comportamento observável. O contador de tokens de áudio pode aparecer zerado no desafio. O sinal e os bytes mostram transporte, não compreensão. A resposta a uma informação fora da pauta dá evidência de uso semântico naquele teste. A conferência não prova o raciocínio interno, a qualidade da abertura ou que todos entenderam cada fala. O registro depende da aplicação local e não possui atestação independente.

## Evidência e reprodução

A sala exibe o último registro e seu relatório. Cada execução salva dados em `live/registros/<id>/`. A pasta inclui contexto, estímulo, respostas, eventos e áudio WebM. Em caso de sucesso técnico também contém a ata e o backlog. O campo de modo distingue um ensaio de uma reunião. A tarefa é consultiva e não envia mensagens, não agenda reuniões e não aplica decisões.

Para rever uma execução concluída, abra `/relatorio/<id>` no servidor local. Para conferir os eventos e testar adulterações em memória, execute na raiz com um identificador real.

~~~sh
python3 -B live/teste_revisao.py --registro live/registros/ID
~~~

Ao alterar os esquemas em `canal.js`, reveja o contrato, os testes e as assinaturas em `revisao.py` em conjunto. Preserve as versões usadas para conferir registros anteriores. Para uma gravação MP4 do palco, use [a captura do protocolo](../protocolo/README.md#gravar-uma-sessão-live).
