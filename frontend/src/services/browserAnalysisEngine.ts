/**
 * The model in the browser (HU-05).
 *
 * This is the **only** file that knows WebLLM. The rest of the application
 * talks to `downloadModel()`, `isModelCached()` and `deleteModelFromCache()`,
 * which do not depend on the specific model: if tomorrow the model is another
 * one, this file changes and the screen does not.
 *
 * **The module is loaded with a dynamic `import()`**: the model bundle weighs
 * hundreds of megabytes, and downloading it on every visit would make the
 * application unusable. The chunk goes out separately in the build
 * (`manualChunks` in `vite.config.ts`) and is only requested when someone is
 * going to use the model.
 *
 * **The weights go to the Cache API**, not to cookies: a cookie has a 4 KB
 * limit, and a model is gigabytes (CA-06). WebLLM writes to the browser cache;
 * this module does not write to `document.cookie` anywhere.
 */

import { bytesFromMegabytes } from '@/services/storage'
import { MAX_MODEL_SIZE_MB } from '@/services/capabilities'

/**
 * The maximum time of a download, in milliseconds (HU-05, section 4).
 *
 * Past that time the download is cancelled and retried. Ten minutes: above a
 * home connection, and below the patience of a person waiting.
 */
export const DOWNLOAD_TIMEOUT_MS = 600000

/**
 * How many retries a download that fails because of the network makes
 * (HU-05, section 4).
 *
 * Bounded on purpose: an infinite retry is an infinite download.
 */
export const DOWNLOAD_RETRIES = 2

/**
 * The connection speed assumed to calculate the estimated time
 * (HU-05, CA-03).
 *
 * It is an **assumption**, and the interface says so: the time shown before
 * starting comes from this figure, not from a measurement. During the
 * download, the remaining time is calculated with the **real** speed.
 */
export const ESTIMATED_DOWNLOAD_SPEED_MB_S = 5

/**
 * The codes of a model failure.
 *
 * They are machine-readable: the view decides with them, not with the text.
 * The text is for the person.
 */
export type EngineErrorCode =
  /** The browser cannot run the model (SP-01). */
  | 'no_webgpu'
  /** There is no space on the disk for the model (SP-06). */
  | 'insufficient_storage'
  /** The network failed (SP-03). */
  | 'network_error'
  /** The download exceeded the maximum time (SP-04). */
  | 'timeout'
  /** The model cache is damaged (SP-07). */
  | 'corrupt_cache'
  /** The model exceeds the strict download limit of HU-05. */
  | 'model_size_exceeds_limit'
  /** The browser does not offer a secure lock between tabs. */
  | 'cross_tab_lock_unsupported'
  /** The model is not in the WebLLM catalog (CE-05). */
  | 'unknown_model'
  /** A failure that cannot be classified. */
  | 'unknown_error'

/**
 * A model failure.
 *
 * The code is what the view decides with; the message is what the person
 * reads.
 */
export class EngineError extends Error {
  readonly code: EngineErrorCode

  constructor(code: EngineErrorCode, message: string) {
    super(message)
    this.name = 'EngineError'
    this.code = code
  }
}

/**
 * What WebLLM reports while loading the model.
 *
 * It is a copy of its report, not the package type: the file does not import
 * WebLLM statically, because the package is loaded with a dynamic `import()`.
 */
export type ProgressReport = {
  /** The percentage, from 0 to 100. */
  progress: number
  /** The seconds it has taken. */
  timeElapsed: number
  /** What the model is doing, in text. */
  text: string
}

/** The progress of a download, in the terms the interface understands. */
export type DownloadProgress = {
  /** The percentage, from 0 to 100. */
  percentage: number
  /** The bytes already downloaded. */
  downloadedBytes: number
  /** The bytes expected in total. */
  totalBytes: number
  /** The seconds remaining, if they can be calculated. */
  remainingSeconds: number | null
}

