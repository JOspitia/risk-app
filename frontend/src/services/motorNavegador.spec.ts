import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { descargarModelo } from '@/services/motorNavegador'

/**
 * El motor, simulado.
 *
 * La descarga real son cientos de megabytes: aqui se simula el motor y la
 * cache del navegador.
 */
const motor = vi.hoisted(() => ({
  crear: vi.fn(),
  borrar: vi.fn(),
  tiene: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateMLCEngine: motor.crear,
  hasModelInCache: motor.tiene,
  deleteModelAllInfoInCache: motor.borrar,
}))

const MODELO = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const BYTES = 2200 * 1024 * 1024

/**
 * La raiz del codigo del frontend: el directorio `src`.
 *
 * Vitest corre con el directorio del proyecto como carpeta de trabajo, asi
 * que el codigo del frontend esta en `src` al lado de este archivo.
 */
const RAIZ = join(process.cwd(), 'src')

/** Los archivos de codigo del frontend, recursivamente. */
function archivosDeCodigo(directorio: string): string[] {
  const encontrados: string[] = []
  for (const entrada of readdirSync(directorio)) {
    const ruta = join(directorio, entrada)
    if (statSync(ruta).isDirectory()) {
      encontrados.push(...archivosDeCodigo(ruta))
      continue
    }
    if (/\.(ts|vue)$/.test(ruta)) {
      encontrados.push(ruta)
    }
  }
  return encontrados
}

/**
 * Los archivos que escriben en `document.cookie`.
 *
 * CA-06 lo que prohibe es guardar el modelo en cookies: una cookie tiene un
 * limite de 4 KB, y un modelo son gigabytes. El proyecto no usa cookies para
 * nada, asi que la comprobacion es de todo el codigo y no solo del modulo del
 * motor: es mas fuerte, y es la que evita que el modelo se esconda en otro
 * lado.
 */
function archivosQueEscribenCookies(): string[] {
  const escriben: string[] = []
  for (const archivo of archivosDeCodigo(RAIZ)) {
    const texto = readFileSync(archivo, 'utf8')
    if (/document\s*\.\s*cookie\s*=/.test(texto)) {
      escriben.push(archivo)
    }
  }
  return escriben
}

describe('motorNavegador', () => {
  beforeEach(() => {
    motor.crear.mockReset()
    motor.borrar.mockReset()
    motor.tiene.mockReset()
    motor.tiene.mockResolvedValue(false)
    motor.borrar.mockResolvedValue(undefined)
    motor.crear.mockResolvedValue({})
  })

  it('los pesos van a la cache del navegador y nunca a cookies', async () => {
    // CA-06: el modelo se guarda en la Cache API, que es lo que consulta el
    // motor, y en ninguna parte se escribe en una cookie.
    await descargarModelo(MODELO, { bytesTotales: BYTES })

    // La cache del navegador es la que guarda el modelo.
    expect(motor.tiene).toHaveBeenCalledWith(MODELO)
    expect(archivosQueEscribenCookies()).toEqual([])
    expect(document.cookie).toBe('')
  })
})
