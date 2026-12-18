// O mesmo contrato de voz e ACK do conselho. A única diferença é a fonte
// do aviso, que aqui vem de uma comparação de votos da ata já congelada.
import {Canal,exigir} from './canal.js'
export class Relator extends Canal{
 async rever(p,texto){
  const m=this.s,versao=m.versao
  const inicio=m.agora()
  this.log('conferindo',{turno:p.turno})
  const r=await m.post('/conferir',{nota:texto})
  exigir(r.versao===versao&&r.avaliacoes.length===3,'Nota ou versão divergente.')
  this.log('comparacao',{turno:p.turno,inicio,...r})
  if(r.resultado.acao==='avisar'){
   const x=r.avaliacoes.find(x=>x.entrada.area===r.valor.fonte)
   exigir(x&&x.entrada.nota===texto&&x.entrada.conferencia===versao&&x.resultado.id===r.resultado.id
    &&x.resultado.recibo===r.resultado.recibo&&x.resultado.condicao>=.8&&x.resultado.efeito>=.8
    &&JSON.stringify(x.entrada.voto)===r.valor.achado,'Fonte de aviso divergente.')
  }
  return this.aviso(p,versao,r.valor,r.resultado)
 }
}