/** What the download needs to know. */
export type DownloadOptions = {
  /** The bytes expected in total. */
  totalBytes: number
  /** Called with every advance. */
  onProgress?: (progress: DownloadProgress) => void
  /** The maximum time. By default, `DOWNLOAD_TIMEOUT_MS`. */
  timeoutMs?: number
  /** Free space reported by the browser, in megabytes. */
  freeSpaceMb?: number
}

/** The shape of the WebLLM package that this module uses. */
type WebLLMEnginePackage = {
  CreateWebWorkerMLCEngine: (
    worker: Worker,
    modelId: string,
    configuration: {
      initProgressCallback?: (report: ProgressReport) => void
      logLevel?: string
    },
  ) => Promise<unknown>
  hasModelInCache: (modelId: string) => Promise<boolean>
  deleteModelAllInfoInCache: (modelId: string) => Promise<void>
}

/** The Web Lock shared by every tab of this origin. */
const ENGINE_LOCK = 'risk-app:webllm-engine'

function lockManager(): LockManager | undefined {
  return (navigator as Navigator & { locks?: LockManager }).locks
}

/**
 * Loads the model.
 *
 * The `import()` is dynamic on purpose: the model bundle must not enter the
 * first download of the application.
 */
async function loadEngine(): Promise<WebLLMEnginePackage> {
  return (await import('@mlc-ai/web-llm')) as unknown as WebLLMEnginePackage
}

/**
 * Says whether the model is already in the browser cache.
 *
 * It is a **local** operation: it does not use the network. That is why the
 * second visit works without a connection (CA-07, CA-11).
 */
export async function isModelCached(modelId: string): Promise<boolean> {
  const model = await loadEngine()
  return model.hasModelInCache(modelId).catch(() => false)
}

/**
 * Deletes the model from the browser cache.
 *
 * It deletes the weights, the tokenizer, the chat configuration and the wasm:
 * everything WebLLM stored for that model. That is what frees the space
 * (CA-10) and what cleans a half-finished cache (SP-03, CA-08).
 */
export async function deleteModelFromCache(modelId: string): Promise<void> {
  const model = await loadEngine()
  await model.deleteModelAllInfoInCache(modelId).catch(() => undefined)
}

/**
 * Translates the model report into the numbers the interface shows.
 *
 * WebLLM reports the percentage and the text; the **bytes** come from the text
 * ("... 200MB fetched") when they are there, and from the percentage when they
 * are not. The remaining time comes from what has elapsed and what is missing:
 * it is an **estimate**, and that is why it is shown as such.
 */
export function parseDownloadProgress(
  report: ProgressReport,
  totalBytes: number,
): DownloadProgress {
  const percentage = Math.max(0, Math.min(100, report.progress))

  const found = /([\d.]+)\s*MB\s+fetched/.exec(report.text)
  const value = found?.[1]
  const downloadedBytes =
    value === undefined
      ? Math.round((totalBytes * percentage) / 100)
      : Math.round(Number(value) * 1024 * 1024)

  const remainingSeconds =
    percentage > 0 && percentage < 100
      ? Math.round((report.timeElapsed / percentage) * (100 - percentage))
      : null

  return {
    percentage,
    downloadedBytes,
    totalBytes,
    remainingSeconds,
  }
}

/**
 * Translates a model failure into an error with a code.
 *
 * WebLLM does not expose error codes: only messages. The classification is by
 * message, and it is **on purpose**: a `catch` that swallows the error and
 * returns "something failed" leaves the person without knowing whether to
 * retry, change the model, or free space.
 *
 * `wasCached` distinguishes the SP-07 case: if the model was already in the
 * cache and cannot be initialized, the cache is damaged.
 */
