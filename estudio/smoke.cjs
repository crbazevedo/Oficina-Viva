const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const base = process.argv[2]
assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/)
;(async () => {
  const b = await chromium.launch({channel:'chrome',headless:true})
  try {
    for (const width of [390, 1280]) {
      const p = await b.newPage({viewport:{width,height:850}})
      p.setDefaultTimeout(5000)
      const erros = []
      p.on('pageerror', e => erros.push(e.message))
      await p.route('**/*', route => {
        const req = route.request()
        if (req.method()==='GET' && new URL(req.url()).origin===base) return route.continue()
        erros.push('A página tentou ação não permitida no teste.')
        return route.abort()
      })
      await p.goto(base)
      await p.locator('#online.on').waitFor()
      if (!await p.locator('#goal').isVisible()) await p.locator('#newMission').click()
      await p.locator('#goal').fill('Teste local do editor')
      assert.equal(await p.locator('#create').isEnabled(), true)
      assert.deepEqual(erros,[])
      await p.close()
    }
    console.log('Editor válido em 390 e 1280 pixels.')
  } finally { await b.close() }
})().catch(e => { console.error(e);process.exitCode=1 })
