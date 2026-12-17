'use strict';

// Verificador de páginas locais. Nunca interpreta HTML nem passos como código Node.
// Entrada e saída são um único JSON. A aprovação exige ler o campo "ok".
const dispositivo = [
  {nome:'Desktop', width:1366, height:880},
  {nome:'Celular', width:390, height:844},
  {nome:'Celular', width:375, height:812}
];
const acoes = new Set(['click','fill','select']);
const operacoes = new Set([...acoes,'text','visible','value','count']);
const saida = {ok:false, errors:[], results:[], text:''};
const resumir = (s, n=280) => String(s).replace(/[\u0000-\u001f\u007f-\u009f]/g,' ').replace(/\s+/g,' ').trim().slice(0,n);
const falha = s => { if(saida.errors.length < 32) saida.errors.push(resumir(s,400)); };
function exigir(ok,motivo){ if(!ok) throw Error(motivo); }
function validar(entrada){
  const {html,tests} = entrada ?? {};
  exigir(typeof html==='string' && html.trim() && Buffer.byteLength(html)<=524288, 'HTML vazio ou maior que 512 KiB.');
  exigir(Array.isArray(tests) && tests.length>=1 && tests.length<=12,'Forneça entre 1 e 12 testes.');
  let total=0;
  for(const t of tests){
    exigir(typeof t?.name==='string' && t.name.trim() && t.name.length<=100, 'Nome de teste ausente ou longo.');
    exigir(Array.isArray(t.steps) && t.steps.length>=2 && t.steps.length<=30, 'Cada teste precisa de 2 a 30 passos.');
    let acao=false,verificou=false;
    for(const p of t.steps){
      exigir(operacoes.has(p?.op), 'Operação desconhecida.');
      exigir(typeof p.selector==='string' && p.selector.trim() && p.selector.length<=320 && !p.selector.includes('>>'), 'Use um seletor CSS não vazio por passo.');
      exigir((p.value===undefined && ['click','visible'].includes(p.op)) ||
        (typeof p.value==='string' && p.value.length<=3000), 'O valor de cada passo deve ser texto.');
      if(p.op==='text') exigir(p.value.trim(), 'A asserção text não pode ser vazia.');
      if(p.op==='count') exigir(/^\d{1,8}$/.test(p.value), 'A contagem deve ser um inteiro não negativo em texto.');
      if(acoes.has(p.op)) {acao=true;verificou=false;}
      else if(acao) verificou=true;
      total++;
    }
    exigir(verificou,'Cada teste deve terminar com uma asserção após interagir.');
  }
  exigir(total<=120,'Máximo de 120 passos no total.');
  return {html,tests};
}

// O navegador interpreta a entrada em uma origem opaca. A política do documento
// pai também alcança o srcdoc. Não há URL do projeto, credenciais nem bindings.
const politica="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; media-src data:; object-src 'none'; connect-src 'none'; frame-src 'none'; child-src 'none'; worker-src 'none'; base-uri 'none'; form-action 'none'";
const protecao='<meta http-equiv="Content-Security-Policy" content="'+politica+'"><meta http-equiv="x-dns-prefetch-control" content="off">';
// Um iframe isolado em outro processo pode carregar antes de addInitScript.
// Esta instrumentação é sempre o primeiro script encontrado pelo parser.
function vigiar(){
  const erro=console.error.bind(console);
  Object.defineProperty(window,'open',{value:()=>{erro('Janela adicional bloqueada.');return null;},writable:false,configurable:false});
  for(const api of ['RTCPeerConnection','webkitRTCPeerConnection']){
    Object.defineProperty(window,api,{value:undefined,configurable:false});
  }
  document.addEventListener('securitypolicyviolation',ev=>erro('A política local bloqueou '+ev.violatedDirective+'.'),true);
  document.addEventListener('click',e=>{
    if(e.target?.closest?.('a[download]')){e.preventDefault();erro('Download bloqueado.');}
  },true);
}
function moldura(html){
  const src='<!doctype html>'+protecao+'<script>('+vigiar.toString()+')()</script>'+html;
  return '<!doctype html>'+protecao+'<style>html,body,iframe{width:100%;height:100%;border:0;margin:0;display:block}</style>'+
    '<iframe title="Ensaio" sandbox="allow-scripts" srcdoc="'+src.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;')+'"></iframe>';
}

