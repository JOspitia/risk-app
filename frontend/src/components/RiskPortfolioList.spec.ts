import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  listRisks: vi.fn(),
  listFollowUpRisks: vi.fn(),
  listAcceptedRisks: vi.fn(),
  getRisk: vi.fn(),
  updateRisk: vi.fn(),
  addRiskFollowUp: vi.fn(),
  listRiskResponses: vi.fn(),
  uploadRiskResponse: vi.fn(),
  openRiskResponse: vi.fn(),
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
vi.mock('@/services/riskResponses', () => ({
  listRiskResponses: api.listRiskResponses,
  uploadRiskResponse: api.uploadRiskResponse,
  openRiskResponse: api.openRiskResponse,
}))

import RiskPortfolioList from '@/components/RiskPortfolioList.vue'
import type { Risk } from '@/services/risks'

const risk = {
  id: '00000000-0000-0000-0000-000000000001',
  document_id: '00000000-0000-0000-0000-000000000002',
  document_name: 'report.pdf',
  service: 'API',
  service_version: '2',
  evaluation_name: 'Test pentest',
  default_owner_name: 'Test owner',
  default_owner_email: null,
  analysis_id: null,
  key: 'opaque-stable-key',
  title: 'Test finding',
  description: 'Description',
  confidence: 'high',
  evidence: null,
  data: { code: 'C.1', score: 9.1, severity: 'Critical' },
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
    api.listRiskResponses.mockResolvedValue([])
  })

  it('shows only the key data in the table and leaves the detail to the vulnerability', async () => {
    const wrapper = mount(RiskPortfolioList, { props: { mode: 'all' } })
    await flushPromises()

    expect(wrapper.text()).toContain('C.1')
    expect(wrapper.text()).toContain('Test finding')
    expect(wrapper.text()).toContain('API · v2')
    expect(wrapper.text()).not.toContain('Score · severity')
    expect(wrapper.text()).not.toContain('9.1 · Critical')
    expect(wrapper.text()).not.toContain('report.pdf')
    expect(wrapper.find('details').attributes('open')).toBeUndefined()
    expect(wrapper.text()).toContain('API · 2 — Test pentest')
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

    expect(wrapper.text()).toContain('API · 2 — Test pentest')
    expect(wrapper.text()).toContain('Finding')
    expect(wrapper.text()).toContain('Test finding')
    expect(wrapper.text()).not.toContain('12345678-1234-1234-1234-123456789012')
  })

  it('names the remediation decision in the acceptances queue', async () => {
    api.listAcceptedRisks.mockResolvedValue([
      {
        ...risk,
        status: 'accepted',
        decision: 'remediation',
        decision_at: '2027-06-30',
      },
    ])
    const wrapper = mount(RiskPortfolioList, { props: { mode: 'acceptances' } })
    await flushPromises()

    expect(wrapper.text()).toContain('Remediation · 2027-06-30')
  })

  it('shows the acceptance PDF and offers uploading evidence without opening the detail', async () => {
    api.listAcceptedRisks.mockResolvedValue([
      {
        ...risk,
        status: 'accepted',
        decision: 'acceptance',
        decision_at: '2027-06-30',
      },
    ])
    api.listRiskResponses.mockResolvedValue([
      {
        id: 'file-1',
        file_name: 'risk-acceptance.pdf',
        file_path: 'user/risk/file.pdf',
        size_bytes: 1024,
        created_at: '2026-11-29T10:00:00Z',
      },
    ])
    const wrapper = mount(RiskPortfolioList, { props: { mode: 'acceptances' } })
    await flushPromises()

    expect(wrapper.text()).toContain('Acceptance · 2027-06-30')
    expect(wrapper.text()).toContain('risk-acceptance.pdf')
    expect(wrapper.text()).toContain('Add acceptance PDF')
    expect(wrapper.findAll('button').some((button) => button.text().includes('Add acceptance PDF'))).toBe(true)
    expect(wrapper.find('details').exists()).toBe(false)

    const input = wrapper.get('input[type="file"]')
    Object.defineProperty(input.element, 'files', {
      value: [new File(['%PDF-1.4'], 'new-acceptance.pdf', { type: 'application/pdf' })],
    })
    await input.trigger('change')
    await flushPromises()

    expect(api.uploadRiskResponse).toHaveBeenCalledWith(
      risk.id,
      expect.objectContaining({ name: 'new-acceptance.pdf' }),
    )
  })

  it('loads the follow-up queue without rendering the general filters', async () => {
    const wrapper = mount(RiskPortfolioList, { props: { mode: 'follow-ups' } })
    await flushPromises()

    expect(api.listFollowUpRisks).toHaveBeenCalledOnce()
    expect(api.listRisks).not.toHaveBeenCalled()
    expect(wrapper.find('input').exists()).toBe(false)
  })

  it('records a follow-up from the dialog without leaving the finding', async () => {
    api.routeQuery = { risk_id: risk.id }
    api.getRisk.mockResolvedValue({ risk, history: [] })
    api.addRiskFollowUp.mockResolvedValue({ id: 'history-1' })

    const wrapper = mount(RiskPortfolioList, { props: { mode: 'all' } })
    await flushPromises()

    const label = wrapper.findAll('label').find((item) => item.text() === 'Follow-up note')
    expect(label, 'The follow-up note field is missing from the dialog').toBeDefined()
    await wrapper.get(`#${label?.attributes('for')}`).setValue('Retested on staging.')

    const action = wrapper.findAll('button').find((item) => item.text() === 'Save follow-up')
    expect(action, 'The follow-up action is missing from the dialog').toBeDefined()
    await action?.trigger('click')
    await flushPromises()

    expect(api.addRiskFollowUp).toHaveBeenCalledWith(risk.id, 'Retested on staging.')
    // The finding is read again, so the new entry appears in its history.
    expect(api.getRisk).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('Follow-up recorded.')
  })
})
