/**
 * El almacenamiento del navegador.
 *
 * El modelo vive **en el equipo de la persona** (ADR-06). Lo que decide si
 * sobrevive al cierre del navegador es `navigator.storage.persist()`: sin el,
 * el navegador puede descartar la cache cuando le falta espacio, y el modelo
 * habria que descargarlo otra vez.
 *
 * **La persistencia se pide dentro de la interaccion** (CA-04): el navegador
 * solo concede el almacenamiento persistente cuando la llamada sale de un
 * manejador de evento. Por eso `pedirPersistencia()` se invoca desde el
 * manejador del boton de descarga, y no al cargar la pagina: pedirlo al
 * cargar es pedirlo sin que nadie haya hecho nada.
 *
 * Aqui vive **solo** el almacenamiento del navegador. Los pesos del modelo los
 * guarda WebLLM en la Cache API (CA-06): ni aqui ni en ningun otro lado se
 * escribe en `document.cookie`.
 */

/** El espacio que el navegador dice que hay. */
export type EspacioAlmacenamiento = {
  /** La cuota total del origen, en megabytes. */
  cuotaMb: number
  /** El espacio libre, en megabytes. */
  libreMb: number
}

/** Un megabyte en bytes. */
const BYTES_POR_MB = 1024 * 1024

/**
 * La parte del navegador que tiene almacenamiento.
 *
 * `navigator.storage` no existe en todos los navegadores (ni en el motor de
 * pruebas), y sus metodos pueden faltar. Por eso todo se comprueba antes de
 * llamar: **una deteccion que falla no puede impedir usar la pantalla**.
 */
type NavegadorConAlmacenamiento = {
  storage?: {
    persist?: () => Promise<boolean>
    persisted?: () => Promise<boolean>
    estimate?: () => Promise<{ quota?: number; usage?: number }>
  }
}

function almacenamiento(): NavegadorConAlmacenamiento['storage'] {
  return (navigator as unknown as NavegadorConAlmacenamiento).storage
}

/**
 * Pide que el navegador conserve el modelo al cerrar.
 *
 * Devuelve `true` cuando el navegador concede el almacenamiento persistente.
 * Un `false` no es un error: el modelo se descarga igual, pero no se
 * garantiza que sobreviva (SP-05).
 *
 * **Nunca lanza**: un navegador que no soporta `persist()` devuelve `false`.
 */
export function pedirPersistencia(): Promise<boolean> {
  const almacen = almacenamiento()
  if (almacen === undefined || typeof almacen.persist !== 'function') {
    return Promise.resolve(false)
  }
  return almacen.persist().catch(() => false)
}

/**
 * Dice si el navegador ya concede almacenamiento persistente.
 *
 * Sirve para avisar al volver: si el navegador lo denego antes y ahora lo
 * concede, la persona ya no tendra que descargarlo en cada sesion (SP-05,
 * CE-04).
 */
export function persistenciaConcedida(): Promise<boolean> {
  const almacen = almacenamiento()
  if (almacen === undefined || typeof almacen.persisted !== 'function') {
    return Promise.resolve(false)
  }
  return almacen.persisted().catch(() => false)
}

/**
 * El espacio disponible en el equipo.
 *
 * Viene de `navigator.storage.estimate()`, que es una **estimacion**: el
 * navegador no sabe cuanto espacio queda con exactitud. Cuando el navegador no
 * lo expone, se devuelve `null` y la interfaz no fala de espacio.
 *
 * **Nunca lanza.**
 */
export async function espacioDisponible(): Promise<EspacioAlmacenamiento | null> {
  const almacen = almacenamiento()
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

/** Los bytes de una cantidad de megabytes. */
export function bytesDeMegabytes(megabytes: number): number {
  return Math.round(megabytes * BYTES_POR_MB)
}
