/**
 * El model en el navegador (HU-05).
 *
 * Este es el **unico** archivo que conoce WebLLM. El resto de la aplicacion
 * habla con `downloadModel()`, `isModelCached()` y `deleteModelFromCache()`,
 * que no dependen del model concreto: si manana el model es otro, cambia este
 * archivo y no la pantalla.
 *
 * **El modulo se carga con `import()` dinamico**: el bundle del model pesa
 * cientos de megabytes, y bajarlo en cada visita haria la aplicacion
 * inutilizable. El chunk sale aparte en el build (`manualChunks` de
 * `vite.config.ts`) y solo se pide cuando alguien va a usar el model.
 *
 * **Los pesos van a la Cache API**, no a cookies: una cookie tiene un limite
 * de 4 KB, y un modelo son gigabytes (CA-06). WebLLM escribe en la cache del
 * navegador; este modulo no escribe en `document.cookie` en ningun lado.
 */

import { bytesDeMegabytes } from '@/services/storage'
import { TAMANO_MAXIMO_MODELO_MB } from '@/services/capabilities'

/**
 * El tiempo maximo de una descarga, en milisegundos (HU-05, seccion 4).
 *
 * Pasado ese tiempo la descarga se cancela y se reintenta. Son diez minutos:
 * por encima de una conexion de casa, y por debajo de la paciencia de una
 * persona que espera.
 */
export const DOWNLOAD_TIMEOUT_MS = 600000

/**
 * Cuantos reintentos hace una descarga que falla por red (HU-05, seccion 4).
 *
 * Acotados a proposito: un reintento infinito es una descarga infinita.
 */
export const DOWNLOAD_RETRIES = 2

/**
 * La velocidad de conexion que se supone para calcular el tiempo estimado
 * (HU-05, CA-03).
 *
 * Es un **supuesto**, y la interfaz lo dice: el tiempo que se muestra antes de
 * empezar sale de esta cifra, no de una medicion. Durante la descarga, el
 * tiempo restante se calcula con la velocidad **real**.
 */
export const ESTIMATED_DOWNLOAD_SPEED_MB_S = 5

/**
 * Los codes de una falla del model.
 *
 * Son legibles por maquina: la vista decide con el, no con el texto. El
 * texto es para la persona.
 */
export type EngineErrorCode =
  /** El navegador no puede ejecutar el model (SP-01). */
  | 'no_webgpu'
  /** No hay espacio en el disco para el modelo (SP-06). */
  | 'insufficient_storage'
  /** La red fallo (SP-03). */
  | 'network_error'
  /** La descarga supero el tiempo maximo (SP-04). */
  | 'timeout'
  /** La cache del modelo esta danada (SP-07). */
  | 'corrupt_cache'
  /** El modelo supera el limite estricto de descarga de la HU-05. */
  | 'model_size_exceeds_limit'
  /** El navegador no ofrece un bloqueo seguro entre pestanas. */
  | 'cross_tab_lock_unsupported'
  /** El modelo no esta en el roleCatalog de WebLLM (CE-05). */
  | 'unknown_model'
  /** Una falla que no se sabe clasificar. */
  | 'unknown_error'

/**
 * Una falla del model.
 *
 * El code es lo que la vista decide con; el message es lo que la persona
 * lee.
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
 * Lo que WebLLM reporta mientras carga el modelo.
 *
 * Es una copia de su reporte, y no el tipo del paquete: el archivo no importa
 * a WebLLM de forma estatica, porque el paquete se carga con `import()`
 * dinamico.
 */
export type ProgressReport = {
  /** El porcentaje, de 0 a 100. */
  progress: number
  /** Los segundos que lleva. */
  timeElapsed: number
  /** Lo que el model esta haciendo, en texto. */
  text: string
}

/** El avance de una descarga, en los terminos que la interfaz entiende. */
export type DownloadProgress = {
  /** El porcentaje, de 0 a 100. */
  porcentaje: number
  /** Los bytes que ya se descargaron. */
  bytesDescargados: number
  /** Los bytes que se esperan en total. */
  bytesTotales: number
  /** Los segundos que faltan, si se pueden calcular. */
  segundosRestantes: number | null
}

