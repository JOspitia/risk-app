import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  downloadModel,
  DOWNLOAD_RETRIES,
} from '@/services/browserAnalysisEngine'
import { mockWebllmCoordination } from '@/testing/mockWebllmBrowser'

/**
 * The model, simulated.
 *
 * A real download is hundreds of megabytes, so the model and the browser cache
 * are simulated here.
 */
const model = vi.hoisted(() => ({
  cached: new Set<string>(),
  create: vi.fn(),
  remove: vi.fn(),
  has: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateMLCEngine: model.create,
  CreateWebWorkerMLCEngine: model.create,
  hasModelInCache: model.has,
  deleteModelAllInfoInCache: model.remove,
}))

const MODEL = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const BYTES = 2200 * 1024 * 1024

/**
 * The root of the frontend code: the `src` directory.
 *
 * Vitest runs with the project directory as the working directory, so the
 * frontend code is in `src` next to this file.
 */
const ROOT = join(process.cwd(), 'src')

/** The frontend code files, recursively. */
function codeFiles(directory: string): string[] {
  const found: string[] = []
  for (const entry of readdirSync(directory)) {
    const path = join(directory, entry)
    if (statSync(path).isDirectory()) {
      found.push(...codeFiles(path))
      continue
    }
    if (/\.(ts|vue)$/.test(path)) {
      found.push(path)
    }
  }
  return found
}

/**
 * The files that write to `document.cookie`.
 *
 * What CA-06 forbids is storing the model in cookies: a cookie has a 4 KB
 * limit, and a model is gigabytes. The project does not use cookies for
 * anything, so the check covers all the code and not only the model module:
 * it is stronger, and it is what prevents the model from being hidden
 * somewhere else.
 */
function filesWritingCookies(): string[] {
  const writing: string[] = []
  for (const file of codeFiles(ROOT)) {
    const text = readFileSync(file, 'utf8')
    if (/document\s*\.\s*cookie\s*=/.test(text)) {
      writing.push(file)
    }
  }
  return writing
}

describe('browser model', () => {
  let restoreCoordination: () => void

  beforeEach(() => {
    restoreCoordination = mockWebllmCoordination()
    model.cached.clear()
    model.create.mockReset()
    model.remove.mockReset()
    model.has.mockReset()
    model.has.mockResolvedValue(false)
    model.remove.mockResolvedValue(undefined)
    model.create.mockResolvedValue({})
  })

  it('stores model weights in the browser cache and never in cookies', async () => {
    // CA-06: WebLLM stores model weights in the Cache API.
    await downloadModel(MODEL, { totalBytes: BYTES })

    // The browser cache stores the model.
    expect(model.has).toHaveBeenCalledWith(MODEL)
    expect(filesWritingCookies()).toEqual([])
    expect(document.cookie).toBe('')
  })

  afterEach(() => {
    restoreCoordination()
  })

  it('rejects a model above the 3072 MB limit before loading WebLLM', async () => {
    await expect(
      downloadModel(MODEL, {
        totalBytes: 3400 * 1024 * 1024,
      }),
    ).rejects.toMatchObject({ code: 'model_size_exceeds_limit' })
    expect(model.create).not.toHaveBeenCalled()
  })

  it('uses an origin-wide exclusive lock to coordinate tabs', async () => {
    const worker = { terminate: vi.fn() }
    const requestLock = vi.fn(
      async (_name: string, _options: { mode: string }, task: () => Promise<unknown>) =>
        task(),
    )
    const descriptor = Object.getOwnPropertyDescriptor(navigator, 'locks')
    Object.defineProperty(navigator, 'locks', {
      configurable: true,
      value: { request: requestLock },
    })
    vi.stubGlobal(
      'Worker',
      class SimulatedWorker {
        terminate = worker.terminate
      },
    )

    try {
      await downloadModel(MODEL, { totalBytes: BYTES })

      expect(requestLock).toHaveBeenCalledWith(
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
    let finishFirst: (() => void) | undefined
    let calls = 0
    let active = 0
    let maxActive = 0
    let queue = Promise.resolve()
    const requestLock = vi.fn(
      (_name: string, _options: { mode: string }, task: () => Promise<unknown>) => {
        const turn = queue.then(task)
        queue = turn.then(
          () => undefined,
          () => undefined,
        )
        return turn
      },
    )
    const descriptor = Object.getOwnPropertyDescriptor(navigator, 'locks')
    Object.defineProperty(navigator, 'locks', {
      configurable: true,
      value: { request: requestLock },
    })
    vi.stubGlobal(
      'Worker',
      class SimulatedWorker {
        terminate = vi.fn()
      },
    )
    model.has.mockImplementation(async (modelId: string) => model.cached.has(modelId))
    model.create.mockImplementation(() => {
      calls += 1
      active += 1
      maxActive = Math.max(maxActive, active)
      if (calls === 1) {
        return new Promise((resolve) => {
          finishFirst = () => {
            model.cached.add(MODEL)
            active -= 1
            resolve({})
          }
        })
      }
      active -= 1
      return Promise.resolve({})
    })

    try {
      const first = downloadModel(MODEL, { totalBytes: BYTES })
      const second = downloadModel(MODEL, { totalBytes: BYTES })
      await vi.waitFor(() => expect(model.create).toHaveBeenCalledOnce())

      finishFirst?.()
      await Promise.all([first, second])

      expect(requestLock).toHaveBeenCalledTimes(2)
      expect(maxActive).toBe(1)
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
    const createWorker = vi.fn(
      class SimulatedWorker {
        terminate = vi.fn()
      },
    )
    const descriptor = Object.getOwnPropertyDescriptor(navigator, 'locks')
    Object.defineProperty(navigator, 'locks', {
      configurable: true,
      value: {
        request: async (_name: string, _options: unknown, task: () => Promise<unknown>) =>
          task(),
      },
    })
    vi.stubGlobal('Worker', createWorker)
    model.create.mockImplementation(() => new Promise(() => {}))

    try {
      const download = downloadModel(MODEL, {
        totalBytes: BYTES,
        timeoutMs: 1000,
      })
      const result = download.catch((error: unknown) => error)
      await vi.advanceTimersByTimeAsync(0)
      expect(model.create).toHaveBeenCalledOnce()
      await vi.advanceTimersByTimeAsync(1000 * (DOWNLOAD_RETRIES + 1))
      expect(await result).toMatchObject({ code: 'timeout' })

      expect(createWorker.mock.results[0]?.value.terminate).toHaveBeenCalledOnce()
      expect(model.remove).toHaveBeenCalledWith(MODEL)
      expect(model.create).toHaveBeenCalledTimes(DOWNLOAD_RETRIES + 1)
      expect(createWorker).toHaveBeenCalledTimes(DOWNLOAD_RETRIES + 1)
      for (const workerResult of createWorker.mock.results) {
        expect(workerResult.value.terminate).toHaveBeenCalledOnce()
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
