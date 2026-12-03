import { describe, expect, it } from 'vitest'

import {
  REANALYSIS_REASONS,
  evaluateReanalysis,
  readAnalysisComparison,
  getReanalysisReasonText,
} from '@/services/reanalysis'

/**
 * Document reanalysis (HU-10).
 *
 * Verify frontend behavior: the display text for each reason and parsing of
 * the comparison returned by the API. The comparison is calculated by the
 * server (ADR-49); the frontend does not invent or rewrite it.
 */
describe('reanalysis', () => {
  it('maps each API reason to its display text', () => {
    expect(getReanalysisReasonText('document_not_archived')).toBe(
      'This document is not archived: the file has to be uploaded again to re-analyze it.',
    )
    expect(getReanalysisReasonText('document_in_progress')).toBe(
      'The document is being analyzed right now: wait until it finishes.',
    )
    expect(getReanalysisReasonText('active_template_not_found')).toBe(
      'The organization has no active template: there is nothing to re-analyze against.',
    )
    expect(getReanalysisReasonText('document_without_analysis')).toBe(
      'This document has no previous analysis to re-analyze.',
    )
    expect(getReanalysisReasonText('template_unchanged')).toBe(
      'The template did not change since the previous analysis: there is nothing to update.',
    )
  })

  it('does not invent a missing reason or expose an unknown code', () => {
    expect(getReanalysisReasonText(null)).toBeNull()
    expect(getReanalysisReasonText('   ')).toBeNull()
    expect(getReanalysisReasonText('unknown_reason')).toBe(
      'This document cannot be re-analyzed right now.',
    )
    // A reason returned as text is displayed as-is.
    expect(getReanalysisReasonText('The document is busy.')).toBe('The document is busy.')
  })

  it('reports reanalysis as available when the API allows it', () => {
    const status = evaluateReanalysis({ can_reanalyze: true, reason: null })
    expect(status.canReanalyze).toBe(true)
    expect(status.message).toBeNull()
  })

  it('reports reanalysis as unavailable with its display reason', () => {
    const status = evaluateReanalysis({
      can_reanalyze: false,
      reason: 'template_unchanged',
    })
    expect(status.canReanalyze).toBe(false)
    expect(status.message).toBe(REANALYSIS_REASONS['template_unchanged'])
  })

  it('uses generic display text when the reason is missing', () => {
    const status = evaluateReanalysis({ can_reanalyze: false, reason: null })
    expect(status.canReanalyze).toBe(false)
    expect(status.message).toBe('This document cannot be re-analyzed right now.')
  })

  it('reads the prior-analysis comparison returned by the API', () => {
    const comparison = readAnalysisComparison({
      document_id: 'd0c00000-0000-0000-0000-000000000000',
      comparison: {
        previous_fields: 5,
        current_fields: 3,
        lost_fields: 2,
        persisting: [{ key: 'r-a', title: 'Risk A', data_changed: false }],
        new: [{ key: 'r-c', title: 'Risk C', data_changed: false }],
        disappeared: [{ key: 'r-d', title: 'Risk D', data_changed: false }],
        notice: 'Reanalysis detected 2 fewer fields than the previous analysis.',
        template_warning: 'Templates differ.',
      },
    })

    expect(comparison).toEqual({
      previous_fields: 5,
      current_fields: 3,
      lost_fields: 2,
      persisting: [{ key: 'r-a', title: 'Risk A', data_changed: false }],
      new: [{ key: 'r-c', title: 'Risk C', data_changed: false }],
      disappeared: [{ key: 'r-d', title: 'Risk D', data_changed: false }],
      notice: 'Reanalysis detected 2 fewer fields than the previous analysis.',
      template_warning: 'Templates differ.',
    })
  })

  it('returns no comparison when the API has none', () => {
    expect(readAnalysisComparison({ document_id: 'd0c00000-0000-0000-0000-000000000000' })).toBeNull()
    expect(readAnalysisComparison({ comparison: null })).toBeNull()
    expect(readAnalysisComparison(null)).toBeNull()
  })

  it('defaults missing fields when reading an incomplete comparison', () => {
    const comparison = readAnalysisComparison({ comparison: { current_fields: 3 } })
    expect(comparison).toEqual({
      previous_fields: 0,
      current_fields: 3,
      lost_fields: 0,
      persisting: [],
      new: [],
      disappeared: [],
      notice: null,
      template_warning: null,
    })
  })
})
