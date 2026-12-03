import { cp, rm } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const directorioScript = dirname(fileURLToPath(import.meta.url))
const raizBackend = resolve(directorioScript, '..')
const salidaFrontend = resolve(raizBackend, '../frontend/dist')
const salidaVercel = resolve(raizBackend, 'dist')

await rm(salidaVercel, { recursive: true, force: true })
await cp(salidaFrontend, salidaVercel, { recursive: true })
