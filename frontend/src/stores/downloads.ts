import { defineStore } from 'pinia'
import { ref } from 'vue'

import { pedirPersistencia } from '@/services/storage'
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
 * - `ausente`: not in the cache; it needs to be downloaded.
 * - `descargando`: currently downloading.
 * - `descargado`: cached and available offline (CA-07).
 * - `error`: the last attempt failed. The message explains why and what to do.
 */
export type EstadoDeUnModelo = 'ausente' | 'descargando' | 'descargado' | 'error'

/** Known state of a model on this device. */
export type EstadoModelo = {
  /** Current state. */
  status: EstadoDeUnModelo
  /** Percentage downloaded in the latest attempt. */
  porcentaje: number
  /** Number of bytes downloaded. */
  bytesDescargados: number
  /** Expected total number of bytes. */
  bytesTotales: number
  /** Seconds remaining at the latest progress update. */
  segundosRestantes: number | null
  /** Latest failure and its code. */
  error: { code: string; message: string } | null
  /**
   * The browser did not grant persistent storage.
   *
   * The model is still downloaded, but it may not survive closing the
   * browser (SP-05).
   */
  persistenciaDenegada: boolean
}

/** Initial state for a model. */
function statusVacio(): EstadoModelo {
  return {
    status: 'ausente',porcentaje: 0,
    bytesDescargados: 0,
    bytesTotales: 0,
    segundosRestantes: null,
    error: null,
    persistenciaDenegada: false,
  }
}

/** Converts a failure into information the UI can display. */
function aError(fallo: unknown): { code: string; message: string } {
  if (fallo instanceof EngineError) {
    return { code: fallo.code, message: fallo.message }
  }
  return {
    code: 'desconocido',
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
  const statuss = ref<Record<string, EstadoModelo>>({})

  /**
   * Gets the state of a model.
   *
   * If the model has not been checked yet, its initial state is created. An
   * unchecked model is **not considered downloaded** because its state is
   * unknown.
   */
  function statusDe(modeloId: string): EstadoModelo {
    const existente = statuss.value[modeloId]
    if (existente !== undefined) {
      return existente
    }
    const nuevo = statusVacio()
    statuss.value[modeloId] = nuevo
    return nuevo
  }

  /**
   * Checks whether the model is in the cache.
   *
   * This is a **local** operation and does not use the network. The model is
   * not downloaded again on a later visit, and the application works offline
   * (CA-07, CA-11).
   */
  async function comprobar(modeloId: string): Promise<void> {
    const enCache = await isModelCached(modeloId)
    const status = statusDe(modeloId)

    // Do not overwrite an active download or clear an error automatically:
    // keep the message until the issue is resolved (design system, section 12).
    if (status.status === 'descargando' || status.status === 'error') {
      return
    }

    status.status = enCache ? 'descargado' : 'ausente'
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
  async function descargar(
    modeloId: string,
    bytesTotales: number,
    timeoutMs: number = DOWNLOAD_TIMEOUT_MS,
    espacioLibreMb?: number,
  ): Promise<void> {
    const status = statusDe(modeloId)

    // CE-01: the button is disabled while downloading, and this guard also
    // prevents two simultaneous downloads of the same model.
    if (status.status === 'descargando') {
      return
    }

    status.status = 'descargando'
    status.porcentaje = 0
    status.bytesDescargados = 0
    status.bytesTotales = bytesTotales
    status.segundosRestantes = null
    status.error = null

    // This call originates from the click handler, as required by the browser
    // to grant persistent storage (CA-04).
    const persistido = await pedirPersistencia()
    status.persistenciaDenegada = !persistido

    try {
      const opciones = {
        bytesTotales,
        timeoutMs,
        ...(espacioLibreMb === undefined ? {} : { espacioLibreMb }),
        alProgresar: (progreso: {porcentaje: number
          bytesDescargados: number
          segundosRestantes: number | null
        }) => {
          status.porcentaje = progreso.porcentaje
          status.bytesDescargados = progreso.bytesDescargados
          status.segundosRestantes = progreso.segundosRestantes
        },
      }
      await downloadModel(modeloId, opciones)

      status.status = 'descargado'
      status.porcentaje = 100
      status.bytesDescargados = bytesTotales
      status.segundosRestantes = null
    } catch (fallo) {
      status.status = 'error'
      status.error = aError(fallo)
    }
  }

  /**
   * Deletes the model from this device and frees its storage (CA-10).
   *
   * Deletion clears the browser cache: weights, tokenizer, and WASM. The
   * model must be downloaded again next time, as intended (SP-09).
   */
  async function borrar(modeloId: string): Promise<void> {
    await deleteModelFromCache(modeloId)

    const status = statusDe(modeloId)
    status.status = 'ausente'
    status.porcentaje = 0
    status.bytesDescargados = 0
    status.segundosRestantes = null
    status.error = null
  }

  function limpiar(): void {
    statuss.value = {}
  }

  return {
    statuss,
    statusDe,
    comprobar,
    descargar,
    borrar,
    limpiar,
  }
})
