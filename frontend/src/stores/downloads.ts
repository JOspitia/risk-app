import { defineStore } from 'pinia'
import { ref } from 'vue'

import { requestPersistence } from '@/services/storage'
import {
  deleteModelFromCache,
  downloadModel,
  EngineError,
  isModelCached,
  DOWNLOAD_TIMEOUT_MS,
} from '@/services/browserAnalysisEngine'

/**
 * State of a model on this device.
 *
 * - `absent`: not in the cache; it needs to be downloaded.
 * - `downloading`: currently downloading.
 * - `downloaded`: cached and available offline (CA-07).
 * - `error`: the last attempt failed. The message explains why and what to do.
 */
export type ModelState = 'absent' | 'downloading' | 'downloaded' | 'error'

/** Known state of a model on this device. */
export type ModelStatus = {
  /** Current state. */
  status: ModelState
  /** Percentage downloaded in the latest attempt. */
  percentage: number
  /** Number of bytes downloaded. */
  downloadedBytes: number
  /** Expected total number of bytes. */
  totalBytes: number
  /** Seconds remaining at the latest progress update. */
  remainingSeconds: number | null
  /** Latest failure and its code. */
  error: { code: string; message: string } | null
  /**
   * The browser did not grant persistent storage.
   *
   * The model is still downloaded, but it may not survive closing the
   * browser (SP-05).
   */
  persistenceDenied: boolean
}

/** Initial state for a model. */
function emptyStatus(): ModelStatus {
  return {
    status: 'absent',percentage: 0,
    downloadedBytes: 0,
    totalBytes: 0,
    remainingSeconds: null,
    error: null,
    persistenceDenied: false,
  }
}

/** Converts a failure into information the UI can display. */
function toError(failure: unknown): { code: string; message: string } {
  if (failure instanceof EngineError) {
    return { code: failure.code, message: failure.message }
  }
  return {
    code: 'unknown',
    message:
      'The model could not be prepared on this device. Check the connection and try again.',
  }
}

/**
 * Model downloads (HU-05).
 *
 * Download state lives **in the browser**, not in the database: it describes
 * the user's device, not the project (HU-05, section 6).
 *
 * Model weights are stored in the **Cache API** (CA-06). Cookies are limited
 * to 4 KB, while a model takes gigabytes.
 */
export const useDownloadsStore = defineStore('downloads', () => {
  /** State for each model, keyed by identifier. */
  const statuses = ref<Record<string, ModelStatus>>({})

  /**
   * Gets the state of a model.
   *
   * If the model has not been checked yet, its initial state is created. An
   * unchecked model is **not considered downloaded** because its state is
   * unknown.
   */
  function statusOf(modelId: string): ModelStatus {
    const existing = statuses.value[modelId]
    if (existing !== undefined) {
      return existing
    }
    const created = emptyStatus()
    statuses.value[modelId] = created
    return created
  }

  /**
   * Checks whether the model is in the cache.
   *
   * This is a **local** operation and does not use the network. The model is
   * not downloaded again on a later visit, and the application works offline
   * (CA-07, CA-11).
   */
  async function check(modelId: string): Promise<void> {
    const cached = await isModelCached(modelId)
    const status = statusOf(modelId)

    // Do not overwrite an active download or clear an error automatically:
    // keep the message until the issue is resolved (design system, section 12).
    if (status.status === 'downloading' || status.status === 'error') {
      return
    }

    status.status = cached ? 'downloaded' : 'absent'
  }

  /**
   * Downloads the model and makes it available on this device.
   *
   * **Persistence is requested here, not when the page loads** (CA-04): the
   * browser grants persistent storage only when the call originates from an
   * event handler, and this function is called by the download button handler.
   *
   * On failure, state becomes `error` with the message and code. The partial
   * cache has already been cleared by the engine (SP-03, CA-08).
   *
   * `timeoutMs` is the maximum download duration. The default is the duration
   * specified by the HU (10 minutes).
   */
  async function download(
    modelId: string,
    totalBytes: number,
    timeoutMs: number = DOWNLOAD_TIMEOUT_MS,
    freeSpaceMb?: number,
  ): Promise<void> {
    const status = statusOf(modelId)

    // CE-01: the button is disabled while downloading, and this guard also
    // prevents two simultaneous downloads of the same model.
    if (status.status === 'downloading') {
      return
    }

    status.status = 'downloading'
    status.percentage = 0
    status.downloadedBytes = 0
    status.totalBytes = totalBytes
    status.remainingSeconds = null
    status.error = null

    // This call originates from the click handler, as required by the browser
    // to grant persistent storage (CA-04).
    const persisted = await requestPersistence()
    status.persistenceDenied = !persisted

    try {
      const options = {
        totalBytes,
        timeoutMs,
        ...(freeSpaceMb === undefined ? {} : { freeSpaceMb }),
        onProgress: (progress: {percentage: number
          downloadedBytes: number
          remainingSeconds: number | null
        }) => {
          status.percentage = progress.percentage
          status.downloadedBytes = progress.downloadedBytes
          status.remainingSeconds = progress.remainingSeconds
        },
      }
      await downloadModel(modelId, options)

      status.status = 'downloaded'
      status.percentage = 100
      status.downloadedBytes = totalBytes
      status.remainingSeconds = null
    } catch (failure) {
      status.status = 'error'
      status.error = toError(failure)
    }
  }

  /**
   * Deletes the model from this device and frees its storage (CA-10).
   *
   * Deletion clears the browser cache: weights, tokenizer, and WASM. The
   * model must be downloaded again next time, as intended (SP-09).
   */
  async function remove(modelId: string): Promise<void> {
    await deleteModelFromCache(modelId)

    const status = statusOf(modelId)
    status.status = 'absent'
    status.percentage = 0
    status.downloadedBytes = 0
    status.remainingSeconds = null
    status.error = null
  }

  function clear(): void {
    statuses.value = {}
  }

  return {
    statuses,
    statusOf,
    check,
    download,
    remove,
    clear,
  }
})
