// Exercita os componentes da sala com avaliações roteirizadas, sem modelo.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { ligarMotor } from '../motor.mjs'
import { Impressoes } from '../sala/impressoes.js'
import { podeFechar } from '../sala/conselho.js'

function conversa() {
  const eventos = []
  const sala = {
    n: 1, fila: [], eventos, analises: [], agora: () => 10,
    log: (tipo, dados) => eventos.push({ tipo, ...dados }),
  }
  const fluxo = new Impressoes(sala)
  fluxo.iniciar(1, 'produto', 'debate')

  function avaliar(id, alvo, atitude, fragmento = 1) {
    const entrada = { trecho: 'Resultado do piloto', autor: 'qualidade', turno: 1, orador: 'produto', fragmento }
    sala.log('fragmento', { ...entrada, item: id, ms: fragmento })
    fluxo.anexar({
      trecho: 'Resultado do piloto',
      impressao: {
        tipo: 'premissa', alvo, posicao: 'Rever o risco', evidencia: 'Teste do piloto',
        estado: atitude === 'retirar' ? 'retirada' : 'provisoria',
      },
    }, entrada)
    fluxo.registrar(entrada, { id, atitude, origem: 'decisions', recibo: 'sintetico' })
  }
  return { sala, fluxo, avaliar }
}

test('uma reflexão pode terminar sem pedido', () => {
  const { fluxo, avaliar } = conversa()
  avaliar('a', 'teclado', 'esperar')
  assert.equal(fluxo.referencias('qualidade').length, 1)
  assert.equal(fluxo.pedidos.size, 0)
})

test('a revisão retira apenas o pedido sobre a premissa corrigida', () => {
  const { fluxo, avaliar } = conversa()
  avaliar('a', 'teclado', 'sinalizar')
  avaliar('b', 'reversão', 'esclarecer', 2)
  avaliar('c', 'teclado', 'retirar', 3)
  assert.deepEqual([...fluxo.pedidos.keys()], ['b'])
})

for (const caso of ['sem alteração', 'intervenção humana', 'retirada']) {
  test('concessão durante negociação • ' + caso, async () => {
    const { sala, fluxo, avaliar } = conversa()
    const resposta = Promise.withResolvers()
    sala.post = () => resposta.promise
    avaliar('a', 'teclado', 'intervir')
    await Promise.resolve()
    assert.equal(sala.analises.length, 1)

    if (caso === 'intervenção humana') sala.pressionado = true
    if (caso === 'retirada') avaliar('b', 'teclado', 'retirar', 2)
    resposta.resolve({ acao: 'ceder', origem: 'decisions', recibo: 'sintetico' })
    await Promise.all(sala.analises)

    const concedida = caso === 'sem alteração'
    assert.equal(Boolean(fluxo.atual.vez), concedida)
    assert.equal(sala.eventos.find(e => e.tipo === 'negociacao').aplicada, concedida)
  })
}

test('uma consulta exige votos recebidos, sem fila, pendência ou intervenção', () => {
  const votos = ['produto', 'engenharia', 'qualidade'].map(autor =>
    ({ autor, turno: 4, voto: 'concordo', recebido: true }))
  const consulta = { turno: 4, voz: 'Concordam?', proposta: 'Ampliar o piloto',
    votos, fila: [], humano: false, pendencias: [] }
  assert.ok(podeFechar(consulta))
  for (const mudanca of [{ votos: votos.slice(1) }, { humano: true },
    { fila: ['produto'] }, { pendencias: ['teclado'] }, { voz: 'Obrigado.' }]) {
    assert.equal(podeFechar({ ...consulta, ...mudanca }), false)
  }
})

test('uma resposta acima de 256 KiB deixa apenas a própria consulta inconclusiva', { timeout: 10000 }, async t => {
  const pauta = JSON.parse(readFileSync(new URL('../exemplo/pauta.json', import.meta.url)))
  const falhas = []
  let pedidos = 0
  const motor = ligarMotor(pauta, async () =>
    ({ resultado: { sobra: ++pedidos === 1 ? 'x'.repeat(256 * 1024) : '' } }), c => falhas.push(c))
  t.after(() => motor.fechar())
  const { objetivo } = await motor.contexto
  const consultar = () => motor.post('/investigar', { entrada:
    { trecho: 'Resultado do piloto', autor: 'qualidade', turno: 1, orador: 'produto', objetivo } })
  assert.equal((await consultar()).erro, 'decisions_inconclusivo')
  // A consulta seguinte ainda chega ao provedor pelo mesmo motor.
  await consultar()
  assert.equal(pedidos, 2)
  assert.deepEqual(falhas, [])
})
