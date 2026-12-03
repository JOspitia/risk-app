import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const summary = vi.hoisted(() => vi.fn())

vi.mock('@/services/risks', () => ({
  getRiskSummary: summary,
  listRisks: vi.fn(async () => ({ items: [], page: 1, size: 100, total: 0 })),
}))

import RiskPortfolioSummaryView from '@/views/RiskPortfolioSummaryView.vue'
import RiskSummaryView from '@/views/RiskSummaryView.vue'

const portfolio = {
  open: 8,
  overdue: 0,
  pending_follow_ups: 1,
  current_acceptances: 1,
  requiring_attention: [],
  by_status: { open: 8, accepted: 1 },
  by_pentest: [
    {
      document_id: 'document-portfolio-11',
      service: 'Synthetic web application',
      service_version: '1.1',
      evaluation_name: 'Synthetic vulnerability assessment 1.1',
      document_name: 'assessment-1-1.pdf',
      total_vulnerabilities: 4,
      owner: 'Test Administrator',
      due_date: '2026-12-12',
      by_status: { open: 3, in_remediation: 1 },
    },
    {
      document_id: 'document-portfolio-10',
      service: 'Synthetic web application',
      service_version: '1.0',
      evaluation_name: 'Synthetic vulnerability assessment 1.0',
      document_name: 'assessment-1-0.pdf',
      total_vulnerabilities: 6,
      owner: 'Test Administrator',
      due_date: '2026-12-12',
      by_status: { open: 5, accepted: 1 },
    },
  ],
}

/**
 * The components use `RouterLink`, so a router is still needed as a plugin. The
 * routes are the ones the application serves: the standalone `/portfolio-summary`
 * route is retired (ADR-79) and the components are mounted directly.
 */
async function testRouter() {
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
  return router
}

async function mountWithRouter(component: unknown) {
  const router = await testRouter()
  const wrapper = mount(component as never, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

describe('RiskPortfolioSummaryView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    summary.mockResolvedValue(portfolio)
  })

  it('keeps portfolio status and pentest breakdown visible without a disclosure click', async () => {
    const wrapper = await mountWithRouter(RiskSummaryView)

    expect(wrapper.find('details').exists()).toBe(false)
    expect(wrapper.text()).toContain('Portfolio breakdown')
    expect(wrapper.text()).toContain('Vulnerability status')
    expect(wrapper.text()).toContain('Synthetic web application')
    expect(wrapper.text()).toContain('Version 1.1')
    expect(wrapper.text()).toContain('Version 1.0')
    expect(wrapper.text()).toContain('Open')
    expect(wrapper.text()).toContain('Accepted')
    expect(wrapper.text()).toContain('Expires 2026-12-12')
    const text = wrapper.text()
    expect(text.indexOf('Portfolio breakdown')).toBeLessThan(text.indexOf('Open vulnerabilities'))
    expect(text.indexOf('Open vulnerabilities')).toBeLessThan(text.indexOf('Needs attention'))
  })

  it('presents the breakdown from the summary it receives, without loading one', async () => {
    const router = await testRouter()
    const wrapper = mount(RiskPortfolioSummaryView, {
      props: { summary: portfolio },
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(summary).not.toHaveBeenCalled()
    expect(wrapper.find('h1').exists()).toBe(false)
    expect(wrapper.text()).toContain('Portfolio breakdown')
    expect(wrapper.text()).toContain('Version 1.1')
    expect(wrapper.text()).toContain('Version 1.0')
    expect(wrapper.text()).toContain('Expires 2026-12-12')
  })

  it('draws nothing when there is no summary, because the screen that owns it decides', async () => {
    const router = await testRouter()
    const wrapper = mount(RiskPortfolioSummaryView, {
      props: { summary: null },
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(summary).not.toHaveBeenCalled()
    expect(wrapper.text()).not.toContain('Portfolio breakdown')
  })
})