/** Lo que la descarga necesita saber. */
export type DownloadOptions = {
  /** Los bytes que se esperan en total. */
  bytesTotales: number
  /** Se llama con cada avance. */
  alProgresar?: (progreso: DownloadProgress) => void
  /** El tiempo maximo. Por defecto, `DOWNLOAD_TIMEOUT_MS`. */
  timeoutMs?: number
  /** Espacio libre que reporto el navegador, en megabytes. */
  espacioLibreMb?: number
}

/** La forma del paquete de WebLLM que este modulo usa. */
type MotorDeWebllm = {
  CreateWebWorkerMLCEngine: (
    worker: Worker,
    modeloId: string,
    configuracion: {
      initProgressCallback?: (reporte: ProgressReport) => void
      logLevel?: string
    },
  ) => Promise<unknown>
  hasModelInCache: (modeloId: string) => Promise<boolean>
  deleteModelAllInfoInCache: (modeloId: string) => Promise<void>
}

/** El Web Lock compartido por todas las pestanas de este origen. */
const BLOQUEO_MOTOR = 'risk-app:webllm-engine'

function gestorDeBloqueos(): LockManager | undefined {
  return (navigator as Navigator & { locks?: LockManager }).locks
}

/**
 * Carga el model.
 *
 * El `import()` es dinamico a proposito: el bundle del model no debe entrar en
 * la primera descarga de la aplicacion.
 */
async function cargarMotor(): Promise<MotorDeWebllm> {
  return (await import('@mlc-ai/web-llm')) as unknown as MotorDeWebllm
}

/**
 * Dice si el modelo ya esta en la cache del navegador.
 *
 * Es una operacion **local**: no usa la red. Por eso la segunda visita
 * funciona sin conexion (CA-07, CA-11).
 */
export async function isModelCached(modeloId: string): Promise<boolean> {
  const model = await cargarMotor()
  return model.hasModelInCache(modeloId).catch(() => false)
}

/**
 * Borra el modelo de la cache del navegador.
 *
 * Borra los pesos, el tokenizador, la configuracion del chat y el wasm: todo
 * lo que WebLLM guardo de ese modelo. Es lo que libera el espacio (CA-10) y
 * lo que limpia una cache a medias (SP-03, CA-08).
 */
export async function deleteModelFromCache(modeloId: string): Promise<void> {
  const model = await cargarMotor()
  await model.deleteModelAllInfoInCache(modeloId).catch(() => undefined)
}

/**
 * Traduce el reporte del model a los numeros que la interfaz muestra.
 *
 * WebLLM reporta el porcentaje y el texto; los **bytes** salen del texto
 * ("... 200MB fetched") cuando estan, y del porcentaje cuando no. El tiempo
 * restante sale de lo que lleva y lo que falta: es una **estimacion**, y por
 * eso se muestra como tal.
 */
export function parseDownloadProgress(
  reporte: ProgressReport,
  bytesTotales: number,
): DownloadProgress {
  const porcentaje = Math.max(0, Math.min(100, reporte.progress))

  const encontrado = /([\d.]+)\s*MB\s+fetched/.exec(reporte.text)
  const dato = encontrado?.[1]
  const bytesDescargados =
    dato === undefined
      ? Math.round((bytesTotales * porcentaje) / 100)
      : Math.round(Number(dato) * 1024 * 1024)

  const segundosRestantes =
    porcentaje > 0 && porcentaje < 100
      ? Math.round((reporte.timeElapsed / porcentaje) * (100 - porcentaje))
      : null

  return {
    porcentaje,
    bytesDescargados,
    bytesTotales,
    segundosRestantes,
  }
}

