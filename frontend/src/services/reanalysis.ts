/**
 * Document reanalysis (HU-10).
 *
 * All frontend reanalysis decisions live here:
 *
 * 1. The **reasons** why a document cannot be reanalyzed, with their display
 *    text. The API returns a reason code; the interface provides the text.
 * 2. The **comparison** with the previous analysis: fields detected before
 *    and now, and risks that persist, are new, or have disappeared. The server
 *    calculates the comparison (ADR-49); this module only reads it.
 *
 * The comparison is **informational**: it does not block, revert, or change
 * the result (S8). It is therefore shown as a notice, not an error.
 */

/** A risk compared between the previous and current analyses. */
export interface RiesgoComparado {
  /** The risk key, unique within the analysis that produced it. */
  clave: string
  /** The risk title. */
  titulo: string
  /** Whether the risk data changed from the previous analysis. */
  datos_cambiaron: boolean
}

/** Comparison between the previous and current analyses. */
export interface ComparacionAnalisis {
  /** Number of fields detected in the previous analysis. */
  fields_detectados_anterior: number
  /** Number of fields detected in the current analysis. */
  fields_detectados_actual: number
  /** Number of fields lost compared with the previous analysis. */
  fields_perdidos: number
  /** Risks present in both analyses. */
  persisten: RiesgoComparado[]
  /** Risks present only in the current analysis. */
  nuevos: RiesgoComparado[]
  /** Risks present only in the previous analysis. */
  desaparecidos: RiesgoComparado[]
  /** Notice about fewer findings, as returned by the API. */
  aviso: string | null
  /** Warning about different templates, as returned by the API. */
  advertencia_plantilla: string | null
}

/** Whether reanalysis is possible and, if not, why. */
export interface EstadoReanalisis {
  /** Whether the document can be reanalyzed. */
  sePuede: boolean
  /** The display reason, or `null` when reanalysis is possible. */
  message: string | null
}

/**
 * Reasons a document cannot be reanalyzed, with their display text.
 *
 * These are the reason codes returned by the API. The display text explains
 * what happened and what the user can do.
 */
export const MOTIVOS_REANALISIS: Record<string, string> = {
  document_not_archived:
    'This document is not archived: the file has to be uploaded again to re-analyze it.',
  document_in_progress:
    'The document is being analyzed right now: wait until it finishes.',
  active_template_not_found:
    'The organization has no active template: there is nothing to re-analyze against.',
  document_without_analysis:
    'This document has no previous analysis to re-analyze.',
  template_unchanged:
    'The template did not change since the previous analysis: there is nothing to update.',
}

/** Display text for an unknown reason. */
const MOTIVO_DESCONOCIDO = 'This document cannot be re-analyzed right now.'

/** An API response object, read field by field. */
function record(datos: unknown): Record<string, unknown> {
  if (typeof datos !== 'object' || datos === null) {
    return {}
  }
  return datos as Record<string, unknown>
}

/** A number from an API resource; non-numeric values become zero. */
function numero(valor: unknown): number {
  return typeof valor === 'number' && Number.isFinite(valor) ? valor : 0
}

/** A string from an API resource; empty strings are not text. */
function texto(valor: unknown): string | null {
  return typeof valor === 'string' && valor.trim() !== '' ? valor : null
}

/** List of compared risks from an API resource. */
function risks(valor: unknown): RiesgoComparado[] {
  if (!Array.isArray(valor)) {
    return []
  }
  return valor.map((item) => {
    const fields = record(item)
    return {
      clave: typeof fields['key'] === 'string' ? fields['key'] : '',
      titulo: typeof fields['title'] === 'string' ? fields['title'] : '',
      datos_cambiaron: fields['datos_cambiaron'] === true,
    }
  })
}

/**
 * Get the display text for a reason.
 *
 * Known API codes have display text here. A reason returned as text is shown
 * as-is; the API explanation is not rewritten. Unknown codes are not exposed
 * directly to the user.
 */
export function getReanalysisReasonText(motivo: string | null): string | null {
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
 * Determine whether reanalysis is possible.
 *
 * The API says whether reanalysis is possible (`se_puede_reanalizar`) and why
 * not (`motivo`). Map these values to the screen state and display reason.
 */
export function evaluateReanalysis(datos: unknown): EstadoReanalisis {
  const recurso = record(datos)
  const sePuede = recurso['can_reanalyze'] === true
  if (sePuede) {
    return { sePuede: true, message: null }
  }
  const motivo = texto(recurso['motivo'])
  return {
    sePuede: false,
    message: getReanalysisReasonText(motivo) ?? MOTIVO_DESCONOCIDO,
  }
}

/**
 * Read the comparison with the previous analysis.
 *
 * The comparison comes from the analysis registration resource. If there is
 * no comparison (the document's first analysis), return `null` so nothing is
 * displayed.
 */
export function readAnalysisComparison(datos: unknown): ComparacionAnalisis | null {
  const recurso = record(datos)
  const comparacion = recurso['comparacion']
  if (typeof comparacion !== 'object' || comparacion === null) {
    return null
  }
  const fields = record(comparacion)
  return {
    fields_detectados_anterior: numero(fields['fields_detected_previous']),
    fields_detectados_actual: numero(fields['fields_detected_current']),
    fields_perdidos: numero(fields['fields_lost']),
    persisten: risks(fields['persisten']),
    nuevos: risks(fields['nuevos']),
    desaparecidos: risks(fields['desaparecidos']),
    aviso: texto(fields['aviso']),
    advertencia_plantilla: texto(fields['template_warning']),
  }
}