export function classifyEngineError(
  failure: unknown,
  wasCached: boolean,
  totalBytes: number,
  freeSpaceMb?: number,
): EngineError {
  if (failure instanceof EngineError) {
    return failure
  }

  const message = failure instanceof Error ? failure.message : String(failure)

  if (/webgpu/i.test(message)) {
    return new EngineError(
      'no_webgpu',
      'This browser cannot run the engine on this device. Use Chrome or Edge on a desktop computer.',
    )
  }

  if (/model_list|Cannot find model record|model not found/i.test(message)) {
    return new EngineError(
      'unknown_model',
      'The chosen model does not exist in the engine catalog. Choose another model in the configuration.',
    )
  }

  if (/quota|not enough space|no space|disk full/i.test(message)) {
    const space =
      freeSpaceMb === undefined
        ? 'The browser does not report how much space is available.'
        : `The browser reports ${formatSize(bytesFromMegabytes(freeSpaceMb))} available.`
    return new EngineError(
      'insufficient_storage',
      `There is no space on this device for the model: ${formatSize(totalBytes)} are needed. ${space}`,
    )
  }

  if (/fetch|network|connection|ECONN|ETIMEDOUT/i.test(message)) {
    return new EngineError(
      'network_error',
      'The download was cut off by a connection problem. It can be retried.',
    )
  }

  if (wasCached) {
    return new EngineError(
      'corrupt_cache',
      'The model copy on this device is damaged. It was cleaned and has to be downloaded again.',
    )
  }

  return new EngineError(
    'unknown_error',
    'The model could not be prepared on this device. Check the connection and try again.',
  )
}

/**
 * Waits for a promise, but no longer than `timeoutMs`. On expiry, it terminates
 * the Web Worker before clearing the cache: that way the model cannot keep
 * writing after another attempt starts (SP-04, EC-03).
 */
async function withTimeout<T>(
  promise: Promise<T>,
  timeoutMs: number,
  onAbandon: () => Promise<void>,
): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined

  const timeout = new Promise<never>((_resolve, reject) => {
      timer = setTimeout(() => {
        void (async () => {
          try {
            await onAbandon()
          } finally {
            const minutes = Math.max(1, Math.round(timeoutMs / 60000))
            reject(
              new EngineError(
                'timeout',
                `The download exceeded the time limit (${minutes} ${minutes === 1 ? 'minute' : 'minutes'}). It can be retried.`,
              ),
            )
          }
        })()
    }, timeoutMs)
  })

  try {
    return await Promise.race([promise, timeout])
  } finally {
    if (timer !== undefined) {
      clearTimeout(timer)
    }
  }
}

/**
 * Leaves the model ready on this device.
 *
 * If the model is already in the cache, WebLLM loads it from there and
 * **downloads nothing** (CA-07). If it is not, it downloads it, with the
 * progress that is requested.
 *
 * On a failure:
 *
 * - **The half-finished cache is cleared** before retrying (SP-03, CA-08): a
 *   half-finished cache is useless and takes space.
 * - **A damaged cache is cleared and downloaded again** (SP-07).
 * - **A network failure is retried**, up to `DOWNLOAD_RETRIES` times
 *   (HU-05, section 4). The others are not retried: without WebGPU or without
 *   disk space, retrying is failing again.
 *
 * The timeout terminates the worker and clears the cache under the origin lock.
 * Then it retries up to the configured limit; the last failure is shown on the
 * screen (SP-04, EC-03).
 */
