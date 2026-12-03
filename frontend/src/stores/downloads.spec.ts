import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useDownloadsStore } from '@/stores/downloads'
import { mockWebllmCoordination } from '@/testing/mockWebllmBrowser'

/**
 * El model, simulado.
 *
 * La descarga real son cientos de megabytes: aqui se simula el model y la
 * cache del navegador. Lo que se prueba es la **logica de la aplicacion**,
 * que es la que decide que se limpia, que se reintenta y que se avisa.
 */
const model = vi.hoisted(() => ({
  enCache: new Set<string>(),
  crear: vi.fn(),
  borrar: vi.fn(),
  tiene: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: model.crear,
  hasModelInCache: model.tiene,
  deleteModelAllInfoInCache: model.borrar,
}))

const MODELO = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const BYTES = 2200 * 1024 * 1024
let restaurarCoordinacion: () => void

describe('useDownloadsStore', () => {
  beforeEach(() => {
    restaurarCoordinacion = mockWebllmCoordination()
    setActivePinia(createPinia())
    model.enCache.clear()
    model.crear.mockReset()
    model.borrar.mockReset()
    model.borrar.mockResolvedValue(undefined)
    model.tiene.mockReset()
    model.tiene.mockImplementation(async (modeloId: string) => model.enCache.has(modeloId))
  })

  afterEach(() => {
    restaurarCoordinacion()
  })

  it('recognizes a cached model on a later visit without downloading it', async () => {
    // CA-07: check the cache before downloading; the second visit does not
    // nothing is downloaded.
    model.enCache.add(MODELO)
    const store = useDownloadsStore()

    await store.comprobar(MODELO)

    expect(store.statusDe(MODELO).status).toBe('descargado')
    expect(model.crear).not.toHaveBeenCalled()
  })

  it('clears a partial download before retrying', async () => {
    // CA-08: a partial cache is unusable and is cleared before retrying.
    model.crear
      .mockRejectedValueOnce(new Error('Failed to fetch'))
      .mockResolvedValueOnce({})
    const store = useDownloadsStore()

    await store.descargar(MODELO, BYTES)

    expect(store.statusDe(MODELO).status).toBe('descargado')
    expect(model.borrar).toHaveBeenCalledTimes(1)
    // Deletion happens **before** the second attempt.
    const borrado = model.borrar.mock.invocationCallOrder[0] ?? 0
    const segundoIntento = model.crear.mock.invocationCallOrder[1] ?? 0
    expect(borrado).toBeLessThan(segundoIntento)
  })

  it('shows a network error and clears the partial cache', async () => {
    // SP-03: cancel, show the error, and offer a retry.
    model.crear.mockRejectedValue(new Error('Failed to fetch'))
    const store = useDownloadsStore()

    await store.descargar(MODELO, BYTES)

    const status = store.statusDe(MODELO)
    expect(status.status).toBe('error')
    expect(status.error?.code).toBe('network_error')
    expect(model.borrar).toHaveBeenCalled()
  })

  it('cancels a download that exceeds the time limit with a clear message', async () => {
    // SP-04: the timeout cancels the download, and the message says so.
    model.crear.mockImplementation(() => new Promise(() => {}))
    const store = useDownloadsStore()

    await store.descargar(MODELO, BYTES, 1000)

    const status = store.statusDe(MODELO)
    expect(status.status).toBe('error')
    expect(status.error?.code).toBe('timeout')
    expect(status.error?.message).toContain('minute')
  })

  it('reports required and available storage when space is insufficient', async () => {
    // SP-06: the message reports how much memory the model needs and how much is available.
    model.crear.mockRejectedValue(new Error('QuotaExceededError: not enough space'))
    const store = useDownloadsStore()

    await store.descargar(MODELO, BYTES, undefined, 512)

    const status = store.statusDe(MODELO)
    expect(status.error?.code).toBe('insufficient_storage')
    expect(status.error?.message).toContain('2.2 GB')
    expect(status.error?.message).toContain('512 MB')
  })

  it('clears and downloads again when a cached model is corrupted', async () => {
    // SP-07: the model was cached but could not be initialized.
    model.tiene.mockResolvedValue(true)
    model.crear
      .mockRejectedValueOnce(new Error('No se pudo leer el archivo de parametros'))
      .mockResolvedValueOnce({})
    const store = useDownloadsStore()

    await store.descargar(MODELO, BYTES)

    expect(store.statusDe(MODELO).status).toBe('descargado')
    expect(model.crear).toHaveBeenCalledTimes(2)
    expect(model.borrar).toHaveBeenCalled()
  })
})