const esperar = ms => new Promise(r=>setTimeout(r,ms));
function seletor(frame,p){ return frame.locator('css='+p.selector); }
async function corresponde(frame,p){
  const alvo=seletor(frame,p);
  const n=await alvo.count();
  if(p.op==='count') return n===Number(p.value);
  if(n!==1 || !(await alvo.isVisible())) return false;
  if(p.op==='visible') return true;
  if(p.op==='value') return (await alvo.inputValue({timeout:300}))===p.value;
  return (await alvo.innerText({timeout:300})).includes(p.value);
}
async function roteiro(frame,steps,limites){
  // Uma asserção já verdadeira na página inicial não comprova a interação.
  const antes=new Map();
  let interagiu=false, mudanca=false;
  for(const p of steps){
    limites();
    if(acoes.has(p.op)){
      if(!interagiu) {
        for(const proximo of steps.slice(steps.indexOf(p)+1)){
          if(!acoes.has(proximo)) antes.set(proximo,await corresponde(frame,proximo));
        }
      }
      interagiu=true;
      const alvo=seletor(frame,p);
      if(p.op==='click') await alvo.click({timeout:1300});
      else if(p.op==='fill') await alvo.fill(p.value,{timeout:1300});
      else await alvo.selectOption({value:p.value},{timeout:1300});
    } else {
      const fim=Date.now()+1050;
      while(!await corresponde(frame,p)){
        limites();
        exigir(Date.now()<fim,'Asserção não satisfeita: '+p.op+' em '+p.selector+'.');
        await esperar(45);
      }
      if(interagiu && antes.get(p)===false) mudanca=true;
    }
  }
  exigir(mudanca,'Nenhuma asserção distingue o resultado do estado anterior à interação.');
}

