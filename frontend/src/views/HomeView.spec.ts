import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  load: vi.fn(async () => {}),
  has: vi.fn((permission: string) => permission === 'documents.view'),
  getSummary: vi.fn(),
  workspaceLoad: vi.fn(async () => {}),
  workspaceFailed: false,
  workspaceSave: vi.fn(async () => true),
  workspaceReset: vi.fn(async () => true),
  workspaceResults: [] as Array<{
    widget: {
      metric: string
      dimension: string
      scope: string
      period_days: number
      threshold_days: number
      service: string | null
    }
    total: number
    truncated: boolean
    buckets: Array<{ bucket: string; count: number }>
  }>,
}))

vi.mock('@/stores/permissions', () => ({
  usePermissionsStore: () => mocks,
}))

vi.mock('@/services/risks', () => ({
  getRiskSummary: mocks.getSummary,
}))

vi.mock('@/stores/metricsWorkspace', () => ({
  useMetricsWorkspaceStore: () => ({
    widgets: mocks.workspaceResults.map((result) => result.widget),
    results: mocks.workspaceResults,
    isDefault: true,
    loading: false,
    failed: mocks.workspaceFailed,
    saving: false,
    error: null,
    load: mocks.workspaceLoad,
    refresh: vi.fn(async () => {}),
    save: mocks.workspaceSave,
    reset: mocks.workspaceReset,
  }),
}))

import HomeView from '@/views/HomeView.vue'

/** The value of the four indicators, as the workspace answers it (ADR-88). */
function indicator(metric: string, total: number) {
  return {
    widget: {
      metric,
      dimension: 'none',
      scope: 'organization',
      period_days: 0,
      threshold_days: 0,
      service: null,
    },
    total,
    truncated: false,
    buckets: [],
  }
}
mocks.workspaceResults = [
  indicator('open', 2),
  indicator('overdue', 1),
  indicator('pending_follow_up', 3),
  indicator('acceptance', 4),
]

const summary = {
  open: 2,
  overdue: 1,
  pending_follow_ups: 3,
  current_acceptances: 4,
  by_status: { open: 2, closed: 1 },
  by_pentest: [],
  requiring_attention: [{
    id: 'risk-1',
    document_id: 'report-1',
    key: 'R-01',
    title: 'Review exposed service',
    document_name: 'Assessment.pdf',
    status: 'open',
    assignee: 'Ana',
    target_date: '2099-12-31',
    overdue: false,
    data: { code: 'R-01' },
  }],
}

async function mountHome() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: HomeView },
      { path: '/risks', component: { template: '<p>Risks</p>' } },
    ],
  })
  await router.push('/')
  await router.isReady()
  const wrapper = mount(HomeView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

describe('HomeView', () => {
  beforeEach(() => {
    mocks.load.mockClear()
    mocks.has.mockImplementation((permission: string) => permission === 'documents.view')
    mocks.getSummary.mockReset().mockResolvedValue(summary)
    mocks.workspaceFailed = false
    mocks.workspaceResults.length = 0
    mocks.workspaceResults.push(
      indicator('open', 2),
      indicator('overdue', 1),
      indicator('pending_follow_up', 3),
      indicator('acceptance', 4),
    )
  })

  it('answers what requires a decision now: the four indicators and the attention list', async () => {
    const { wrapper } = await mountHome()

    expect(wrapper.find('section[aria-label="Metrics workspace"]').exists()).toBe(true)
    for (const label of ['Open vulnerabilities', 'Overdue', 'Pending follow-ups', 'Active acceptances']) {
      expect(wrapper.text()).toContain(label)
    }
    expect(wrapper.text()).toContain('R-01 · Review exposed service')
    expect(wrapper.text()).toContain('Assessment.pdf · Open · Ana')
    expect(wrapper.text()).toContain('Dec 31, 2099')
    expect(wrapper.text()).toContain('Start remediation')
  })

  it('opens the finding detail from the finding and from its next action', async () => {
    const { wrapper } = await mountHome()

    const links = wrapper.findAll('a[href="/risks?document_id=report-1&risk_id=risk-1"]')
    expect(links).toHaveLength(2)
    expect(links[1]?.text()).toBe('Start remediation')
  })

  it('shows no per-status counters, no repeated action panel, and no report creation', async () => {
    const { wrapper } = await mountHome()

    // The per-status counters answered "how many are in each state", not what
    // the reader has to do; the upload action lives in Documents (ADR-79).
    expect(wrapper.text()).not.toContain('Open: 2')
    expect(wrapper.text()).not.toContain('Closed: 1')
    expect(wrapper.text()).not.toContain('Portfolio by report')
    expect(wrapper.text()).not.toContain('Next action')
    expect(wrapper.text()).not.toContain('New report')
    expect(wrapper.find('a[href="/documents/new"]').exists()).toBe(false)
  })

  it('does not request or reveal the portfolio without permission', async () => {
    mocks.has.mockReturnValue(false)
    const { wrapper } = await mountHome()

    expect(mocks.getSummary).not.toHaveBeenCalled()
    expect(mocks.workspaceLoad).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Portfolio access is unavailable')
    expect(wrapper.text()).not.toContain('Assessment.pdf')
    expect(wrapper.text()).not.toContain('documents.view')
  })

  it('shows the API error and offers retry', async () => {
    mocks.getSummary.mockRejectedValueOnce(new Error('Portfolio unavailable'))
    const { wrapper } = await mountHome()

    expect(wrapper.text()).toContain('Portfolio unavailable')
    const retry = wrapper.findAll('button').find((button) => button.text() === 'Retry')
    expect(retry).toBeDefined()

    await retry!.trigger('click')
    await flushPromises()

    expect(mocks.getSummary).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('R-01 · Review exposed service')
  })

  it('says there is no pending work when nothing needs attention', async () => {
    mocks.getSummary.mockResolvedValue({ ...summary, requiring_attention: [] })
    const { wrapper } = await mountHome()

    expect(wrapper.text()).toContain('No vulnerabilities need attention.')
  })

  it('keeps its default indicators when the workspace cannot be loaded', async () => {
    mocks.workspaceFailed = true
    mocks.workspaceResults.length = 0
    const { wrapper } = await mountHome()

    // The workspace is an addition to the home, never a requirement: the
    // screen shows the four indicators of ADR-79 and is never blank.
    expect(wrapper.find('section[aria-label="Current status indicators"]').exists()).toBe(true)
    expect(wrapper.find('section[aria-label="Metrics workspace"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Open vulnerabilities')
    expect(wrapper.text()).toContain('Pending follow-ups')
    expect(wrapper.text()).toContain('R-01 \u00b7 Review exposed service')
  })

  it('says the summary is unavailable when the API returns nothing', async () => {
    mocks.getSummary.mockResolvedValue(null)
    const { wrapper } = await mountHome()

    expect(wrapper.text()).toContain('No portfolio summary available')
  })
})
