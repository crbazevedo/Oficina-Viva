'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path');
const {spawnSync}=require('node:child_process');

const html='<!doctype html><html><head><meta charset="utf-8"><style>body{padding:4px}</style></head><body><button id="ir" onclick="this.textContent=42">Mostrar</button></body></html>';
const steps=[{op:'click',selector:'#ir'},{op:'text',selector:'#ir',value:'42'}];
const base={html,tests:[{name:'ação',steps}]};
function executar(dados){
  const r=spawnSync(process.execPath,[path.join(__dirname,'verificar.cjs')],{
    input:typeof dados==='string'?dados:JSON.stringify(dados),encoding:'utf8',timeout:35000
  });
  assert.equal(r.status,0,r.stderr||String(r.error));
  const res=JSON.parse(r.stdout);
  assert.equal(typeof res.text,'string');
  assert.ok(Array.isArray(res.errors)&&Array.isArray(res.results));
  assert.equal(res.ok,!!res.results.length && !res.errors.length && res.results.every(x=>x.ok));
  return res;
}
function reprovar(dados,re){
  const res=executar(dados);
  assert.equal(res.ok,false,JSON.stringify(res));
  assert.match(res.errors.join(' '),re);
  return res;
}

test('Recusa entrada vazia, extensa, sem roteiro ou com passos malformados',()=>{
  reprovar('{',/JSON/);
  reprovar({...base,html:''},/HTML/);
  reprovar({...base,html:'a'.repeat(524289)},/512 KiB/);
  reprovar({...base,tests:[]},/12 testes/);
  for(const [itens,re] of [
    [[steps[1],steps[1]],/interagir/],
    [[steps[0],steps[0]],/asserção/],
    [[steps[0],{op:'eval',selector:'#ir'}],/desconhecida/],
    [[steps[0],{...steps[1],value:' '}],/vazia/],
    [[steps[0],{...steps[1],op:'count',value:'2.5'}],/inteiro/],
    [[steps[0],{...steps[1],selector:'#ir >> text=42'}],/CSS/]
  ]) reprovar({html,tests:[{name:'inválido',steps:itens}]},re);
});

test('Todos os operadores, três larguras, origem opaca e página limpa por roteiro',()=>{
  const app=`<!doctype html><meta charset="utf-8"><style>main{display:grid;gap:6px}</style>
    <main><input id="nome"><select id="tipo"><option value="a">A</option><option value="b">B</option></select>
    <button id="criar">Criar</button><output hidden></output><ul></ul></main>
    <script>
    if(window.origin!=='null'||window===parent||typeof process!=='undefined'||typeof require!=='undefined') console.error('Isolamento ausente');
    document.querySelector('button').onclick=()=>{
      const o=document.querySelector('output');
      o.textContent='Usuário '+document.querySelector('#nome').value+' · '+document.querySelector('#tipo').value;
      o.hidden=false;
      document.querySelector('ul').append(document.createElement('li'));
    };
    </script>`;
  const roteiro=[
    {op:'count',selector:'li',value:'0'},
    {op:'fill',selector:'#nome',value:'Lúcia & Leo'},
    {op:'select',selector:'#tipo',value:'b'},
    {op:'value',selector:'#tipo',value:'b'},
    {op:'click',selector:'button'},
    {op:'visible',selector:'output'},
    {op:'text',selector:'output',value:'Lúcia & Leo · b'},
    {op:'count',selector:'li',value:'1'}
  ];
  const res=executar({html:app,tests:[{name:'primeira',steps:roteiro},{name:'repetição',steps:roteiro}]});
  assert.ok(res.ok,JSON.stringify(res));
  assert.equal(res.results.length,6);
  for(const largura of ['375px','390px','1366px'])
    assert.equal(res.results.filter(x=>x.name.includes(largura)).length,2);
  assert.match(res.text,/Criar/);
});

test('Um botão decorativo e uma asserção que sempre foi verdadeira não provam a ação',()=>{
  reprovar({...base,html:'<button id="ir">42</button>'},/estado anterior/);
});

test('A tela de 375px detecta uma falha de largura que cabe em 390px',()=>{
  const res=reprovar({...base,html:html+'<div style="width:368px">Texto fora da tela</div>'},/horizontal/);
  assert.equal(res.results.find(r=>r.name.includes('375')).ok,false);
  assert.equal(res.results.find(r=>r.name.includes('390')).ok,true);
  assert.equal(res.results.find(r=>r.name.includes('1366')).ok,true);
});
test('Erro de console reprova mesmo com resultado visual correto',()=>{
  reprovar({...base,html:html+'<script>console.error("erro de exemplo")</script>'},/erro de exemplo/);
});
test('Exceção JS reprova',()=>{
  reprovar({...base,html:html+'<script>throw new Error("falha de inicialização")</script>'},/Erro JavaScript/);
});
test('Bloqueia requisição da página inclusive quando ela ignora a falha',()=>{
  reprovar({...base,html:html+'<script>fetch("https://recurso.invalid/exemplo").catch(()=>{})</script>'},/bloque|policy|directive|refused/i);
});
test('Bloqueia popup',()=>{
  reprovar({...base,html:html+'<script>window.open("about:blank")</script>'},/janela|bloque|sandbox/i);
});
test('Bloqueia download',()=>{
  reprovar({...base,html:html+'<a download="exemplo" href="data:,oi">baixar</a><script>document.querySelector("a").click()</script>'},/download|bloque/i);
});
test('Recusa navegação do iframe',()=>{
  reprovar({...base,html:html+'<script>location.href="https://destino.invalid/"</script>'},/navega|bloque|policy|directive|refused|isolada/i);
});
