// Uma geração por papel. Não reabrimos uma sessão nem reutilizamos uma concessão.
export function queda(autor){
 return Object.assign(Error('Canal isolado'),{canalIsolado:autor})
}
export function isolada(m,e){
 return !!e?.canalIsolado&&m.ausentes?.has(e.canalIsolado)
}
export function ativos(m){
 return Object.values(m.canais).filter(c=>!m.ausentes?.has(c.autor))
}
export function exigirAtivo(m,a){
 if(m.ausentes?.has(a))throw queda(a)
}
export function isolar(m,autor,codigo,ramo){
 if(m.erro||m.encerrada||!m.canais[autor]||m.ausentes.has(autor))return
 m.ausentes.add(autor)
 const c=m.canais[autor]
 c.isolado=true
 c.suspensao?.abort()
 const turno=m.n,emVoz=m.oradorGemini===autor
 m.log('isolado',{autor,turno,codigo,...(ramo?{ramo}:{}),emVoz,ausentes:[...m.ausentes],fila:[...m.fila]})
 try{c.fechar()}catch{
  m.log('falha_fechamento',{autor,turno})
  m.falhar(Error('Falha ao encerrar transporte local'))
 }
 if(emVoz&&!m.eventos.some(e=>e.tipo==='fala'&&e.turno===turno))m.log('prefixo',{autor,turno,inicio:c.pedido?.inicio,fim:m.agora(),incerto:true})
 if(m.prontos)delete m.prontos[autor]
}
export async function aguardarAtivos(m){
 await Promise.all(Object.entries(m.prontos||{}).map(async ([a,t])=>{
  if(m.ausentes?.has(a))return
  const signal=m.canais[a]?.suspensao?.signal
  let encerrar
  const perdeu=new Promise(ok=>{encerrar=ok;signal?.addEventListener('abort',ok,{once:true})})
  // Apenas o participante perdido libera a própria barreira. Uma falha
  // compartilhada tardia ainda alcança o tratamento da sala.
  const trabalho=Promise.resolve(t).catch(e=>{
   if(isolada(m,e))return
   if(signal?.aborted){m.falhar(e);return}
   throw e
  })
  try{await Promise.race([trabalho,perdeu])}
  finally{signal?.removeEventListener('abort',encerrar)}
 }))
}
