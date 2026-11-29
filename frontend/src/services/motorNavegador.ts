/** Velocidad supuesta para mostrar una estimación antes de la descarga. */
export const VELOCIDAD_ESTIMADA_MB_S = 5

/** Progreso de descarga que consume la interfaz. */
export type ProgresoDescarga = {
  porcentaje: number
  bytesDescargados: number
  bytesTotales: number
  segundosRestantes: number | null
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
