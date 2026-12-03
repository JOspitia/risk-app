import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  downloadModel,
  DOWNLOAD_RETRIES,
} from '@/services/browserAnalysisEngine'
import { mockWebllmCoordination } from '@/testing/mockWebllmBrowser'

/**
 * El model, simulado.
 *
 * La descarga real son cientos de megabytes: aqui se simula el model y la
 * cache del navegador.
 */
const model = vi.hoisted(() => ({
  enCache: new Set<string>(),
  crear: vi.fn(),
  borrar: vi.fn(),
  tiene: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateMLCEngine: model.crear,
  CreateWebWorkerMLCEngine: model.crear,
  hasModelInCache: model.tiene,
  deleteModelAllInfoInCache: model.borrar,
}))

const MODELO = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const BYTES = 2200 * 1024 * 1024

/**
 * La raiz del code del frontend: el directorio `src`.
 *
 * Vitest corre con el directorio del proyecto como carpeta de trabajo, asi
 * que el code del frontend esta en `src` al lado de este archivo.
 */
const RAIZ = join(process.cwd(), 'src')

/** Los archivos de code del frontend, recursivamente. */
function archivosDeCodigo(directorio: string): string[] {
  const encontrados: string[] = []
  for (const entrada of readdirSync(directorio)) {
    const path = join(directorio, entrada)
    if (statSync(path).isDirectory()) {
      encontrados.push(...archivosDeCodigo(path))
      continue
    }
    if (/\.(ts|vue)$/.test(path)) {
      encontrados.push(path)
    }
  }
  return encontrados
}

/**
 * Los archivos que escriben en `document.cookie`.
 *
 * CA-06 lo que prohibe es guardar el modelo en cookies: una cookie tiene un
 * limite de 4 KB, y un modelo son gigabytes. El proyecto no usa cookies para
 * nada, asi que la comprobacion es de todo el code y no solo del modulo del
 * model: es mas fuerte, y es la que evita que el modelo se esconda en otro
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

describe('modelNavegador', () => {
  let restaurarCoordinacion: () => void

  beforeEach(() => {
    restaurarCoordinacion = mockWebllmCoordination()
    model.enCache.clear()
    model.crear.mockReset()
    model.borrar.mockReset()
    model.tiene.mockReset()
    model.tiene.mockResolvedValue(false)
    model.borrar.mockResolvedValue(undefined)
    model.crear.mockResolvedValue({})
  })

  it('stores model weights in the browser cache and never in cookies', async () => {
    // CA-06: WebLLM stores model weights in the Cache API.
    await downloadModel(MODELO, { bytesTotales: BYTES })

    // The browser cache stores the model.
    expect(model.tiene).toHaveBeenCalledWith(MODELO)
    expect(archivosQueEscribenCookies()).toEqual([])
    expect(document.cookie).toBe('')
  })

  afterEach(() => {
    restaurarCoordinacion()
  })

  it('rejects a model above the 3072 MB limit before loading WebLLM', async () => {
    await expect(
      downloadModel(MODELO, {
        bytesTotales: 3400 * 1024 * 1024,
      }),
    ).rejects.toMatchObject({ code: 'model_size_exceeds_limit' })
    expect(model.crear).not.toHaveBeenCalled()
  })

  it('uses an origin-wide exclusive lock to coordinate tabs', async () => {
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
      await downloadModel(MODELO, { bytesTotales: BYTES })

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

  it('waits for the active download before starting in another tab', async () => {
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
    model.tiene.mockImplementation(async (modeloId: string) => model.enCache.has(modeloId))
    model.crear.mockImplementation(() => {
      llamadas += 1
      activas += 1
      maximoDeActivas = Math.max(maximoDeActivas, activas)
      if (llamadas === 1) {
        return new Promise((resolve) => {
          terminarPrimera = () => {
            model.enCache.add(MODELO)
            activas -= 1
            resolve({})
          }
        })
      }
      activas -= 1
      return Promise.resolve({})
    })

    try {
      const primera = downloadModel(MODELO, { bytesTotales: BYTES })
      const segunda = downloadModel(MODELO, { bytesTotales: BYTES })
      await vi.waitFor(() => expect(model.crear).toHaveBeenCalledOnce())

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

  it('terminates the worker, clears the cache, and bounds timeout retries', async () => {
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
    model.crear.mockImplementation(() => new Promise(() => {}))

    try {
      const descarga = downloadModel(MODELO, {
        bytesTotales: BYTES,
        timeoutMs: 1000,
      })
      const resultado = descarga.catch((error: unknown) => error)
      await vi.advanceTimersByTimeAsync(0)
      expect(model.crear).toHaveBeenCalledOnce()
      await vi.advanceTimersByTimeAsync(1000 * (DOWNLOAD_RETRIES + 1))
      expect(await resultado).toMatchObject({ code: 'timeout' })

      expect(crearWorker.mock.results[0]?.value.terminate).toHaveBeenCalledOnce()
      expect(model.borrar).toHaveBeenCalledWith(MODELO)
      expect(model.crear).toHaveBeenCalledTimes(DOWNLOAD_RETRIES + 1)
      expect(crearWorker).toHaveBeenCalledTimes(DOWNLOAD_RETRIES + 1)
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