/**
 * Traduce una falla del model a un error con code.
 *
 * WebLLM no expone codes de error: solo messages. La clasificacion es por
 * message, y es **a proposito**: un `catch` que se traga el error y devuelve
 * "algo fallo" deja a la persona sin saber si reintentar, cambiar de modelo
 * o liberar espacio.
 *
 * `estabaEnCache` distingue el caso de SP-07: si el modelo ya estaba en la
 * cache y no se puede inicializar, la cache esta danada.
 */
export function classifyEngineError(
  fallo: unknown,
  estabaEnCache: boolean,
  bytesTotales: number,
  espacioLibreMb?: number,
): EngineError {
  if (fallo instanceof EngineError) {
    return fallo
  }

  const message = fallo instanceof Error ? fallo.message : String(fallo)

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
    const espacio =
      espacioLibreMb === undefined
        ? 'The browser does not report how much space is available.'
        : `The browser reports ${formatoTamano(bytesDeMegabytes(espacioLibreMb))} available.`
    return new EngineError(
      'insufficient_storage',
      `There is no space on this device for the model: ${formatoTamano(bytesTotales)} are needed. ${espacio}`,
    )
  }

  if (/fetch|network|connection|ECONN|ETIMEDOUT/i.test(message)) {
    return new EngineError(
      'network_error',
      'The download was cut off by a connection problem. It can be retried.',
    )
  }

  if (estabaEnCache) {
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
 * Espera una promesa, pero no mas de `timeoutMs`. Al vencer, termina el
 * Web Worker antes de borrar la cache: asi el model no puede seguir
 * escribiendo despues de que otro intento empiece (SP-04, EC-03).
 */
async function conTimeout<T>(
  promesa: Promise<T>,
  timeoutMs: number,
  alAbandonar: () => Promise<void>,
): Promise<T> {
  let temporizador: ReturnType<typeof setTimeout> | undefined

  const tiempo = new Promise<never>((_resolver, rechazar) => {
      temporizador = setTimeout(() => {
        void (async () => {
          try {
            await alAbandonar()
          } finally {
            const minutos = Math.max(1, Math.round(timeoutMs / 60000))
            rechazar(
              new EngineError(
                'timeout',
                `The download exceeded the time limit (${minutos} ${minutos === 1 ? 'minute' : 'minutes'}). It can be retried.`,
              ),
            )
          }
        })()
    }, timeoutMs)
  })

  try {
    return await Promise.race([promesa, tiempo])
  } finally {
    if (temporizador !== undefined) {
      clearTimeout(temporizador)
    }
  }
}

/**
 * Deja el modelo listo en este equipo.
 *
 * Si el modelo ya esta en la cache, WebLLM lo carga de ahi y **no descarga
 * nada** (CA-07). Si no esta, lo descarga, con el progreso que se le pida.
 *
 * Ante una falla:
 *
 * - **La cache a medias se limpia** antes de reintentar (SP-03, CA-08): una
 *   cache a medias no sirve y ocupa espacio.
 * - **Una cache danada se limpia y se vuelve a descargar** (SP-07).
 * - **Una falla de red se reintenta**, hasta `DOWNLOAD_RETRIES` veces
 *   (HU-05, seccion 4). Las demas no se reintentan: sin WebGPU o sin espacio
 *   en disco, reintentar es volver a fallar.
 *
 * El timeout termina el worker y limpia la cache bajo el bloqueo del origen.
 * Despues se reintenta hasta el limite configurado; el ultimo fallo se muestra
 * en la pantalla (SP-04, EC-03).
 */
export async function downloadModel(
  modeloId: string,opciones: DownloadOptions,
): Promise<void> {
  const limiteEnBytes = bytesDeMegabytes(TAMANO_MAXIMO_MODELO_MB)
  if (opciones.bytesTotales > limiteEnBytes) {
    throw new EngineError(
      'model_size_exceeds_limit',
      `The model exceeds the ${TAMANO_MAXIMO_MODELO_MB} MB download limit. Choose a smaller one.`,
    )
  }

  const locks = gestorDeBloqueos()
  if (locks === undefined) {
    throw new EngineError(
      'cross_tab_lock_unsupported',
      'This browser cannot coordinate the download across tabs. Update the browser to continue.',
    )
  }

  const model = await cargarMotor()
  const timeoutMs = opciones.timeoutMs ?? DOWNLOAD_TIMEOUT_MS

  await locks.request(BLOQUEO_MOTOR, { mode: 'exclusive' }, async () => {
    // Check inside the lock: another tab may have completed the cache while
    // this one was waiting (EC-03).
    const estabaEnCache = await model.hasModelInCache(modeloId).catch(() => false)

    for (let intento = 0; intento <= DOWNLOAD_RETRIES; intento += 1) {
      let worker: Worker | undefined
      let workerTerminado = false
      const terminarWorker = (): void => {
        if (worker !== undefined && !workerTerminado) {
          worker.terminate()
          workerTerminado = true
        }
      }
      try {
        worker = new Worker(new URL('./webllm.worker.ts', import.meta.url), {
          type: 'module',
        })
        const carga = model.CreateWebWorkerMLCEngine(worker, modeloId, {
          initProgressCallback: (reporte: ProgressReport) => {
            opciones.alProgresar?.(parseDownloadProgress(reporte, opciones.bytesTotales))
          },
          logLevel: 'WARN',
        })

        await conTimeout(carga, timeoutMs, async () => {
          terminarWorker()
          await deleteModelFromCache(modeloId)
        })
        terminarWorker()
        return
      } catch (fallo) {
        terminarWorker()
        const error = classifyEngineError(
          fallo,
          estabaEnCache,
          opciones.bytesTotales,
          opciones.espacioLibreMb,
        )

        // The timeout already terminated the worker and cleared the cache
        // before releasing the lock. Retries are bounded by the user story.
        if (error.code === 'timeout') {
          if (intento < DOWNLOAD_RETRIES) {
            continue
          }
          throw error
        }

        // A partial cache is unusable: clear it before retrying.
        await deleteModelFromCache(modeloId)

        const seReintenta =
          (error.code === 'corrupt_cache' && intento === 0) ||
          (error.code === 'network_error' && intento < DOWNLOAD_RETRIES)

        if (!seReintenta) {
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

/** El tamano de un modelo, en bytes, a partir de los megabytes del roleCatalog. */
export function bytesDeModelo(megabytes: number): number {
  return bytesDeMegabytes(megabytes)
}

/**
 * El tamano en palabras.
 *
 * El roleCatalog no trae el tamano del archivo: trae la VRAM estimada del
 * modelo, que es la cifra que la HU usa como tamano de la descarga ("2.2 GB"
 * para Llama 3.2 3B, que son 2200 MB en el roleCatalog). El gigabyte se cuenta
 * en base 10, como en la HU, y el megabyte en base 2, como los bytes que
 * reporta el model.
 *
 * El tamano se muestra como **aproximado**, porque lo es: es la memoria que
 * el modelo necesita para correr, no el tamano exacto del archivo.
 */
export function formatoTamano(bytes: number): string {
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
export function formatoTiempoRestante(segundos: number | null): string {
  if (segundos === null) {
    return 'calculating the remaining time'
  }
  if (segundos < 60) {
    return 'less than a minute'
  }
  if (segundos < 3600) {
    const minutes = Math.round(segundos / 60)
    return `about ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}`
  }
  const hours = Math.round(segundos / 3600)
  return `about ${hours} ${hours === 1 ? 'hour' : 'hours'}`
}

/**
 * El tiempo que se espera que tarde la descarga, en segundos.
 *
 * Sale de la velocidad **supuesta** (`ESTIMATED_DOWNLOAD_SPEED_MB_S`): antes de
 * empezar no hay ninguna medicion, y un numero sin base seria mentira.
 */
export function segundosEstimados(bytes: number): number {
  return Math.round(bytes / (ESTIMATED_DOWNLOAD_SPEED_MB_S * 1024 * 1024))
}
