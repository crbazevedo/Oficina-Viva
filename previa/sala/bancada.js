// O hospedeiro injeta as portas. Montar nunca abre sessão nem microfone.
import {adaptar,vozes} from './gemini.js'
import {ligarBancada} from './live.js'
const nomes={produto:'Produto',engenharia:'Engenharia',qualidade:'Qualidade',chief:'Chief of Staff'}
export function configurar(ctx,simulado=true){
 return {
  titulo:ctx.cartao.titulo,cartao:ctx.cartao,minutos:ctx.minutos,objetivo:ctx.objetivo,
  papeis:Object.fromEntries(Object.entries(vozes).map(([a,voz])=>[a,{nome:nomes[a],voz}])),
  oficial:simulado===false,ultimo:false
 }
}
// A projeção compartilhável é construída por inclusão. Eventos de análise,
// áudio, conteúdo livre e hipóteses de escuta nunca entram neste índice.
export function indice(eventos,simulado=true){
 const falas=eventos.filter(e=>e.tipo==='fala'&&['ceo',...Object.keys(vozes)].includes(e.autor)
   &&[e.turno,e.inicio,e.fim].every(Number.isSafeInteger)&&e.inicio>=0&&e.inicio<e.fim)
 return {simulado,falas:falas.map(({autor,turno,inicio,fim,corte})=>({
  autor,turno,inicio,fim,corte:!!corte,transcricao:null,textoOmitido:true,
  origemTexto:autor==='ceo'||corte?'marcador':'live',integridadeAudio:'nao_verificada'
 }))}
}
export function montar(opcoes){
 const {salvarLocal,decisoes,simulado}=opcoes
 if(typeof salvarLocal!=='function'||typeof decisoes!=='function')throw Error('Bancada incompleta')
 const porta=adaptar({...opcoes,post:(rota,entrada)=>{
  if(rota==='/gravar')return salvarLocal({tipo:'webm',blob:entrada,simulado})
  if(rota==='/finalizar')return salvarLocal({tipo:'registro',simulado,
   eventos:entrada.eventos,indice:indice(entrada.eventos,simulado)})
  return decisoes(rota,entrada)
 }})
 const desligar=ligarBancada(porta)
 return {porta,config:configurar(opcoes.contexto,simulado),desligar}
}
