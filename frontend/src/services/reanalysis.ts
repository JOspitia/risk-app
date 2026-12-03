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
export interface ComparedRisk {
  /** The risk key, unique within the analysis that produced it. */
  key: string
  /** The risk title. */
  title: string
  /** Whether the risk data changed from the previous analysis. */
  data_changed: boolean
}

/** Comparison between the previous and current analyses. */
export interface AnalysisComparison {
  /** Number of fields detected in the previous analysis. */
  previous_fields: number
  /** Number of fields detected in the current analysis. */
  current_fields: number
  /** Number of fields lost compared with the previous analysis. */
  lost_fields: number
  /** Risks present in both analyses. */
  persisting: ComparedRisk[]
  /** Risks present only in the current analysis. */
  new: ComparedRisk[]
  /** Risks present only in the previous analysis. */
  disappeared: ComparedRisk[]
  /** Notice about fewer findings, as returned by the API. */
  notice: string | null
  /** Warning about different templates, as returned by the API. */
  template_warning: string | null
}

/** Whether reanalysis is possible and, if not, why. */
export interface ReanalysisStatus {
  /** Whether the document can be reanalyzed. */
  canReanalyze: boolean
  /** The display reason, or `null` when reanalysis is possible. */
  message: string | null
}

/**
 * Reasons a document cannot be reanalyzed, with their display text.
 *
 * These are the reason codes returned by the API. The display text explains
 * what happened and what the user can do.
 */
export const REANALYSIS_REASONS: Record<string, string> = {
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
const UNKNOWN_REASON = 'This document cannot be re-analyzed right now.'

/** An API response object, read field by field. */
function record(data: unknown): Record<string, unknown> {
  if (typeof data !== 'object' || data === null) {
    return {}
  }
  return data as Record<string, unknown>
}

/** A number from an API resource; non-numeric values become zero. */
function toNumber(value: unknown): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

/** A string from an API resource; empty strings are not text. */
function toText(value: unknown): string | null {
  return typeof value === 'string' && value.trim() !== '' ? value : null
}

/** List of compared risks from an API resource. */
function toRisks(value: unknown): ComparedRisk[] {
  if (!Array.isArray(value)) {
    return []
  }
  return value.map((item) => {
    const fields = record(item)
    return {
      key: typeof fields['key'] === 'string' ? fields['key'] : '',
      title: typeof fields['title'] === 'string' ? fields['title'] : '',
      data_changed: fields['data_changed'] === true,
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
export function getReanalysisReasonText(reason: string | null): string | null {
  if (reason === null || reason.trim() === '') {
    return null
  }
  const known = REANALYSIS_REASONS[reason]
  if (known !== undefined) {
    return known
  }
  return /^[a-z0-9_]+$/.test(reason) ? UNKNOWN_REASON : reason
}

/**
 * Determine whether reanalysis is possible.
 *
 * The API says whether reanalysis is possible (`can_reanalyze`) and why
 * not (`reason`). Map these values to the screen state and display reason.
 */
export function evaluateReanalysis(data: unknown): ReanalysisStatus {
  const resource = record(data)
  const canReanalyze = resource['can_reanalyze'] === true
  if (canReanalyze) {
    return { canReanalyze: true, message: null }
  }
  const reason = toText(resource['reason'])
  return {
    canReanalyze: false,
    message: getReanalysisReasonText(reason) ?? UNKNOWN_REASON,
  }
}

/**
 * Read the comparison with the previous analysis.
 *
 * The comparison comes from the analysis registration resource. If there is
 * no comparison (the document's first analysis), return `null` so nothing is
 * displayed.
 */
export function readAnalysisComparison(data: unknown): AnalysisComparison | null {
  const resource = record(data)
  const comparison = resource['comparison']
  if (typeof comparison !== 'object' || comparison === null) {
    return null
  }
  const fields = record(comparison)
  return {
    previous_fields: toNumber(fields['previous_fields']),
    current_fields: toNumber(fields['current_fields']),
    lost_fields: toNumber(fields['lost_fields']),
    persisting: toRisks(fields['persisting']),
    new: toRisks(fields['new']),
    disappeared: toRisks(fields['disappeared']),
    notice: toText(fields['notice']),
    template_warning: toText(fields['template_warning']),
  }
}