export async function downloadModel(
  modelId: string,options: DownloadOptions,
): Promise<void> {
  const limitInBytes = bytesFromMegabytes(MAX_MODEL_SIZE_MB)
  if (options.totalBytes > limitInBytes) {
    throw new EngineError(
      'model_size_exceeds_limit',
      `The model exceeds the ${MAX_MODEL_SIZE_MB} MB download limit. Choose a smaller one.`,
    )
  }

  const locks = lockManager()
  if (locks === undefined) {
    throw new EngineError(
      'cross_tab_lock_unsupported',
      'This browser cannot coordinate the download across tabs. Update the browser to continue.',
    )
  }

  const model = await loadEngine()
  const timeoutMs = options.timeoutMs ?? DOWNLOAD_TIMEOUT_MS

  await locks.request(ENGINE_LOCK, { mode: 'exclusive' }, async () => {
    // Check inside the lock: another tab may have completed the cache while
    // this one was waiting (EC-03).
    const wasCached = await model.hasModelInCache(modelId).catch(() => false)

    for (let attempt = 0; attempt <= DOWNLOAD_RETRIES; attempt += 1) {
      let worker: Worker | undefined
      let workerTerminated = false
      const terminateWorker = (): void => {
        if (worker !== undefined && !workerTerminated) {
          worker.terminate()
          workerTerminated = true
        }
      }
      try {
        worker = new Worker(new URL('./webllm.worker.ts', import.meta.url), {
          type: 'module',
        })
        const load = model.CreateWebWorkerMLCEngine(worker, modelId, {
          initProgressCallback: (report: ProgressReport) => {
            options.onProgress?.(parseDownloadProgress(report, options.totalBytes))
          },
          logLevel: 'WARN',
        })

        await withTimeout(load, timeoutMs, async () => {
          terminateWorker()
          await deleteModelFromCache(modelId)
        })
        terminateWorker()
        return
      } catch (failure) {
        terminateWorker()
        const error = classifyEngineError(
          failure,
          wasCached,
          options.totalBytes,
          options.freeSpaceMb,
        )

        // The timeout already terminated the worker and cleared the cache
        // before releasing the lock. Retries are bounded by the user story.
        if (error.code === 'timeout') {
          if (attempt < DOWNLOAD_RETRIES) {
            continue
          }
          throw error
        }

        // A partial cache is unusable: clear it before retrying.
        await deleteModelFromCache(modelId)

        const isRetried =
          (error.code === 'corrupt_cache' && attempt === 0) ||
          (error.code === 'network_error' && attempt < DOWNLOAD_RETRIES)

        if (!isRetried) {
          throw error
        }
      }
    }

    throw new EngineError(
      'unknown_error',
      'The model could not be prepared on this device. Check the connection and try again.',
    )
  })
}

/** The size of a model, in bytes, from the megabytes in the catalog. */
export function modelSizeInBytes(megabytes: number): number {
  return bytesFromMegabytes(megabytes)
}

/**
 * The size in words.
 *
 * The catalog does not carry the file size: it carries the estimated VRAM of
 * the model, which is the figure the HU uses as the download size ("2.2 GB"
 * for Llama 3.2 3B, which is 2200 MB in the catalog). The gigabyte is counted
 * in base 10, as in the HU, and the megabyte in base 2, as the bytes the model
 * reports.
 *
 * The size is shown as **approximate**, because it is: it is the memory the
 * model needs to run, not the exact file size.
 */
export function formatSize(bytes: number): string {
  const megabytes = bytes / (1024 * 1024)
  if (megabytes >= 1000) {
    return `${(megabytes / 1000).toFixed(1)} GB`
  }
  return `${Math.round(megabytes)} MB`
}

/**
 * Format the remaining time as text.
 *
 * `null` means the estimate is not available yet: remaining time is based on
 * measured speed, which is unavailable at the beginning of a download.
 */
export function formatRemainingTime(seconds: number | null): string {
  if (seconds === null) {
    return 'calculating the remaining time'
  }
  if (seconds < 60) {
    return 'less than a minute'
  }
  if (seconds < 3600) {
    const minutes = Math.round(seconds / 60)
    return `about ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}`
  }
  const hours = Math.round(seconds / 3600)
  return `about ${hours} ${hours === 1 ? 'hour' : 'hours'}`
}

/**
 * The time the download is expected to take, in seconds.
 *
 * It comes from the **assumed** speed (`ESTIMATED_DOWNLOAD_SPEED_MB_S`): before
 * starting there is no measurement, and a number without a basis would be a
 * lie.
 */
export function estimatedSeconds(bytes: number): number {
  return Math.round(bytes / (ESTIMATED_DOWNLOAD_SPEED_MB_S * 1024 * 1024))
}
