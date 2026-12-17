# Estúdio da Oficina Viva

Esta é a aplicação local para criar uma ferramenta web de uma página. O operador escreve a missão, acompanha o planejamento, recebe pareceres de Produto e Engenharia e decide se deve prosseguir. A construção divide interface, lógica e testes entre três processos. O painel permite inspecionar o histórico, abrir o resultado isolado e solicitar uma revisão.

O conselho curto do Estúdio usa texto gerado pelo Codex. O botão de leitura usa síntese de voz e o diálogo interativo do Estúdio oferece duas áreas. A sala de quatro agentes Live fica em [live](../live/). A distribuição começa vazia, com fundos em CSS. Os atalhos para arquivos históricos e para endereços de rede específicos foram removidos.

## Iniciar no Mac

Execute os comandos a partir da raiz do projeto. Use Python 3.9 ou superior, um navegador atualizado e um sistema POSIX. A interface pode ser explorada sem chave. O servidor lê e grava em `estudio/dados/` e escuta apenas no endereço local. Uma nova sessão retoma as missões pendentes. Use uma porta livre, principalmente se houver outro checkout aberto.

```sh
python3 -B estudio/smoke.py
cd estudio
python3 -B servidor.py
```

Abra [o Estúdio local](http://127.0.0.1:18743/). Use Ctrl+C para encerrar o servidor em primeiro plano. Como alternativa, os atalhos `Oficina.command` e `Parar Oficina.command` executam o serviço em segundo plano. Para mudar de porta, exporte `OFICINA_PORT` antes de iniciar e use a mesma variável ao parar.

### Construção e testes

Para iniciar uma missão real, tenha o comando `codex` disponível no PATH e autenticado. O motor chama o CLI em diretórios temporários e usa saída JSON com esquema estrito. As chamadas enviam o conteúdo do trabalho ao modelo e consomem a cota da conta. Confira os limites no painel e evite segredos.

O verificador requer Node.js 22 ou superior, Playwright e Google Chrome instalado. Testado com Node 24 e Playwright 1.62.1. Na raiz, instale Playwright se ainda não estiver disponível, depois execute os testes. Só a instalação precisa acessar o registro de pacotes.

```sh
npm install --no-save --no-package-lock playwright@1.62.1
python3 -B estudio/smoke.py --chrome
node --test estudio/teste-verificar.cjs
```

Os testes usam conteúdo sintético. O smoke abre uma cópia temporária sem missões, testa o isolamento das rotas e, com Chrome, preenche o editor sem enviar a missão.

### Chaves e voz no macOS

Use o compilador dos Command Line Tools. O helper atende ao Estúdio e à sala Live. O segredo fica no Chaves de login. A configuração e o acesso ao item podem solicitar confirmação do macOS. Se já existir uma chave compartilhada com outro checkout, verifique antes de substituir.

```sh
cd estudio
clang -fobjc-arc -framework Cocoa -framework Security Chaves.m -o OficinaChaves
./OficinaChaves salvar
```

O uso da API é cobrado à parte. Os canais de voz enviam áudio e contexto ao provedor. Revise as permissões do navegador antes de ativar o microfone. Não há provisionamento de acesso pelo celular ou servidor público nesta distribuição.
