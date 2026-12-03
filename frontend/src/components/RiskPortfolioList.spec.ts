import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  listRisks: vi.fn(),
  listFollowUpRisks: vi.fn(),
  listAcceptedRisks: vi.fn(),
  getRisk: vi.fn(),
  updateRisk: vi.fn(),
  addRiskFollowUp: vi.fn(),
  replace: vi.fn(),
  routeQuery: {} as Record<string, string>,
}))

vi.mock('@/services/risks', () => ({
  listRisks: api.listRisks,
  listFollowUpRisks: api.listFollowUpRisks,
  listAcceptedRisks: api.listAcceptedRisks,
  getRisk: api.getRisk,
  updateRisk: api.updateRisk,
  addRiskFollowUp: api.addRiskFollowUp,
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ query: api.routeQuery }),
  useRouter: () => ({ replace: api.replace }),
}))
vi.mock('@/stores/permissions', () => ({
  usePermissionsStore: () => ({ has: (permission: string) => permission === 'risks.manage' }),
}))

import RiskPortfolioList from '@/components/RiskPortfolioList.vue'
import type { Risk } from '@/services/risks'

const risk = {
  id: '00000000-0000-0000-0000-000000000001',
  document_id: '00000000-0000-0000-0000-000000000002',
  document_name: 'informe.pdf',
  service: 'API',
  service_version: '2',
  evaluation_name: 'Pentest de prueba',
  default_owner_name: 'Owner de prueba',
  default_owner_email: null,
  analysis_id: null,
  key: 'key-opaca-estable',
  title: 'Hallazgo de prueba',
  description: 'Descripcion',
  confidence: 'alta',
  evidence: null,
  data: { code: 'C.1', puntaje: 9.1, severidad: 'Critical' },
  detected_in_analysis: true,
  status: 'open',
  assignee: null,
  target_date: null,
  decision: null,
  decision_at: null,
  notes: null,
  overdue: false,
  created_at: '2026-11-29T10:00:00Z',
  updated_at: '2026-11-29T10:00:00Z',
} satisfies Risk

describe('RiskPortfolioList', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.routeQuery = {}
    api.listRisks.mockResolvedValue({ items: [risk], page: 1, size: 20, total: 1 })
    api.listFollowUpRisks.mockResolvedValue([])
    api.listAcceptedRisks.mockResolvedValue([])
  })

  it('shows the business code without replacing the stable key, document, or management data', async () => {
    const wrapper = mount(RiskPortfolioList, { props: { mode: 'all' } })
    await flushPromises()

    expect(wrapper.text()).toContain('C.1')
    expect(wrapper.text()).toContain('Hallazgo de prueba')
    expect(wrapper.text()).toContain('API · v2')
    expect(wrapper.text()).toContain('Score · severity')
    expect(wrapper.text()).toContain('9.1 · Critical')
    expect(wrapper.text()).toContain('informe.pdf')
    expect(wrapper.text()).toContain('API · 2 — Pentest de prueba')
    expect(wrapper.text()).toContain('Open')
    expect(wrapper.text()).toContain('Unassigned')
    expect(api.listRisks).toHaveBeenCalledWith({ page: 1, size: 20 })
  })

  it('opens the requested vulnerability directly from the route', async () => {
    api.routeQuery = { risk_id: risk.id }
    api.getRisk.mockResolvedValue({ risk, history: [] })

    const wrapper = mount(RiskPortfolioList, { props: { mode: 'all' } })
    await flushPromises()

    expect(api.getRisk).toHaveBeenCalledWith(risk.id)
    expect(wrapper.get('[role="dialog"] h2').text()).toBe(risk.title)
  })

  it('shows the empty state for the acceptances queue', async () => {
    const wrapper = mount(RiskPortfolioList, { props: { mode: 'acceptances' } })
    await flushPromises()

    expect(api.listAcceptedRisks).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('No vulnerabilities to display')
  })

  it('groups acceptances by pentest and never displays the UUID key', async () => {
    api.listAcceptedRisks.mockResolvedValue([
      {
        ...risk,
        key: '12345678-1234-1234-1234-123456789012',
        data: {},
      },
    ])
    const wrapper = mount(RiskPortfolioList, { props: { mode: 'acceptances' } })
    await flushPromises()

    expect(wrapper.text()).toContain('API · 2 — Pentest de prueba')
    expect(wrapper.text()).toContain('Finding')
    expect(wrapper.text()).toContain('Hallazgo de prueba')
    expect(wrapper.text()).not.toContain('12345678-1234-1234-1234-123456789012')
  })

  it('loads the follow-up queue without rendering the general filters', async () => {
    const wrapper = mount(RiskPortfolioList, { props: { mode: 'follow-ups' } })
    await flushPromises()

    expect(api.listFollowUpRisks).toHaveBeenCalledOnce()
    expect(api.listRisks).not.toHaveBeenCalled()
    expect(wrapper.find('input').exists()).toBe(false)
  })
})
