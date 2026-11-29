/**
 * El reanálisis del documento (HU-10).
 *
 * Aquí vive lo que el frontend decide del reanálisis, en un solo lugar:
 *
 * 1. Los **motivos** por los que un documento no se puede reanalizar, con su
 *    texto en español. La API devuelve el motivo como un código; el texto lo
 *    dice la interfaz, porque la API no habla el idioma de la persona.
 * 2. La **comparación** con el análisis anterior: los campos detectados antes
 *    y ahora, los riesgos que persisten, los nuevos y los desaparecidos. La
 *    comparación la calcula el servidor (ADR-49); aquí solo se lee.
 *
 * La comparación es **informativa**: no bloquea, no revierte y no cambia el
 * resultado (S8). Por eso se muestra como un aviso y no como un error.
 */

/** Un riesgo comparado entre el análisis anterior y el nuevo. */
export interface RiesgoComparado {
  /** La clave del riesgo: la misma dentro del análisis que la produjo. */
  clave: string
  /** El título del riesgo. */
  titulo: string
  /** Los datos del riesgo cambiaron respecto del análisis anterior. */
  datos_cambiaron: boolean
}

/** La comparación entre el análisis anterior y el nuevo. */
export interface ComparacionAnalisis {
  /** Cuántos campos se detectaron en el análisis anterior. */
  campos_detectados_anterior: number
  /** Cuántos campos se detectaron en el análisis nuevo. */
  campos_detectados_actual: number
  /** Cuántos campos se perdieron respecto del análisis anterior. */
  campos_perdidos: number
  /** Los riesgos que están en los dos análisis. */
  persisten: RiesgoComparado[]
  /** Los riesgos que solo están en el análisis nuevo. */
  nuevos: RiesgoComparado[]
  /** Los riesgos que solo estaban en el análisis anterior. */
  desaparecidos: RiesgoComparado[]
  /** El aviso de la caida de hallazgos, tal como lo devuelve la API. */
  aviso: string | null
  /** La advertencia de plantillas distintas, tal como la devuelve la API. */
  advertencia_plantilla: string | null
}

/** La decisión sobre un reanálisis: si se puede y qué lo impide. */
export interface EstadoReanalisis {
  /** Se puede reanalizar el documento. */
  sePuede: boolean
  /** El motivo, en español. `null` cuando se puede. */
  mensaje: string | null
}

/**
 * Los motivos por los que no se puede reanalizar, con su texto.
 *
 * Son los que la API devuelve como código. El texto es el de la persona que
 * lee la pantalla: dice qué pasó y qué hacer.
 */
export const MOTIVOS_REANALISIS: Record<string, string> = {
  documento_no_archivado:
    'Este documento no está archivado: hay que volver a subir el archivo para reanalizarlo.',
  documento_en_proceso:
    'El documento se está analizando ahora mismo: espera a que termine.',
  sin_plantilla_activa:
    'La organización no tiene una plantilla activa: no hay contra qué reanalizar.',
  documento_sin_analisis:
    'Este documento no tiene un análisis anterior que reanalizar.',
  plantilla_sin_cambio:
    'La plantilla no cambió desde el análisis anterior: no hay nada que actualizar.',
}

/** El texto que se muestra cuando el motivo no se conoce. */
const MOTIVO_DESCONOCIDO = 'No se puede reanalizar este documento ahora mismo.'

/** Un objeto de la respuesta de la API, leído campo por campo. */
function registro(datos: unknown): Record<string, unknown> {
  if (typeof datos !== 'object' || datos === null) {
    return {}
  }
  return datos as Record<string, unknown>
}

/** Un número del recurso de la API. Lo que no es número, es cero. */
function numero(valor: unknown): number {
  return typeof valor === 'number' && Number.isFinite(valor) ? valor : 0
}

/** Un texto del recurso de la API. Lo vacío no es texto. */
function texto(valor: unknown): string | null {
  return typeof valor === 'string' && valor.trim() !== '' ? valor : null
}

/** La lista de riesgos comparados del recurso de la API. */
function riesgos(valor: unknown): RiesgoComparado[] {
  if (!Array.isArray(valor)) {
    return []
  }
  return valor.map((item) => {
    const campos = registro(item)
    return {
      clave: typeof campos['clave'] === 'string' ? campos['clave'] : '',
      titulo: typeof campos['titulo'] === 'string' ? campos['titulo'] : '',
      datos_cambiaron: campos['datos_cambiaron'] === true,
    }
  })
}

/**
 * El texto de un motivo.
 *
 * Los códigos que la API define tienen su texto aquí. Un motivo que llega
 * como texto se muestra tal cual: la explicación de la API no se reescribe.
 * Un código que no se conoce no se muestra crudo a la persona.
 */
export function textoDelMotivo(motivo: string | null): string | null {
  if (motivo === null || motivo.trim() === '') {
    return null
  }
  const conocido = MOTIVOS_REANALISIS[motivo]
  if (conocido !== undefined) {
    return conocido
  }
  return /^[a-z0-9_]+$/.test(motivo) ? MOTIVO_DESCONOCIDO : motivo
}

/**
 * La decisión sobre el reanálisis.
 *
 * La API dice si se puede (`se_puede_reanalizar`) y por qué no (`motivo`).
 * Aquí se traducen los dos a la decisión de la pantalla: se puede, o el
 * motivo en español.
 */
export function evaluarReanalisis(datos: unknown): EstadoReanalisis {
  const recurso = registro(datos)
  const sePuede = recurso['se_puede_reanalizar'] === true
  if (sePuede) {
    return { sePuede: true, mensaje: null }
  }
  const motivo = texto(recurso['motivo'])
  return {
    sePuede: false,
    mensaje: textoDelMotivo(motivo) ?? MOTIVO_DESCONOCIDO,
  }
}

/**
 * La comparación con el análisis anterior.
 *
 * Se lee del recurso que devuelve el registro del análisis. Si no hay
 * comparación (el primer análisis del documento), es `null`: no se muestra
 * nada.
 */
export function leerComparacion(datos: unknown): ComparacionAnalisis | null {
  const recurso = registro(datos)
  const comparacion = recurso['comparacion']
  if (typeof comparacion !== 'object' || comparacion === null) {
    return null
  }
  const campos = registro(comparacion)
  return {
    campos_detectados_anterior: numero(campos['campos_detectados_anterior']),
    campos_detectados_actual: numero(campos['campos_detectados_actual']),
    campos_perdidos: numero(campos['campos_perdidos']),
    persisten: riesgos(campos['persisten']),
    nuevos: riesgos(campos['nuevos']),
    desaparecidos: riesgos(campos['desaparecidos']),
    aviso: texto(campos['aviso']),
    advertencia_plantilla: texto(campos['advertencia_plantilla']),
  }
}
