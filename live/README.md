# Sala de voz nativa

Inicie com `make live` na raiz e abra [a sala local](http://127.0.0.1:18763/). O serviço usa o helper compilado em `estudio/OficinaChaves`. A chave da API permanece no Chaves do Mac. O navegador recebe a negociação de mídia. Veja [a instalação](../README.md).

## Dois modos

**Prova de escuta** usa dados fictícios e reserva uma fala para cada área para exercitar todos os microfones. O debate é gerado ao vivo. A ordem de cobertura e o tempo são controlados. A simulação não produz uma decisão oficial.

**Reunião Live** exige uma pauta própria. Prepare as leituras e os comentários conforme [o protocolo](../protocolo/README.md). Revise localmente e copie o documento validado para a entrada da sala.

~~~sh
cp preparo-local/exemplo/pauta.json live/proxima.json
~~~

Recarregue a página. O serviço verifica a fase, as quatro confirmações e as citações da pauta. O servidor registra qual contexto inicial foi entregue em cada conexão. A preparação pode usar o Codex. As contribuições faladas na sala nativa dependem somente da sessão Live de cada papel. Os controles da sala de texto são separados. Uma pauta por vez. Remova a entrada após o uso para não reabrir a mesma pauta.

A reunião usa Produto como responsável pela abertura. Todas as áreas recebem o som, inclusive fora da fila. As intenções de falar são revistas entre turnos. O Chief produz sínteses, pode consultar o grupo e só recebe o fecho depois da confirmação de consenso. A sala limita o tempo e o número de turnos. O botão de voz do titular só abre o microfone após um gesto e usa a próxima janela de fala. Aguarde a indicação de que recebeu a palavra. Ao soltar, a trilha é encerrada. O botão de parada interrompe a sessão.

## Esclarecimentos na reunião

O ensaio é opcional e usa sessões próprias. Na reunião, cada sessão recebe áudio e pode pedir a palavra para esclarecer uma dúvida ou corrigir um ponto. O pedido indica a quem perguntar. O facilitador reserva a sequência para a pergunta, a explicação do colega e a devolução de quem perguntou. Os demais continuam ouvindo e podem rever suas intenções. A pessoa que perguntou avalia se a resposta foi suficiente. Se faltar confirmação, a pendência segue para o Chief e o conselho pode continuar.

A sala reserva tempo para o fecho. Há no máximo duas trocas completas de pergunta, explicação e confirmação quando existe tempo hábil. Dúvidas ainda abertas ao final vão para o backlog. Perda de mídia, desconexão e falha de gravação continuam sendo incidentes técnicos. O arquivo local preserva o que foi possível receber. Confira a ata e o som antes de usar a recomendação.

Opcionalmente inclua no documento da pauta um campo `informe` com um único par de papel e material factual. Somente aquela sessão recebe o anexo no contexto. Os demais podem perguntar ou ouvir o informe. A separação vale para a entrada dos modelos. O operador do Mac pode ler o arquivo original.

## O que a conferência verifica

1. Quatro sessões WebRTC separadas do modelo `gpt-realtime-2.1`. Cada uma recebe um papel, uma voz e o pré-read. Sem detecção automática de turno ou transcrição da entrada habilitada pela aplicação.
2. Somente no ensaio, as quatro sessões recebem a mesma pergunta de controle sem som. O código e o vencedor devem vir vazios, e as durações e a diferença devem ser zero.
3. Somente no ensaio, o Mac sorteia duas palavras, dois valores e uma correção que inverte a opção vencedora. A voz local Luciana produz somente o estímulo. Se a leitura passar de 12 segundos, o Mac relê o enunciado inteiro um pouco mais rápido, sem cortar o áudio. A página envia o áudio, sem enunciado escrito e sem gabarito. Cada sessão responde em privado, antes da liberação do resultado. O servidor exige o código, os dois tempos corrigidos, a opção mais curta e a diferença, sem tolerância numérica. Um erro encerra o ensaio. O teste é removido do áudio de entrada da conversa antes da abertura.
4. O comando de voz permite somente modalidade de áudio, limite, escolha de ferramenta desativada e número do turno. Comandos auxiliares têm formato fixo. Os controles da reunião indicam estado, papéis, fila, ordem e tempo. O Chief também recebe um placar com o resultado da consulta. Os agentes recebem o áudio dos colegas. Na reunião com reflexão concorrente, a ferramenta silenciosa pode incluir a legenda nativa já gerada pelo orador enquanto o áudio termina de tocar. Uma contribuição começa a ser gerada com a concessão da palavra. A reavaliação da fila ocorre depois de cada intervenção.
5. O registro liga a autorização, o evento enviado, o identificador de resposta, a transcrição de saída do provedor, o sinal captado, os bytes de transporte e o item de áudio aceito por cada destinatário. Na ausência de resposta válida ou som, a execução é interrompida ou marcada inconclusiva. Não há substituição por locução.

O teste mede comportamento observável. O contador de tokens de áudio pode aparecer zerado no desafio. O sinal e os bytes mostram transporte, não compreensão. A resposta a uma informação fora da pauta dá evidência de uso semântico naquele teste. A conferência não prova o raciocínio interno, a qualidade da abertura ou que todos entenderam cada fala. O registro depende da aplicação local e não possui atestação independente.

## Evidência e reprodução

A sala exibe o último registro e seu relatório. Cada execução salva dados em `live/registros/<id>/`. A pasta inclui contexto, respostas, eventos e áudio WebM. A reunião preserva também ata e backlog, mesmo quando incompleta. Apenas o ensaio inclui estímulo de teste. O campo de modo distingue um ensaio de uma reunião. A tarefa é consultiva e não envia mensagens, não agenda reuniões e não aplica decisões.

Para rever uma execução concluída, abra `/relatorio/<id>` no servidor local. Para conferir os eventos de um ensaio e testar adulterações em memória, execute na raiz com um identificador real.

~~~sh
python3 -B live/teste_revisao.py --registro live/registros/ID
~~~

Na reunião, `registro.py` confere as sessões, os comandos, os recibos, a origem das respostas e as referências de cada esclarecimento. Leia `conferencia.json` para ver divergências. Ao alterar os esquemas em `canal.js`, reveja o contrato, os testes e as assinaturas em `revisao.py` e `registro.py` em conjunto. Preserve as versões usadas para conferir registros anteriores. Para uma gravação MP4 do palco, use [a captura do protocolo](../protocolo/README.md#gravar-uma-sessão-live).

## Deliberação e consenso

Cada participante recebe a [habilidade de debate](skills/debate-coletivo/SKILL.md) e o mandato da sua área. A sala distribui o áudio ao vivo. Após a fala, cada ouvinte reavalia a mão, o argumento e sua contribuição. O estado de reconsideração significa uma avaliação em curso. O tempo individual e a participação usam o intervalo de reprodução da voz.

Na reunião, a ferramenta silenciosa apresenta uma intenção e um conteúdo curto. O serviço local consulta Decisions para avaliar a ação e o impacto em paralelo com as demais áreas. A entrada contém o objetivo, o papel, a transcrição de saída mais recente, referências e a hipótese do próprio participante. O pedido de voz continua sem texto para leitura. Consulte os recibos em `registros/<id>/decisions.jsonl`. A política local protege correções, revisões e objeções materiais e permite refinar uma vez. Um parecer incerto preserva a escolha do agente. A ação efetiva aparece em `revisao`.

A integração usa o ambiente já instalado em `private/decisions-runtime` e o provedor de `local/praxis-bootstrap` ao lado da pasta do repositório. Esses componentes privados ficam fora do repositório. Sem eles ou em caso de falha, o registro indica `fallback` e a hipótese Live continua disponível. Uma reunião sem chamadas efetivas não recebe a confirmação de Decisions. As chamadas de voz e Decisions usam API cobrada. A pauta permite reduzir o limite de consultas de Decisions com `limite_avaliacoes`.

Produto abre. Um pedido de correção tem prioridade. O Chief pode interromper a discussão para consultar, sem dar a decisão por tomada. A sala identifica o pedido de acordo na transcrição em português. Perguntas de trabalho não devem votar. Uma nova intervenção invalida a consulta anterior. As três áreas devem ter recebido a pergunta e votado a favor da mesma proposta, com a fila livre, sem objeção material, pendências ou intervenção do titular. O Chief não vota. Se o grupo não convergir, o impedimento vai ao backlog com a fila preservada. Em caso de falha técnica a sessão permanece incompleta.

Confira a fala, o resumo e o registro antes de adotar uma recomendação. A detecção de perguntas é heurística. Uma referência pode estar errada. A concessão de fecho é controlada pelo programa, mas palavras fora de hora podem escapar no áudio gerado ao vivo. A conferência local verifica alguns desses desvios depois da sessão.

A gravação local do palco usa `?palco=1`. O capturador também salva o diário incremental em `eventos.jsonl`. O comando de [vinculação do MP4](../protocolo/README.md#gravar-uma-sessão-live) disponibiliza o filme conferido no último registro da sala.

## Escuta concorrente · protocolo 6

O áudio de cada turno passa por um único nó Web Audio. Dele saem a gravação, a reprodução local e o sinal de entrada dos ouvintes, sem eco para o orador. Cada participante mantém sua sessão WebRTC e seu contexto. A intervenção do titular também passa pelo canal comum. A avaliação antecipada acompanha intervenções de agentes e do titular. O encerramento recebe apenas a entrega final de áudio.

A partir de 4,4, 12,2, 24,2 e 38,2 segundos, se a fala continuar e a avaliação anterior do ouvinte tiver terminado, a sala confirma o fragmento de áudio na sessão dele. Cada ouvinte avança no seu tempo. Cada um pode fazer uma leitura inicial com a ferramenta silenciosa `acompanhar`. O microfone virtual continua recebendo o restante. A sessão do orador não recebe avaliações dos ouvintes durante sua fala. A legenda de saída não entra no pedido antecipado. Se uma busca ultrapassar o fim da reprodução, a última parte do texto já pronunciado pode atualizar a avaliação da busca em Decisions.

O agente especifica a pergunta, a condição para intervir, a fonte preferida e quanto aceita esperar. A API escolhe ação, fonte e prazo em uma chamada. Os limites são 1,5, 4 ou 8 segundos, recortados ao prazo exato do agente quando menor. Uma expressão numérica válida pode constituir a pergunta. A pesquisa só começa com uma permissão de uso único da mesma sala, área e turno. Os tempos de inferência, transporte e avaliação são adicionais ao orçamento da tarefa. A intenção durante a fala é provisória. A sessão ouve o restante antes de avaliar a mão ou votar.

| Fonte | Escopo |
|---|---|
| Documento | Seções do pré-read e comentários. |
| Dados | Campo opcional `dados` da pauta compartilhada ou trechos numéricos. Até quatro expressões aritméticas do agente, sem executar código. |
| Web | Busca local em referências públicas de computação paralela cadastradas em `pesquisa.PAGINAS`. O servidor obtém as páginas por HTTPS sem transmitir o termo da consulta. Não há navegação livre. |

O servidor mantém os resultados incrementais da tarefa em memória. A operação de leitura entrega o que já chegou ou aguarda até meio segundo pelo próximo item. Decisions pode encurtar a espera, usar o parcial ou cancelar. A tarefa recusa publicação após o prazo ou cancelamento. Os achados aproveitados retornam à sessão como dados de ferramenta com referência. Uma proposta de fala vem do próprio agente. As posturas de baixa confiança não iniciam novas pesquisas. Parar uma tarefa ou consultar resultados já presentes no material comum é uma ação de leitura local. As ferramentas não autorizam outras operações.

Os eventos `fragmento`, `paralela`, `pesquisa`, `evidencia` e `recebido` separam transporte, decisão, execução e entrega. Para confirmar sobreposição, compare início e fim das requisições com a janela de áudio e confira os recibos de cada sessão nos diários locais. Uma resposta depois do fim da fala não conta como avaliação concluída durante a voz. A atividade antecipada é amostrada em até quatro janelas por ouvinte e fala, com reserva de chamadas para os votos. Se Decisions indicar espera e restarem pelo menos 2,4 segundos, uma dessas janelas pode ser usada para reouvir durante a pesquisa. O pedido reaproveita a tarefa e só pode encurtar o prazo. O tempo de inferência pode exceder o tempo da busca. O teste de escuta original continua isolado.

## Memória e atribuição na sala

O protocolo 7 confere cada entrega com a edição do documento e o autor da tarefa. A sessão recebe o comentário de origem, as próprias respostas e a pré-leitura compartilhada. O Chief recebe a pauta e a prioridade da facilitação. O servidor vincula cada avaliação à leitura inicial e ao parecer válido anterior do mesmo participante. Só uma manifestação explícita atualiza a posição. Os eventos de convicção descrevem declarações do agente. Uma mudança de intenção de falar, por si só, não demonstra mudança de opinião.

A origem de áudio vem do turno e do canal. A regra de atribuição retém interpretações com uma atribuição explícita incompatível, conserva o original no diário e separa referências a argumentos anteriores. O filtro cobre construções conhecidas em português. Uma revisão humana continua necessária para avaliar paráfrases e o sentido de uma referência.

O campo opcional `contexto_visual` resume a escolha para Carlos na interface. Na ausência desse campo, aparece a pergunta do Chief. A sala salva o enunciado e os horários das leituras em `cartao.json`. Ao tocar nos contadores, é possível conferir a edição, os recibos e os volumes por tipo de avaliação ou fonte de consulta. Uma resposta de Decisions exige identificador e recibo únicos. Buscas contam ao receber a identificação da tarefa. Avançar e voltar no áudio recalcula o painel até o instante exibido.

Na revisão 8 do protocolo, as ferramentas apresentam as ações de renovar, retirar ou reformular um pedido somente a quem tem a mão levantada. Os demais podem pedir fala ou continuar ouvindo, inclusive se mantiverem a opinião. A sala confere os campos de cada pedido contra a fila registrada. Uma saída silenciosa truncada por limite de tokens dá mais margem à próxima avaliação naquele canal. Isso não dispara outra chamada. Registros anteriores usam seus contratos originais.

## Escuta, passagem da palavra e voto no protocolo 9

A sala entrega a cada sessão a cultura, o papel, as leituras comuns e o histórico da própria área. A saída audível nasce em uma chamada nativa de voz da mesma sessão. A ferramenta silenciosa pode formular uma ideia ou uma síntese antes de falar. O controlador devolve a ação efetiva, a etapa e o argumento de referência em `orientacao`. O comando de áudio contém apenas a modalidade, a restrição de ferramentas, o limite e o número do turno.

Durante o debate, os outros canais recebem áudio do mesmo barramento. A partir de 2,6 s e novamente aos 18,2 s, se houver voz, cada canal disponível pode analisar o que ouviu. Os deltas dos argumentos de ferramenta chegam pelo canal WebRTC. Só os campos públicos completos de intenção, ponto e trecho viram eventos `parcial`. Uma nova janela invalida a anterior. As chamadas a Decisions têm recibos separados das buscas. O voto espera a pergunta inteira.

Ao terminar a fala, a primeira mão ou um pedido provisório com ponto concreto pode receber prioridade. A avaliação rápida usa o argumento atual, a intenção, o papel, a posição anterior e a última transcrição. Uma resposta em até 1,1 s pode confirmar ou retirar a mão, com verificações de turno e de autoria. Em caso de incerteza o canal volta à avaliação comum. Um recibo tardio é arquivado sem mudar a fila. A confirmação de entrega de mídia continua obrigatória antes da próxima voz. A janela não é garantia de tempo de resposta. A via rápida tem intervalo de uma fala, preserva a palavra do CEO e não concede votos.

O Chief consulta o grupo em voz alta. A sala reconhece perguntas explícitas, inclusive com “todo mundo concorda”. Cada área vota independentemente do pedido de fala. Se uma operação de voto falha, a segunda solicitação também pede voto. Uma ressalva ou pedido material reabre a discussão. Um novo escrutínio tem três votos próprios. O fecho exige fila vazia, ausência de bloqueios e unanimidade no mesmo turno. Ao suspender a sessão, a sala descarta o pedido de reformulação da pergunta.

`node --test live/teste_pressao.mjs` exercita a concorrência com deltas e atrasos simulados, sem credenciais ou chamadas de modelo. Use os eventos reais para verificar quais caminhos ocorreram em cada gravação.

No protocolo 9, em abertura, informe ou debate, uma contribuição pronta dá aos outros ouvintes mais 900 ms de margem antes de adiar uma reflexão ainda em curso, sem inferir desistência. O adiamento só alcança quem estava sem mão, sem pendência e sem pedido parcial. A operação precisa confirmar o cancelamento ou voltar normalmente. O ouvinte conserva o áudio e pode reavaliar no próximo turno. Se a reflexão daquele ouvinte falhar, fica inconclusiva, sem repetição imediata. Votos, correções, mediação e pedidos já manifestados ficam fora desse corte. Uma negativa de disponibilidade em `preparar` nunca libera o microfone.

## Protocolo 10 · uma voz e uma revisão em paralelo

A pré-leitura versionada ativa este fluxo. Há uma sessão Realtime por autor. A mesma sessão mantém a voz disponível e permite pedir uma [resposta fora da conversa](https://developers.openai.com/api/docs/guides/realtime-conversations/) com saída de ferramenta silenciosa. A cópia aqui é um recorte do contexto da conversa para uma operação independente. O sistema não clona pesos, estado oculto ou identidade de voto.

1. Enquanto alguém fala, os ouvintes continuam recebendo som e avaliando trechos. Na passagem rápida, a Decisions API examina a intenção parcial frente à fala concluída. Uma concessão confirmada carrega também o ponto e o trecho provisórios do próprio agente. A janela da passagem é de 1,1 s. A coleta de um fragmento de áudio ainda pode ser interrompida para consolidar a escuta final.
2. Quando uma área tem uma contribuição pronta, uma operação silenciosa de reflexão de outra área sem pedido, objeção ou obrigação imediata pode continuar depois de 900 ms em segundo plano. O canal ainda recebe áudio. Seu resultado fica no histórico do próprio autor. Uma intenção antiga não vale como voto ou pedido diante de uma fala nova.
3. A voz gera uma contribuição curta. Quando a geração termina e o áudio continua tocando, o próprio agente pode examinar a conclusão em uma resposta com `conversation: none`. O exame não entra na conversa. Ele retorna uma ação, um achado curto, a referência e a avaliação de materialidade. Não se registram pensamentos privados. O exame pode concluir que não há informação nova.
4. Para um achado potencialmente material, a sala localiza um trecho ou comentário no documento da reunião. A Decisions API avalia a novidade e o impacto frente à primeira fala, à posição da área e à discussão. Somente uma referência reconhecida, avaliação com recibo, sem abstenção e com impacto suficiente podem gerar o aviso. O vínculo textual não comprova a interpretação do fato.
5. O canal recebe o aviso como dado estruturado e confirma o identificador do item. Só há nova geração se a confirmação chegar antes do fim do primeiro áudio. Depois de o buffer terminar, a mesma sessão pode responder uma vez, sem sobreposição, com liberdade para manter a conclusão, qualificá-la ou revê-la. Cada contribuição tem uma única concessão e uma única entrega final por ouvinte. O relógio de fala soma os segmentos sem a pausa. CEO, consulta, esclarecimentos e fecho têm fluxo próprio.

A fronteira audível é o fim do primeiro trecho gerado, que pode conter mais de uma frase. Não se edita áudio já produzido. A transcrição gerada costuma estar adiantada em relação ao som. Compare os instantes de `exame`, `atencao` e `nudge` com `inicio` e `fim` do primeiro segmento e com o áudio gravado. O rótulo de aviso só aparece depois da confirmação do item. Uma confirmação comprova transporte. Para avaliar mudança de posição, compare a tese que se ouviu, a referência do aviso e a conclusão audível seguinte.

Rode `make check-media` com Chrome e FFmpeg instalados. Os testes de protocolo e transporte são simulações locais. Uma reunião real conserva o diário de eventos, áudio, configuração versionada, recibos de Decisions, ata e backlog na pasta privada do registro. Os artefatos de sessões ficam fora do Git.

### Condições de apoio
O campo opcional `inicio.condicoes` indica que o voto registra as condições de apoio. Na votação, cada área declara o alcance do apoio à pergunta ouvida. Um voto favorável com condição adicional, alcance incerto ou ausente mantém uma pendência material. Só o apoio integral pode compor o fecho. A fila, a nova consulta e a saída por impasse continuam disponíveis. O canal do Chief recebe os motivos individuais com o placar e o relatório mostra cada fundamento de voto. O protocolo cobre o que o agente declarou. Ainda pode falhar se o agente omitir uma condição e declarar o apoio integral.

A conferência privada de uma nota pós-reunião usa `conferencia.py` e `conferencia.js` em sessão separada. Compara cada voto com a nota no mesmo intervalo de áudio, preserva o original e não envia nada. Scores do classificador servem para triagem. Uma ausência de alerta não comprova equivalência.

<a id="conselho-13--reflexão-durante-a-reprodução"></a>

## Reflexão durante a reprodução

O evento de geração concluída costuma chegar antes do fim do som. Depois da checagem do orador, o navegador aproveita esse tempo para solicitar a reflexão, a facilitação ou a intenção de voto enquanto o áudio ainda chega pelo WebRTC. A ferramenta silenciosa recebe a transcrição de saída da própria intervenção, que pode anteceder os últimos segundos de som. A escuta parcial e as buscas continuam independentes. Não há indicação de como responder na concessão de voz.

A conferência compara a legenda com a fala arquivada e exige um trecho de áudio de cada ouvinte. Uma retomada por nudge, uma fala humana, uma consulta não reconhecida ou falta de tempo impedem o uso do atalho. A decisão pode ficar pronta em segundo plano, mas os votos só entram na apuração após os recibos de áudio. Com três posições integrais e compatíveis, a análise de falso consenso pode começar antes da apuração. Seu resultado só é usado com a mesma pergunta e fontes, após reconferir os votos, as pendências e a fila.

O alvo de um segundo vai do fim do áudio de uma pessoa ao início do áudio seguinte. Registre também os silêncios no arquivo original e o custo de cada fase. A meta inclui a consulta final e o fecho. O registro de uma checagem, por si só, não demonstra que um alerta influenciou alguém.

## Impressões e negociação da vez

Em reuniões com a extensão `impressoes` do protocolo 12, o áudio confirmado na conexão de cada ouvinte alimenta a ferramenta `acompanhar`. O turno, o orador, o fragmento e o histórico recente do próprio agente delimitam o contexto. O canal Live propõe alvo, posição, evidência, certeza, confiança, alternativa, condição de revisão, urgência, janela e custo de esperar. Uma revisão identifica uma versão anterior pertencente à mesma pessoa. Intenções atribuídas permanecem hipóteses.

A quarta pergunta em `/investigar` avalia a atitude sem substituir as três escolhas da busca. Escuta e revisão ocorrem em janelas de observação. Os tempos de 3,1, 8,8, 16,4 e 25,4 segundos são os primeiros instantes possíveis para colher novo áudio de uma voz que ainda está soando. Ausência de conteúdo, prévia de fim ou tarefa em curso podem suprimir uma leitura. Os relógios nunca disparam divergência ou autorização. A antecipação que usa legendas tem registro próprio e não comprova antecipação a partir do som.

Um pedido imediato com evidência, perda, janela e confirmação da Decisions API permite consultar `/negociar` em nome do titular. A rota vincula a impressão original e a memória da área. Uma escolha válida de ceder ou ouvir objeção breve tem de chegar à sala em até 800 ms, ainda no mesmo turno. A estimativa de pausa acústica usa um intervalo observado de pelo menos 290 ms, com margem de áudio restante, em voz já gerada e sem aviso concorrente. Ela não garante fronteira sintática. No corte, o ganho fecha antes da limpeza do buffer WebRTC e a ata remete ao áudio. Cada permissão só vale uma vez. A faixa local já audível exige que o autor tenha confirmado sua memória antes do corte. Uma reserva ainda fechada, a votação, o esclarecimento dirigido e o fecho não admitem corte antecipado. O rito da votação continua protegido.

Concluir cria uma oferta de passagem após o trecho. Uma falha mantém o áudio e transfere o pedido para reconsideração. A voz só entra após o áudio final, a revisão e a confirmação do canal. Quem tinha a vez recebe uma oferta de retorno e pode desistir. Cada voz é formulada pela sessão Live. Na sala privada `impressoes.json` projeta os eventos de revisão, pedido e negociação do diário. A extensão não importa memória de outras salas nem atribui reputação permanente.

Verificações locais em `make check-media`. Os testes de decisão e negociação usam respostas sintéticas, distintas das evidências de uma reunião.


Cada pedido é identificado pela avaliação que o originou. A mesma pessoa pode manter um sinal e um pedido urgente sobre alvos diferentes. A concessão é única. Em pergunta dirigida, uma terceira área pode pedir espaço enquanto ouve. O vínculo com o diálogo protege a confirmação e reserva a reavaliação para o fim dela, antes de qualquer voto. O pedido pode ser retirado nesse intervalo.

A sala contabiliza as gerações Live em conjunto. A partir de 18 envios em 60 s ou seis em 10 s, reduz amostras opcionais e preserva a primeira escuta de maior prioridade quando cabe na janela. A reserva de voz usa um orçamento próprio dentro da mesma cota, com limite local de 24 pedidos por minuto. Os limites são locais e não garantem capacidade junto ao provedor. Uma recusa de cota suspende especulação, reduz leituras e atrasa a próxima operação essencial. Só cabe um reenvio de voz por turno diante de recusa explícita sem saída alguma, na mesma concessão e com comando idêntico. A auditoria separa essa tentativa de uma nova fala.

<a id="conselho-16--preparação-condicional-durante-a-fala"></a>

### Preparação condicional durante a fala

Uma sinalização comum mantém o pedido na fila e permite que as áreas preparem em paralelo suas avaliações reversíveis. A negociação imediata em aberto preserva a oportunidade de uma interrupção na próxima pausa segura. Os pedidos no mesmo turno continuam sujeitos à revalidação. Se a voz original foi gerada em privado, o corte desliga o worklet, preserva o hash da legenda de origem e invalida a atribuição pública do trecho que não chegou a tocar.

A consulta pode estar tocando a partir de uma reserva. Se a captura do WebRTC terminou, a faixa do Chief se desconecta do primeiro worklet e registra a selagem do áudio. Só nessa situação há possibilidade de preparar em privado um fecho na mesma sessão. Três posições integrais, uma pergunta identificada e uma checagem favorável de consenso são pré-requisitos. A versão exata dos votos e motivos deve coincidir após a entrega de áudio, com consenso efetivo, sem pendências, filas ou interrupção do CEO. Descartar a reserva preserva o caminho de voz direta. Uma consulta emitida ao vivo diretamente no WebRTC nunca reutiliza essa faixa para um segundo áudio simultâneo.

### Prioridade e fim do áudio reservado

A previsão e a passagem da vez usam a mesma ordem para resolver pedidos simultâneos. Se outra área já formulou um pedido de prioridade superior e ainda aguarda o parecer da Decisions API, a reserva privada pode esperar até 240 ms durante a fala do titular. O fim da fala cancela essa espera. O parecer provisório por si só nunca concede o turno.

O processador da reserva só libera o fim da faixa depois de receber o fim remoto e aguardar 160 ms de drenagem. Pode dispensar até 320 ms de silêncio terminal ainda em memória, preservando pelo menos 180 ms depois da última amostra com pico de −60 dBFS ou mais, quando essa margem existe. Uma pausa interna fica intacta. A medida oficial continua sendo o áudio efetivamente ouvido na sala, sem editar gravações.
