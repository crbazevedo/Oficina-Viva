// Uma resposta confirmada conta uma vez, inclusive quando a API se abstém.
// "Escuta" inclui reavaliações de uma pesquisa durante a escuta. A pesquisa
// em si conta somente ao obter um identificador de tarefa do servidor.
const etapas={refletir:'Reflexão',lapidar:'Revisão',facilitar:'Mediação',votar:'Voto'}
const fontes={documento:'Documento',dados:'Dados',web:'Web'}

export function contagens(eventos){
 const decisoes={Escuta:0,Reflexão:0,Revisão:0,Mediação:0,Voto:0}
 const ferramentas={Documento:0,Dados:0,Web:0}
 const ids=new Set(),recibos=new Set(),tarefas=new Set()
 for(const e of eventos){
  if(e?.tipo==='pesquisa'){
   if(e.estado!=='iniciada'||!Object.hasOwn(fontes,e.fonte)||
      typeof e.tarefa!=='string'||!e.tarefa.trim()||tarefas.has(e.tarefa))continue
   tarefas.add(e.tarefa)
   ferramentas[fontes[e.fonte]]++
   continue
  }
  if(e?.tipo!=='paralela'&&e?.tipo!=='decisao'&&e?.tipo!=='pressao'&&e?.tipo!=='atencao'&&e?.tipo!=='negociacao')continue
  const r=e.resultado
  if(r?.origem!=='decisions'||typeof r.id!=='string'||!r.id||
     typeof r.recibo!=='string'||!/^req_[a-zA-Z0-9_-]{3,96}$/.test(r.recibo)||
     ids.has(r.id)||recibos.has(r.recibo))continue
  if(e.tipo==='atencao')decisoes.Atenção??=0
  if(e.tipo==='pressao'||e.tipo==='negociacao')decisoes.Vez??=0
  const chave=e.tipo==='atencao'?'Atenção':e.tipo==='pressao'||e.tipo==='negociacao'?'Vez':e.tipo==='paralela'?'Escuta':Object.hasOwn(etapas,e.etapa)&&etapas[e.etapa]
  if(!chave)continue
  ids.add(r.id)
  recibos.add(r.recibo)
  decisoes[chave]++
 }
 return {decisoes,ferramentas}
}
