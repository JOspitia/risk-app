/**
 * Browser storage.
 *
 * The model lives **on the user's device** (ADR-06). Whether it survives the
 * browser closing depends on `navigator.storage.persist()`: without it, the
 * browser may discard the cache when storage is low, and the model must be
 * downloaded again.
 *
 * **Persistence is requested during user interaction** (CA-04): the browser
 * only grants persistent storage when the call comes from an event handler.
 * Therefore, `pedirPersistencia()` is called from the download button handler,
 * not while loading the page.
 *
 * This module handles **only** browser storage. WebLLM stores model weights in
 * the Cache API (CA-06): neither this module nor any other code writes them to
 * `document.cookie`.
 */

/** Storage space reported by the browser. */
export type EspacioAlmacenamiento = {
  /** The origin's total quota, in megabytes. */
  cuotaMb: number
  /** Available space, in megabytes. */
  libreMb: number
}

/** One megabyte in bytes. */
const BYTES_POR_MB = 1024 * 1024

/**
 * The browser interface that exposes storage.
 *
 * `navigator.storage` is not available in every browser (or the test mock),
 * and some methods may be missing. Check everything before calling it: **a
 * failed capability check must not prevent using the screen**.
 */
type NavegadorConAlmacenamiento = {
  storage?: {
    persist?: () => Promise<boolean>
    persisted?: () => Promise<boolean>
    estimate?: () => Promise<{ quota?: number; usage?: number }>
  }
}

function storage(): NavegadorConAlmacenamiento['storage'] {
  return (navigator as unknown as NavegadorConAlmacenamiento).storage
}

/**
 * Ask the browser to preserve storage after closing.
 *
 * Returns `true` when the browser grants persistent storage. `false` is not an
 * error: the model is still downloaded, but its persistence is not guaranteed
 * (SP-05).
 *
 * **Never throws**: a browser without `persist()` support returns `false`.
 */
export function pedirPersistencia(): Promise<boolean> {
  const almacen = storage()
  if (almacen === undefined || typeof almacen.persist !== 'function') {
    return Promise.resolve(false)
  }
  return almacen.persist().catch(() => false)
}

/**
 * Check whether the browser currently grants persistent storage.
 *
 * Used to notify the user on return: if the browser denied it before but now
 * grants it, the user no longer has to download the model on every session
 * (SP-05, CE-04).
 */
export function persistenciaConcedida(): Promise<boolean> {
  const almacen = storage()
  if (almacen === undefined || typeof almacen.persisted !== 'function') {
    return Promise.resolve(false)
  }
  return almacen.persisted().catch(() => false)
}

/**
 * Get the available storage space on the device.
 *
 * `navigator.storage.estimate()` returns an **estimate**: the browser cannot
 * report the remaining space exactly. If the browser does not expose it,
 * return `null` and the interface does not mention storage space.
 *
 * **Never throws.**
 */
export async function espacioDisponible(): Promise<EspacioAlmacenamiento | null> {
  const almacen = storage()
  if (almacen === undefined || typeof almacen.estimate !== 'function') {
    return null
  }

  const estimacion = await almacen.estimate().catch(() => null)
  if (estimacion === null) {
    return null
  }

  const cuota = estimacion.quota ?? 0
  const uso = estimacion.usage ?? 0

  return {
    cuotaMb: Math.round(cuota / BYTES_POR_MB),
    libreMb: Math.max(0, Math.round((cuota - uso) / BYTES_POR_MB)),
  }
}

/** Convert megabytes to bytes. */
export function bytesDeMegabytes(megabytes: number): number {
  return Math.round(megabytes * BYTES_POR_MB)
}
