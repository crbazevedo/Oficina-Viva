import { chromium } from 'playwright'
import { homedir } from 'node:os'
// Modo SCK (opção B aprovada): mesma janela, viewport nativo, porque o ScreenCaptureKit recorta a janela real
// e recusa viewport emulado. Demais modos inalterados (1360×820 emulado).
export function viewport(motor=process.env.OFICINA_GRAVADOR??''){return motor==='sck'?null:{width:1360,height:820}}
export async function janela({semTela=false}={}){
 const navegador=await chromium.launch({channel:'chrome',headless:semTela,ignoreDefaultArgs:['--mute-audio'],
  chromiumSandbox:true,handleSIGINT:false,env:{PATH:'/usr/bin:/bin',LANG:'en_US.UTF-8',HOME:homedir()},
  args:['--disable-background-networking','--no-first-run','--disable-sync','--disable-component-update',
   '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--disable-extensions','--disable-breakpad',
   '--window-size=1400,960']})
 const ctx=await navegador.newContext({viewport:viewport(),locale:'pt-BR',serviceWorkers:'block'})
 const page=await ctx.newPage()
 return {page,fechar:()=>navegador.close()}
}
