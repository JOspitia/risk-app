/**
 * El motor en el navegador (HU-05).
 *
 * Este es el **unico** archivo que conoce WebLLM. El resto de la aplicacion
 * habla con `descargarModelo()`, `modeloEnCache()` y `borrarModeloDeCache()`,
 * que no dependen del motor concreto: si manana el motor es otro, cambia este
 * archivo y no la pantalla.
 *
 * **El modulo se carga con `import()` dinamico**: el bundle del motor pesa
 * cientos de megabytes, y bajarlo en cada visita haria la aplicacion
 * inutilizable. El chunk sale aparte en el build (`manualChunks` de
 * `vite.config.ts`) y solo se pide cuando alguien va a usar el motor.
 *
 * **Los pesos van a la Cache API**, no a cookies: una cookie tiene un limite
 * de 4 KB, y un modelo son gigabytes (CA-06). WebLLM escribe en la cache del
 * navegador; este modulo no escribe en `document.cookie` en ningun lado.
 */

import { bytesDeMegabytes } from '@/services/almacenamiento'

/**
 * El tiempo maximo de una descarga, en milisegundos (HU-05, seccion 4).
 *
 * Pasado ese tiempo la descarga se cancela y se reintenta. Son diez minutos:
 * por encima de una conexion de casa, y por debajo de la paciencia de una
 * persona que espera.
 */
export const TIMEOUT_DESCARGA_MS = 600000

/**
 * Cuantos reintentos hace una descarga que falla por red (HU-05, seccion 4).
 *
 * Acotados a proposito: un reintento infinito es una descarga infinita.
 */
export const REINTENTOS_DESCARGA = 2

/**
 * La velocidad de conexion que se supone para calcular el tiempo estimado
 * (HU-05, CA-03).
 *
 * Es un **supuesto**, y la interfaz lo dice: el tiempo que se muestra antes de
 * empezar sale de esta cifra, no de una medicion. Durante la descarga, el
 * tiempo restante se calcula con la velocidad **real**.
 */
export const VELOCIDAD_ESTIMADA_MB_S = 5

/**
 * Los codigos de una falla del motor.
 *
 * Son legibles por maquina: la vista decide con el, no con el texto. El
 * texto es para la persona.
 */
export type CodigoErrorMotor =
  /** El navegador no puede ejecutar el motor (SP-01). */
  | 'sin_webgpu'
  /** No hay espacio en el disco para el modelo (SP-06). */
  | 'sin_espacio'
  /** La red fallo (SP-03). */
  | 'red'
  /** La descarga supero el tiempo maximo (SP-04). */
  | 'timeout'
  /** La cache del modelo esta danada (SP-07). */
  | 'cache_invalida'
  /** El modelo no esta en el catalogo de WebLLM (CE-05). */
  | 'modelo_desconocido'
  /** Una falla que no se sabe clasificar. */
  | 'desconocido'

/**
 * Una falla del motor.
 *
 * El codigo es lo que la vista decide con; el mensaje es lo que la persona
 * lee.
 */
export class ErrorMotor extends Error {
  readonly codigo: CodigoErrorMotor

  constructor(codigo: CodigoErrorMotor, mensaje: string) {
    super(mensaje)
    this.name = 'ErrorMotor'
    this.codigo = codigo
  }
}

/**
 * Lo que WebLLM reporta mientras carga el modelo.
 *
 * Es una copia de su reporte, y no el tipo del paquete: el archivo no importa
 * a WebLLM de forma estatica, porque el paquete se carga con `import()`
 * dinamico.
 */
export type ReporteDeProgreso = {
  /** El porcentaje, de 0 a 100. */
  progress: number
  /** Los segundos que lleva. */
  timeElapsed: number
  /** Lo que el motor esta haciendo, en texto. */
  text: string
}

