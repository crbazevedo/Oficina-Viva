import {recuperar} from './diario.mjs'
import {fileURLToPath} from 'node:url'
const {estado,bytesConfirmados,blocos,incompleto}=recuperar(fileURLToPath(new URL('./execucao/',import.meta.url)))
console.log({estado,bytesConfirmados,blocos,incompleto})
