import { bytesDeMegabytes } from '@/services/almacenamiento'

/** Velocidad supuesta para mostrar una estimación antes de la descarga. */
export const VELOCIDAD_ESTIMADA_MB_S = 5

export type CodigoErrorMotor =
  | 'sin_webgpu'
  | 'sin_espacio'
  | 'red'
  | 'timeout'
  | 'cache_invalida'
  | 'modelo_supera_limite'
  | 'sin_bloqueo'
  | 'modelo_desconocido'
  | 'desconocido'

export class ErrorMotor extends Error {
  readonly codigo: CodigoErrorMotor

  constructor(codigo: CodigoErrorMotor, mensaje: string) {
    super(mensaje)
    this.name = 'ErrorMotor'
    this.codigo = codigo
  }
}

export type ReporteDeProgreso = {
  progress: number
  timeElapsed: number
  text: string
}

/** Progreso de descarga que consume la interfaz. */
export type ProgresoDescarga = {
  porcentaje: number
  bytesDescargados: number
  bytesTotales: number
  segundosRestantes: number | null
}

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
  return { porcentaje, bytesDescargados, bytesTotales, segundosRestantes }
}

export function clasificarError(
  fallo: unknown,
  estabaEnCache: boolean,
  bytesTotales: number,
  espacioLibreMb?: number,
): ErrorMotor {
  if (fallo instanceof ErrorMotor) return fallo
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
    const espacio =
      espacioLibreMb === undefined
        ? 'El navegador no informa cuanto espacio hay disponible.'
        : `El navegador reporta ${formatoTamano(bytesDeMegabytes(espacioLibreMb))} disponibles.`
    return new ErrorMotor(
      'sin_espacio',
      `No hay espacio en el equipo para el modelo: hacen falta ${formatoTamano(bytesTotales)}. ${espacio}`,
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

/** El tamaño en palabras. */
export function formatoTamano(bytes: number): string {
  const megabytes = bytes / (1024 * 1024)
  if (megabytes >= 1000) {
    return `${(megabytes / 1000).toFixed(1)} GB`
  }
  return `${Math.round(megabytes)} MB`
}

/** El tiempo restante en palabras. */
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

/** Estima la duración inicial a partir de la velocidad supuesta. */
export function segundosEstimados(bytes: number): number {
  return Math.round(bytes / (VELOCIDAD_ESTIMADA_MB_S * 1024 * 1024))
}
