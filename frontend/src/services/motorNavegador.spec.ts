import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  descargarModelo,
  REINTENTOS_DESCARGA,
} from '@/services/motorNavegador'
import { simularCoordinacionWebllm } from '@/testing/webllmNavegadorSimulado'

/**
 * El motor, simulado.
 *
 * La descarga real son cientos de megabytes: aqui se simula el motor y la
 * cache del navegador.
 */
const motor = vi.hoisted(() => ({
  enCache: new Set<string>(),
  crear: vi.fn(),
  borrar: vi.fn(),
  tiene: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateMLCEngine: motor.crear,
  CreateWebWorkerMLCEngine: motor.crear,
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
  let restaurarCoordinacion: () => void

  beforeEach(() => {
    restaurarCoordinacion = simularCoordinacionWebllm()
    motor.enCache.clear()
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

  afterEach(() => {
    restaurarCoordinacion()
  })

  it('rechaza un modelo que supera el limite de 3072 MB antes de cargar WebLLM', async () => {
    await expect(
      descargarModelo(MODELO, {
        bytesTotales: 3400 * 1024 * 1024,
      }),
    ).rejects.toMatchObject({ codigo: 'modelo_supera_limite' })
    expect(motor.crear).not.toHaveBeenCalled()
  })

  it('usa un bloqueo exclusivo del origen para coordinar las pestanas', async () => {
    const worker = { terminate: vi.fn() }
    const pedirBloqueo = vi.fn(
      async (_nombre: string, _opciones: { mode: string }, tarea: () => Promise<unknown>) =>
        tarea(),
    )
    const descriptor = Object.getOwnPropertyDescriptor(navigator, 'locks')
    Object.defineProperty(navigator, 'locks', {
      configurable: true,
      value: { request: pedirBloqueo },
    })
    vi.stubGlobal(
      'Worker',
      class WorkerSimulado {
        terminate = worker.terminate
      },
    )

    try {
      await descargarModelo(MODELO, { bytesTotales: BYTES })

      expect(pedirBloqueo).toHaveBeenCalledWith(
        'risk-app:webllm-engine',
        { mode: 'exclusive' },
        expect.any(Function),
      )
    } finally {
      if (descriptor === undefined) {
        Reflect.deleteProperty(navigator, 'locks')
      } else {
        Object.defineProperty(navigator, 'locks', descriptor)
      }
      vi.unstubAllGlobals()
    }
  })

  it('dos pestanas esperan a que termine la carga activa', async () => {
    let terminarPrimera: (() => void) | undefined
    let llamadas = 0
    let activas = 0
    let maximoDeActivas = 0
    let cola = Promise.resolve()
    const pedirBloqueo = vi.fn(
      (_nombre: string, _opciones: { mode: string }, tarea: () => Promise<unknown>) => {
        const turno = cola.then(tarea)
        cola = turno.then(
          () => undefined,
          () => undefined,
        )
        return turno
      },
    )
    const descriptor = Object.getOwnPropertyDescriptor(navigator, 'locks')
    Object.defineProperty(navigator, 'locks', {
      configurable: true,
      value: { request: pedirBloqueo },
    })
    vi.stubGlobal(
      'Worker',
      class WorkerSimulado {
        terminate = vi.fn()
      },
    )
    motor.tiene.mockImplementation(async (modeloId: string) => motor.enCache.has(modeloId))
    motor.crear.mockImplementation(() => {
      llamadas += 1
      activas += 1
      maximoDeActivas = Math.max(maximoDeActivas, activas)
      if (llamadas === 1) {
        return new Promise((resolve) => {
          terminarPrimera = () => {
            motor.enCache.add(MODELO)
            activas -= 1
            resolve({})
          }
        })
      }
      activas -= 1
      return Promise.resolve({})
    })

    try {
      const primera = descargarModelo(MODELO, { bytesTotales: BYTES })
      const segunda = descargarModelo(MODELO, { bytesTotales: BYTES })
      await vi.waitFor(() => expect(motor.crear).toHaveBeenCalledOnce())

      terminarPrimera?.()
      await Promise.all([primera, segunda])

      expect(pedirBloqueo).toHaveBeenCalledTimes(2)
      expect(maximoDeActivas).toBe(1)
    } finally {
      if (descriptor === undefined) {
        Reflect.deleteProperty(navigator, 'locks')
      } else {
        Object.defineProperty(navigator, 'locks', descriptor)
      }
      vi.unstubAllGlobals()
    }
  })

  it('termina el worker, limpia la cache y acota los reintentos del timeout', async () => {
    vi.useFakeTimers()
    const crearWorker = vi.fn(
      class WorkerSimulado {
        terminate = vi.fn()
      },
    )
    const descriptor = Object.getOwnPropertyDescriptor(navigator, 'locks')
    Object.defineProperty(navigator, 'locks', {
      configurable: true,
      value: {
        request: async (_nombre: string, _opciones: unknown, tarea: () => Promise<unknown>) =>
          tarea(),
      },
    })
    vi.stubGlobal('Worker', crearWorker)
    motor.crear.mockImplementation(() => new Promise(() => {}))

    try {
      const descarga = descargarModelo(MODELO, {
        bytesTotales: BYTES,
        timeoutMs: 1000,
      })
      const resultado = descarga.catch((error: unknown) => error)
      await vi.advanceTimersByTimeAsync(0)
      expect(motor.crear).toHaveBeenCalledOnce()
      await vi.advanceTimersByTimeAsync(1000 * (REINTENTOS_DESCARGA + 1))
      expect(await resultado).toMatchObject({ codigo: 'timeout' })

      expect(crearWorker.mock.results[0]?.value.terminate).toHaveBeenCalledOnce()
      expect(motor.borrar).toHaveBeenCalledWith(MODELO)
      expect(motor.crear).toHaveBeenCalledTimes(REINTENTOS_DESCARGA + 1)
      expect(crearWorker).toHaveBeenCalledTimes(REINTENTOS_DESCARGA + 1)
      for (const resultadoWorker of crearWorker.mock.results) {
        expect(resultadoWorker.value.terminate).toHaveBeenCalledOnce()
      }
    } finally {
      vi.useRealTimers()
      if (descriptor === undefined) {
        Reflect.deleteProperty(navigator, 'locks')
      } else {
        Object.defineProperty(navigator, 'locks', descriptor)
      }
      vi.unstubAllGlobals()
    }
  })
})
