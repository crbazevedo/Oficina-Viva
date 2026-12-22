# Vídeo nativo opcional · macOS

O padrão continua sendo a captura da aba com viewport emulado de 1360 × 820. Sem seleção explícita, a sala não usa o gravador Swift.

A alternativa experimental usa ScreenCaptureKit e AVAssetWriter para **vídeo da janela** com viewport nativo. O áudio continua no mixer da sala. O FFmpeg combina o vídeo com `audio.webm`. Essa troca não resolve a atribuição de áudio entre turnos.

## Contrato de operação

1. Para futura operação autorizada, [build.sh](build.sh) recebe um diretório absoluto externo à árvore e usa o compilador Swift do sistema. Produz [GravadorSCK](Sources/GravadorSCK/main.swift) e o analisador de teste. Não há binários nesta distribuição.
2. A seleção exige `OFICINA_GRAVADOR=sck` e `OFICINA_GRAVADOR_BIN` com o caminho absoluto externo do executável. A entrada verifica o arquivo e consulta a permissão de captura já concedida. Não há retorno automático ao padrão.
3. Feche o balão de tradução antes de clicar em **Reunião Live**. Confirme no terminal com Enter ou cancele com outra tecla e Enter. O tempo de abertura e a pausa contam nos três minutos. O helper exige uma única janela elegível.
4. A [sessão](../sessao.mjs) cria o diretório de reserva antes de aguardar `PREPARED` do [gravador](../video-sck.mjs). Só então solicita autorização ao coordenador. Falha ou atraso pode impedir o início. Preparo bem-sucedido não garante captura, exportação ou sincronismo.

Veja [os limites da evidência](../REVISAO.md). O roteiro descreve o código desta revisão. Nenhuma compilação ou captura foi feita para preparar o pacote.
