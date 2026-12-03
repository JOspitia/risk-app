import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

const summary = vi.hoisted(() => vi.fn())

vi.mock('@/services/risks', () => ({
  getRiskSummary: summary,
  listRisks: vi.fn(async () => ({ items: [], page: 1, size: 100, total: 0 })),
}))

import RiskSummaryView from '@/views/RiskSummaryView.vue'
import type { Risk } from '@/services/risks'

const riskBase = {
  id: 'risk-1',
  document_id: 'document-1',
  document_name: 'pentest.pdf',
  service: 'Payments API',
  service_version: '2.1',
  evaluation_name: 'Payments API assessment',
  default_owner_name: 'Service owner',
  default_owner_email: null,
  pentest_due_date: null,
  analysis_id: null,
  key: 'C.1',
  title: 'Authorization issue',
  description: null,
  confidence: null,
  evidence: null,
  data: { code: 'C.1' },
  detected_in_analysis: true,
  status: 'in_remediation',
  assignee: 'Alex Owner',
  target_date: '2099-12-31',
  decision: null,
  decision_at: null,
  notes: null,
  overdue: false,
  created_at: '2026-11-29T10:00:00Z',
  updated_at: '2026-11-29T10:00:00Z',
} satisfies Risk

async function mountSummary() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/reports', component: RiskSummaryView },
      { path: '/risks', component: { template: '<div />' } },
      { path: '/follow-ups', component: { template: '<div />' } },
      { path: '/acceptances', component: { template: '<div />' } },
      { path: '/vulnerability/reports', component: { template: '<div />' } },
    ],
  })
  await router.push('/reports')
  await router.isReady()
  const wrapper = mount(RiskSummaryView, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

describe('RiskSummaryView', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.clearAllMocks()
  })

  it('displays English labels for the status identifiers the API emits', async () => {
    summary.mockResolvedValue({
      open: 2,
      overdue: 0,
      pending_follow_ups: 0,
      current_acceptances: 0,
      by_status: { open: 2, in_remediation: 0, pending_retest: 0, pending_validation: 0, accepted: 0, closed: 0 },
      by_pentest: [{
        document_id: 'report-1',
        document_name: 'Assessment.pdf',
        evaluation_name: 'Assessment',
        service: 'Payments',
        service_version: '1.0',
        total_vulnerabilities: 2,
        owner: 'Owner',
        due_date: null,
        by_status: { open: 2, in_remediation: 0, pending_retest: 0, pending_validation: 0, accepted: 0, closed: 0 },
      }],
      requiring_attention: [],
    })
    const wrapper = await mountSummary()

    for (const label of ['Open', 'In remediation', 'Pending retest', 'Pending validation', 'Accepted', 'Closed']) {
      expect(wrapper.text()).toContain(label)
    }
    // The raw identifiers never reach the reader: they are translated.
    for (const identifier of ['in_remediation', 'pending_retest', 'pending_validation']) {
      expect(wrapper.text()).not.toContain(identifier)
    }
  })

  it('shows management status and deadline context in Needs attention', async () => {
    summary.mockResolvedValue({
      open: 1,
      overdue: 0,
      pending_follow_ups: 1,
      current_acceptances: 0,
      by_status: { in_remediation: 1 },
      by_pentest: [],
      requiring_attention: [riskBase],
    })
    const wrapper = await mountSummary()

    expect(wrapper.text()).toContain('Ordered by overdue status and nearest remediation target.')
    expect(wrapper.text()).toContain('pentest.pdf · In remediation · Alex Owner')
    expect(wrapper.text()).toContain('Due in')
    expect(wrapper.text()).toContain('Dec 31, 2099')
    expect(wrapper.text()).toContain('Record a follow-up')
    const vulnerabilityLink = wrapper.findAll('a').find((link) => link.text().includes('Authorization issue'))
    expect(vulnerabilityLink?.attributes('href')).toContain('document_id=document-1')
    expect(vulnerabilityLink?.attributes('href')).toContain('risk_id=risk-1')
  })

  it('explains when an attention item has no target date', async () => {
    summary.mockResolvedValue({
      open: 1,
      overdue: 0,
      pending_follow_ups: 1,
      current_acceptances: 0,
      by_status: { open: 1 },
      by_pentest: [],
      requiring_attention: [{ ...riskBase, target_date: null }],
    })
    const wrapper = await mountSummary()

    expect(wrapper.text()).toContain('Follow-up required · No target date')
    expect(wrapper.text()).toContain('Set a target date')
  })

  it('says there is nothing to attend when the inbox is empty', async () => {
    summary.mockResolvedValue({
      open: 0,
      overdue: 0,
      pending_follow_ups: 0,
      current_acceptances: 0,
      by_status: {},
      by_pentest: [],
      requiring_attention: [],
    })
    const wrapper = await mountSummary()

    expect(wrapper.text()).toContain('No vulnerabilities need attention.')
  })

  it('highlights upcoming deadlines and displays severity without using it as priority', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-30T12:00:00Z'))
    summary.mockResolvedValue({
      open: 1,
      overdue: 0,
      pending_follow_ups: 1,
      current_acceptances: 0,
      by_status: { open: 1 },
      by_pentest: [],
      requiring_attention: [{
        ...riskBase,
        target_date: '2026-12-02',
        data: { code: 'C.1', severity: 'Critical' },
      }],
    })
    const wrapper = await mountSummary()

    expect(wrapper.text()).toContain('Due in 2 days · Dec 2, 2026')
    expect(wrapper.text()).toContain('Severity as reported: Critical')
    expect(wrapper.text()).toContain('does not determine priority')
    const vulnerabilityRow = wrapper.findAll('li').find((item) => item.text().includes('Authorization issue'))
    expect(vulnerabilityRow?.classes()).toContain('border-error')
  })
})
