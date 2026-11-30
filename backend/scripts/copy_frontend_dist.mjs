import { cpSync, existsSync, mkdirSync, rmSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const raiz = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const origen = resolve(raiz, '../frontend/dist')
const destino = resolve(raiz, 'dist')

if (!existsSync(origen)) {
  throw new Error(`No existe el build del frontend: ${origen}`)
}

rmSync(destino, { recursive: true, force: true })
mkdirSync(dirname(destino), { recursive: true })
cpSync(origen, destino, { recursive: true })