/** El avance de una descarga, en los terminos que la interfaz entiende. */
export type ProgresoDescarga = {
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
export type OpcionesDescarga = {
  /** Los bytes que se esperan en total. */
  bytesTotales: number
  /** Se llama con cada avance. */
  alProgresar?: (progreso: ProgresoDescarga) => void
  /** El tiempo maximo. Por defecto, `TIMEOUT_DESCARGA_MS`. */
  timeoutMs?: number
}

/** La forma del paquete de WebLLM que este modulo usa. */
type MotorDeWebllm = {
  CreateMLCEngine: (
    modeloId: string,
    configuracion: {
      initProgressCallback?: (reporte: ReporteDeProgreso) => void
      logLevel?: string
    },
  ) => Promise<unknown>
  hasModelInCache: (modeloId: string) => Promise<boolean>
  deleteModelAllInfoInCache: (modeloId: string) => Promise<void>
}

/**
 * Carga el motor.
 *
 * El `import()` es dinamico a proposito: el bundle del motor no debe entrar en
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
export async function modeloEnCache(modeloId: string): Promise<boolean> {
  const motor = await cargarMotor()
  return motor.hasModelInCache(modeloId).catch(() => false)
}

/**
 * Borra el modelo de la cache del navegador.
 *
 * Borra los pesos, el tokenizador, la configuracion del chat y el wasm: todo
 * lo que WebLLM guardo de ese modelo. Es lo que libera el espacio (CA-10) y
 * lo que limpia una cache a medias (SP-03, CA-08).
 */
export async function borrarModeloDeCache(modeloId: string): Promise<void> {
  const motor = await cargarMotor()
  await motor.deleteModelAllInfoInCache(modeloId).catch(() => undefined)
}

/**
 * Traduce el reporte del motor a los numeros que la interfaz muestra.
 *
 * WebLLM reporta el porcentaje y el texto; los **bytes** salen del texto
 * ("... 200MB fetched") cuando estan, y del porcentaje cuando no. El tiempo
 * restante sale de lo que lleva y lo que falta: es una **estimacion**, y por
 * eso se muestra como tal.
 */
export function interpretarProgreso(
  reporte: ReporteDeProgreso,
  bytesTotales: number,
): ProgresoDescarga {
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
 * Traduce una falla del motor a un error con codigo.
 *
 * WebLLM no expone codigos de error: solo mensajes. La clasificacion es por
 * mensaje, y es **a proposito**: un `catch` que se traga el error y devuelve
 * "algo fallo" deja a la persona sin saber si reintentar, cambiar de modelo
 * o liberar espacio.
 *
 * `estabaEnCache` distingue el caso de SP-07: si el modelo ya estaba en la
 * cache y no se puede inicializar, la cache esta danada.
 */
export function clasificarError(
  fallo: unknown,
  estabaEnCache: boolean,
  bytesTotales: number,
): ErrorMotor {
  if (fallo instanceof ErrorMotor) {
    return fallo
  }

  const mensaje = fallo instanceof Error ? fallo.message : String(fallo)

  if (/webgpu/i.test(mensaje)) {
    return new ErrorMotor(
      'sin_webgpu',
      'Este navegador no puede ejecutar el motor en el equipo. Use Chrome o Edge en un computador de escritorio.',
    )
  }

  if (/model_list|Cannot find model record|model not found/i.test(mensaje)) {
    return new ErrorMotor(
      'modelo_desconocido',
      'El modelo elegido no existe en el catalogo del motor. Elija otro modelo en la configuracion.',
    )
  }

  if (/quota|not enough space|no space|disk full/i.test(mensaje)) {
    return new ErrorMotor(
      'sin_espacio',
      `No hay espacio en el equipo para el modelo: hacen falta ${formatoTamano(bytesTotales)} y el navegador no tiene mas.`,
    )
  }

  if (/fetch|network|connection|ECONN|ETIMEDOUT/i.test(mensaje)) {
    return new ErrorMotor(
      'red',
      'La descarga se corto por un problema de conexion. Se puede reintentar.',
    )
  }

  if (estabaEnCache) {
    return new ErrorMotor(
      'cache_invalida',
      'La copia del modelo en este equipo esta danada. Se limpio y hay que descargarlo otra vez.',
    )
  }

  return new ErrorMotor(
    'desconocido',
    'No se pudo preparar el modelo en este equipo. Revise la conexion e intentelo de nuevo.',
  )
}

/**
 * Espera una promesa, pero no mas de `timeoutMs`.
 *
 * Al vencerse, la descarga **sigue corriendo por debajo**: WebLLM no expone
 * una forma de cancelarla. Por eso, cuando la descarga abandonada **falla**,
 * se limpia la cache despues (SP-04, CE-02): si no, quedaria una cache a
 * medias ocupando gigabytes. Si la descarga abandonada **termina bien**, el
 * modelo queda guardado y no se borra: descargar medio gigabyte para tirar el
 * trabajo despues seria peor que un aviso.
 */
async function conTimeout<T>(
  promesa: Promise<T>,
  timeoutMs: number,
  alAbandonar: () => Promise<void>,
): Promise<T> {
  let temporizador: ReturnType<typeof setTimeout> | undefined

  const tiempo = new Promise<never>((_resolver, rechazar) => {
    temporizador = setTimeout(() => {
      void promesa.then(
        () => undefined,
        () => alAbandonar(),
      )
      const minutos = Math.max(1, Math.round(timeoutMs / 60000))
      rechazar(
        new ErrorMotor(
          'timeout',
          `La descarga supero el tiempo limite (${minutos} ${minutos === 1 ? 'minuto' : 'minutos'}) y se cancelo. Se puede reintentar.`,
        ),
      )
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
 * - **Una falla de red se reintenta**, hasta `REINTENTOS_DESCARGA` veces
 *   (HU-05, seccion 4). Las demas no se reintentan: sin WebGPU o sin espacio
 *   en disco, reintentar es volver a fallar.
 *
 * **El tiempo agotado no se reintenta solo**: la descarga abandonada sigue
 * corriendo por debajo, y WebLLM no admite dos motores a la vez en el mismo
 * origen (EC-03). El error sale en la pantalla y el reintento lo decide la
 * persona (SP-04).
 */
export async function descargarModelo(
  modeloId: string,
  opciones: OpcionesDescarga,
): Promise<void> {
  const motor = await cargarMotor()
  const timeoutMs = opciones.timeoutMs ?? TIMEOUT_DESCARGA_MS

  // Si el modelo ya estaba en la cache y no se puede inicializar, la cache
  // esta danada (SP-07).
  const estabaEnCache = await motor.hasModelInCache(modeloId).catch(() => false)

  for (let intento = 0; intento <= REINTENTOS_DESCARGA; intento += 1) {
    try {
      const carga = motor.CreateMLCEngine(modeloId, {
        initProgressCallback: (reporte: ReporteDeProgreso) => {
          opciones.alProgresar?.(interpretarProgreso(reporte, opciones.bytesTotales))
        },
        logLevel: 'WARN',
      })

      await conTimeout(carga, timeoutMs, async () => {
        await borrarModeloDeCache(modeloId)
      })
      return
    } catch (fallo) {
      const error = clasificarError(fallo, estabaEnCache, opciones.bytesTotales)

      // Una cache a medias no sirve: se limpia siempre antes de reintentar
      // (SP-03, CA-08).
      await borrarModeloDeCache(modeloId)

      const seReintenta =
        (error.codigo === 'cache_invalida' && intento === 0) ||
        (error.codigo === 'red' && intento < REINTENTOS_DESCARGA)

      if (!seReintenta) {
        throw error
      }
    }
  }

  throw new ErrorMotor(
    'desconocido',
    'No se pudo preparar el modelo en este equipo. Revise la conexion e intentelo de nuevo.',
  )
}

/** El tamano de un modelo, en bytes, a partir de los megabytes del catalogo. */
export function bytesDeModelo(megabytes: number): number {
  return bytesDeMegabytes(megabytes)
}

/**
 * El tamano en palabras.
 *
 * El catalogo no trae el tamano del archivo: trae la VRAM estimada del
 * modelo, que es la cifra que la HU usa como tamano de la descarga ("2.2 GB"
 * para Llama 3.2 3B, que son 2200 MB en el catalogo). El gigabyte se cuenta
 * en base 10, como en la HU, y el megabyte en base 2, como los bytes que
 * reporta el motor.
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
 * El tiempo que falta, en palabras.
 *
 * `null` es "todavia no se sabe": el tiempo restante se calcula con la
 * velocidad medida, y al principio de la descarga todavia no hay nada medido.
 */
export function formatoTiempoRestante(segundos: number | null): string {
  if (segundos === null) {
    return 'calculando el tiempo restante'
  }
  if (segundos < 60) {
    return 'menos de un minuto'
  }
  if (segundos < 3600) {
    const minutos = Math.round(segundos / 60)
    return `unos ${minutos} ${minutos === 1 ? 'minuto' : 'minutos'}`
  }
  const horas = Math.round(segundos / 3600)
  return `unas ${horas} ${horas === 1 ? 'hora' : 'horas'}`
}

/**
 * El tiempo que se espera que tarde la descarga, en segundos.
 *
 * Sale de la velocidad **supuesta** (`VELOCIDAD_ESTIMADA_MB_S`): antes de
 * empezar no hay ninguna medicion, y un numero sin base seria mentira.
 */
export function segundosEstimados(bytes: number): number {
  return Math.round(bytes / (VELOCIDAD_ESTIMADA_MB_S * 1024 * 1024))
}
