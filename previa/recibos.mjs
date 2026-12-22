// Uma instância por socket local. A chave não identifica geração do provedor.
export function recibos(){
 const prazoMs=135000
 const vigentes=new Map(),vistos=new Set(),resultados=new Map()
 let fechada=false
 function resolver(p,estado){
  if(!p||vigentes.get(p.autor)!==p)return false
  clearTimeout(p.timer)
  vigentes.delete(p.autor)
  resultados.set(p.id,estado)
  return true
 }
 function iniciar(autor,id){
  if(fechada||typeof id!=='string'||!id.startsWith('local-'+autor+'-')||vistos.has(id))return
  vistos.add(id)
  resolver(vigentes.get(autor),'substituida')
  const p={autor,id,limite:performance.now()+prazoMs}
  vigentes.set(autor,p)
  p.timer=setTimeout(()=>resolver(p,'prazo'),prazoMs)
 }
 // Chamado só após o transporte aceitar o envelope de controle.
 function controle(autor,c){
  if(c?.ultimo)iniciar(autor,c.id)
 }
 function evento(e){
  if(e.tipo==='erro'){fechar(e.texto==='Interrompido pelo operador.'?'parada':'erro');return false}
  if(e.tipo==='isolado'){resolver(vigentes.get(e.autor),'erro');return false}
  const p=vigentes.get(e.autor)
  if(!p||p.id!==e.resposta)return false
  if(performance.now()>=p.limite){resolver(p,'prazo');return false}
  if(e.tipo==='vez_cancelada'||e.tipo==='reproducao'&&e.cancelada)
   return resolver(p,'interrompida')
  if(e.tipo==='terminal_live'&&p.n===undefined&&Number.isSafeInteger(e.amostras)&&e.amostras>=0)
   p.n=e.amostras
  if(e.tipo!=='reproducao'||e.causa!=='terminal'||p.n===undefined||e.amostras!==p.n||
     e.amostrasCanceladas!==0||e.amostrasAgendadas!==p.n||e.amostrasTerminadas!==p.n||
     !Number.isSafeInteger(e.agendadas)||e.agendadas<0||(e.agendadas===0)!==(p.n===0)||
     e.agendadas!==e.terminadas||e.interrompidas||e.saida==='indisponivel')return false
  return resolver(p,'concluida')
 }
 function fechar(motivo){
  fechada=true
  for(const p of vigentes.values())resolver(p,motivo)
 }
 return {iniciar,controle,evento,fechar,interromper:(autor,motivo)=>resolver(vigentes.get(autor),motivo),
  estado:id=>resultados.get(id)??(vistos.has(id)?'pendente':undefined)}
}