async function ensaiar(browser,html,t,d){
  const name=t.name+' · '+d.nome+' '+d.width+'px';
  const problemas=new Set();
  function registrar(s){ if(problemas.size<6) problemas.add(resumir(s,170)); }
  const inicio=Date.now();
  function checar(){
    exigir(Date.now()-inicio<6500,'Tempo do teste esgotado.');
    exigir(!problemas.size,'Falha durante o ensaio.');
  }
  const context=await browser.newContext({
    viewport:{width:d.width,height:d.height},hasTouch:d.nome==='Celular',offline:true,
    // Workers já estão bloqueados pela origem opaca e por worker-src.
    // O bloqueador JS de Playwright tentaria ler navigator.serviceWorker nessa origem.
    acceptDownloads:false,permissions:[],bypassCSP:false
  });
  const trava=setTimeout(()=>{registrar('Tempo do ensaio esgotado.');void context.close().catch(()=>{});},7500);
  try{
    // A origem é sintética, entregue em memória uma única vez pelo Chrome.
    // Evita uma falha do Chromium que cria srcdoc opaco a partir de about:blank.
    const origem='https://ensaio.invalid/';
    let inicioAutorizado=true;
    await context.route('**/*',route=>{
      const req=route.request();
      if(inicioAutorizado && req.url()===origem && req.isNavigationRequest() &&
         req.frame()===page.mainFrame()){
        inicioAutorizado=false;
        return route.fulfill({status:200,contentType:'text/html; charset=utf-8',body:moldura(html)}).catch(()=>{});
      }
      registrar('Requisição externa ou navegação bloqueada.');
      return route.abort('blockedbyclient').catch(()=>{});
    });
    await context.routeWebSocket(/.*/,socket=>{
      registrar('Conexão WebSocket bloqueada.');
      void socket.close().catch(()=>{});
    });
    const page=await context.newPage();
    context.on('page',p=>{registrar('Janela suplementar bloqueada.');void p.close().catch(()=>{});});
    page.setDefaultTimeout(1400);
    page.on('pageerror',e=>registrar('Erro JavaScript: '+e.message));
    page.on('console',m=>{if(m.type()==='error')registrar('Console: '+m.text());});
    page.on('crash',()=>registrar('O navegador encerrou a página.'));
    page.on('dialog',d=>{registrar('Diálogo bloqueado.');void d.dismiss().catch(()=>{});});
    page.on('download',f=>{registrar('Download bloqueado.');void f.cancel().catch(()=>{});});
    let navegacoes=0;
    page.on('framenavigated',frame=>{
      if(frame===page.mainFrame() && frame.url()===origem && navegacoes===0) return;
      if(frame===page.mainFrame() || frame.parentFrame()!==page.mainFrame() || frame.url()!=='about:srcdoc' || ++navegacoes>1){
        registrar('Navegação não permitida.');
      }
    });
    await page.goto(origem,{waitUntil:'load',timeout:2300});
    const frame=page.mainFrame().childFrames()[0];
    // O Chromium pode deixar Frame.url() vazio em um srcdoc de origem opaca.
    exigir(frame && await frame.locator('html').evaluate(el=>el.ownerDocument.URL==='about:srcdoc'),
      'Não foi possível carregar a página isolada.');
    await esperar(50);
    async function medir(){
      const largura=await frame.locator('html').evaluate(el=>[el.clientWidth,el.scrollWidth]);
      if(largura[1]>largura[0]+1) registrar('Excesso de largura horizontal: '+largura[1]+'px em '+largura[0]+'px.');
    }
    await medir();
    if(!saida.text) saida.text=resumir(await frame.locator('body').innerText(),3500);
    checar();
    await roteiro(frame,t.steps,checar);
    await esperar(80);
    await medir();
    exigir(await frame.locator('html').evaluate(el=>el.ownerDocument.URL==='about:srcdoc'),
      'O ensaio saiu da página inicial.');
  }catch(e){ if(!problemas.size) registrar(e.message||'Ensaio interrompido.'); }
  finally{clearTimeout(trava);await context.close().catch(()=>registrar('Não foi possível encerrar o ambiente.'));}
  const ok=problemas.size===0;
  const detail=ok?'Interação e alteração observadas.':resumir([...problemas].join(' / '),550);
  saida.results.push({name,ok,detail});
  if(!ok) falha(name+' — '+detail);
}

let navegador,concluido=false;
async function finalizar(){
  if(concluido)return;
  concluido=true;
  clearTimeout(alarme);
  if(navegador) await Promise.race([navegador.close().catch(()=>{}),esperar(1800)]);
  process.stdout.write(JSON.stringify(saida)+'\n',()=>process.exit(0));
}
const alarme=setTimeout(()=>{falha('Tempo total esgotado.');saida.ok=false;void finalizar();},30000);
async function main(){
  let n=0;const partes=[];
  for await(const parte of process.stdin){
    n+=parte.length;
    exigir(n<=1048576,'Entrada maior que 1 MiB.');
    partes.push(parte);
  }
  let entrada;
  try{entrada=JSON.parse(Buffer.concat(partes).toString('utf8'));}catch{throw Error('JSON inválido.');}
  const {html,tests}=validar(entrada);
  const {chromium}=require('playwright');
  navegador=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true,timeout:8000,
    args:['--disable-background-networking','--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND','--force-webrtc-ip-handling-policy=disable_non_proxied_udp']});
  for(const d of dispositivo) for(const t of tests){
    if(concluido)return;
    await ensaiar(navegador,html,t,d);
  }
  saida.ok=!concluido && saida.results.length===tests.length*dispositivo.length && !saida.errors.length && saida.results.every(r=>r.ok);
}
main().catch(e=>{saida.ok=false;falha(e.message || 'Verificação interrompida.');}).finally(finalizar);
