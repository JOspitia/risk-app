import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ GET: vi.fn(), PUT: vi.fn() }))
vi.mock('@/api/client', () => ({
  apiClient: api,
  errorFromResponse: (_body: unknown, status: number) => new Error(`API ${status}`),
}))

import { getRiskSummary, listRisks, updateRisk } from '@/services/risks'

const risk = {
  id: 'risk-1', document_id: 'document-1', document_name: 'report.pdf', key: 'R-1', title: 'Finding',
  description: 'Details', confidence: 'high', evidence: null, status: 'open', assignee: null,
  target_date: null, decision: null, decision_at: null, notes: null,
  created_at: '2026-11-30T00:00:00Z', updated_at: '2026-11-30T00:00:00Z',
  analysis_id: null, data: {}, detected_in_analysis: true, overdue: false,
}

describe('risk API service', () => {
  beforeEach(() => vi.resetAllMocks())

  it('requests risks with English filters and returns English API resources', async () => {
    api.GET.mockResolvedValue({ response: { ok: true }, data: { data: [risk], page: 2, size: 10, total: 21 } })

    const result = await listRisks({ search: 'finding', status: 'open', service: 'payments', documentId: 'document-1', page: 2, size: 10 })

    expect(api.GET).toHaveBeenCalledWith('/api/v1/risks', { params: { query: {
      search: 'finding', status: 'open', service: 'payments', document_id: 'document-1', page: 2, size: 10,
    } } })
    expect(result.items[0]).toMatchObject({ document_id: 'document-1', key: 'R-1', title: 'Finding', status: 'open' })
    expect(result.total).toBe(21)
  })

  it('returns the English summary resource unchanged', async () => {
    const summary = {
      open: 1, overdue: 0, pending_follow_ups: 2, current_acceptances: 0,
      by_status: { open: 1 },
      by_pentest: [{
        document_id: 'document-1', document_name: 'report.pdf', due_date: null,
        evaluation_name: 'Assessment', owner: null, by_status: {}, service_version: '1',
        service: 'Payments', total_vulnerabilities: 1,
      }],
      requiring_attention: [risk],
    }
    api.GET.mockResolvedValue({ response: { ok: true }, data: { data: summary } })

    await expect(getRiskSummary()).resolves.toEqual(summary)
  })

  it('sends management changes using the English API contract', async () => {
    api.PUT.mockResolvedValue({ response: { ok: true }, data: { data: risk } })

    await updateRisk('risk-1', {
      status: 'accepted', assignee: 'owner@example.test', target_date: '2026-12-01',
      decision: 'acceptance', decision_at: '2026-12-01', notes: 'Approved',
    })

    expect(api.PUT).toHaveBeenCalledWith('/api/v1/risks/{risk_id}', {
      params: { path: { risk_id: 'risk-1' } },
      body: {
        status: 'accepted', assignee: 'owner@example.test', target_date: '2026-12-01',
        decision: 'acceptance', decision_at: '2026-12-01', notes: 'Approved',
      },
    })
  })
})
