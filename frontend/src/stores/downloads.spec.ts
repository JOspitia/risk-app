import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useDownloadsStore } from '@/stores/downloads'
import { mockWebllmCoordination } from '@/testing/mockWebllmBrowser'

/**
 * The model, simulated.
 *
 * A real download is hundreds of megabytes, so the model and the browser cache
 * are simulated here. What is tested is the **application logic**, which is
 * what decides what is cleared, what is retried, and what is reported.
 */
const model = vi.hoisted(() => ({
  cached: new Set<string>(),
  create: vi.fn(),
  remove: vi.fn(),
  has: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: model.create,
  hasModelInCache: model.has,
  deleteModelAllInfoInCache: model.remove,
}))

const MODEL = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const BYTES = 2200 * 1024 * 1024
let restoreCoordination: () => void

describe('useDownloadsStore', () => {
  beforeEach(() => {
    restoreCoordination = mockWebllmCoordination()
    setActivePinia(createPinia())
    model.cached.clear()
    model.create.mockReset()
    model.remove.mockReset()
    model.remove.mockResolvedValue(undefined)
    model.has.mockReset()
    model.has.mockImplementation(async (modelId: string) => model.cached.has(modelId))
  })

  afterEach(() => {
    restoreCoordination()
  })

  it('recognizes a cached model on a later visit without downloading it', async () => {
    // CA-07: check the cache before downloading; the second visit does not
    // download anything.
    model.cached.add(MODEL)
    const store = useDownloadsStore()

    await store.check(MODEL)

    expect(store.statusOf(MODEL).status).toBe('downloaded')
    expect(model.create).not.toHaveBeenCalled()
  })

  it('clears a partial download before retrying', async () => {
    // CA-08: a partial cache is unusable and is cleared before retrying.
    model.create
      .mockRejectedValueOnce(new Error('Failed to fetch'))
      .mockResolvedValueOnce({})
    const store = useDownloadsStore()

    await store.download(MODEL, BYTES)

    expect(store.statusOf(MODEL).status).toBe('downloaded')
    expect(model.remove).toHaveBeenCalledTimes(1)
    // Deletion happens **before** the second attempt.
    const removal = model.remove.mock.invocationCallOrder[0] ?? 0
    const secondAttempt = model.create.mock.invocationCallOrder[1] ?? 0
    expect(removal).toBeLessThan(secondAttempt)
  })

  it('shows a network error and clears the partial cache', async () => {
    // SP-03: cancel, show the error, and offer a retry.
    model.create.mockRejectedValue(new Error('Failed to fetch'))
    const store = useDownloadsStore()

    await store.download(MODEL, BYTES)

    const status = store.statusOf(MODEL)
    expect(status.status).toBe('error')
    expect(status.error?.code).toBe('network_error')
    expect(model.remove).toHaveBeenCalled()
  })

  it('cancels a download that exceeds the time limit with a clear message', async () => {
    // SP-04: the timeout cancels the download, and the message says so.
    model.create.mockImplementation(() => new Promise(() => {}))
    const store = useDownloadsStore()

    await store.download(MODEL, BYTES, 1000)

    const status = store.statusOf(MODEL)
    expect(status.status).toBe('error')
    expect(status.error?.code).toBe('timeout')
    expect(status.error?.message).toContain('minute')
  })

  it('reports required and available storage when space is insufficient', async () => {
    // SP-06: the message reports how much memory the model needs and how much is available.
    model.create.mockRejectedValue(new Error('QuotaExceededError: not enough space'))
    const store = useDownloadsStore()

    await store.download(MODEL, BYTES, undefined, 512)

    const status = store.statusOf(MODEL)
    expect(status.error?.code).toBe('insufficient_storage')
    expect(status.error?.message).toContain('2.2 GB')
    expect(status.error?.message).toContain('512 MB')
  })

  it('clears and downloads again when a cached model is corrupted', async () => {
    // SP-07: the model was cached but could not be initialized.
    model.has.mockResolvedValue(true)
    model.create
      .mockRejectedValueOnce(new Error('The parameter file could not be read'))
      .mockResolvedValueOnce({})
    const store = useDownloadsStore()

    await store.download(MODEL, BYTES)

    expect(store.statusOf(MODEL).status).toBe('downloaded')
    expect(model.create).toHaveBeenCalledTimes(2)
    expect(model.remove).toHaveBeenCalled()
  })
})
