import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { defaultVisual, emptyWidget, type ReportWidget } from '@/shared/metrics'

const mocks = vi.hoisted(() => ({
  load: vi.fn(async () => {}),
  has: vi.fn((permission: string) => permission === 'documents.view'),
  getSummary: vi.fn(),
  workspaceLoad: vi.fn(async () => {}),
  workspaceRefresh: vi.fn(async () => {}),
  workspacePreview: vi.fn(async () => {}),
  workspaceSave: vi.fn(async () => true),
  workspaceReset: vi.fn(async () => true),
  workspaceOpenRows: vi.fn(async (_widget: ReportWidget, _bucket: string) => {}),
  workspaceCloseRows: vi.fn(),
  workspaceFailed: false,
  workspaceWidgets: [] as ReportWidget[],
  workspaceResults: [] as Array<{
    widget: ReportWidget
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
    widgets: mocks.workspaceWidgets,
    results: mocks.workspaceResults,
    isDefault: true,
    loading: false,
    saving: false,
    failed: mocks.workspaceFailed,
    error: null,
    drilledKey: null,
    drilledBucket: null,
    rows: [],
    rowsLoading: false,
    rowsTruncated: false,
    load: mocks.workspaceLoad,
    refresh: mocks.workspaceRefresh,
    preview: mocks.workspacePreview,
    save: mocks.workspaceSave,
    reset: mocks.workspaceReset,
    openRows: mocks.workspaceOpenRows,
    closeRows: mocks.workspaceCloseRows,
  }),
}))

import HomeView from '@/views/HomeView.vue'

/** The chart is a canvas: the home spec checks the wiring, not the drawing. */
const MetricChartStub = defineComponent({
  name: 'MetricChart',
  props: {
    buckets: { type: Array, required: true },
    total: { type: Number, required: true },
    visual: { type: Object, required: true },
  },
  emits: ['drill'],
  template:
    '<button type="button" data-testid="chart-drill" @click="$emit(\'drill\', \'API\')">chart</button>',
})

/** One widget of the default layout, with the value the API answered. */
function indicator(metric: string, total: number): {
  widget: ReportWidget
  total: number
  truncated: boolean
  buckets: Array<{ bucket: string; count: number }>
} {
  const widget: ReportWidget = {
    ...emptyWidget(),
    metric,
    dimension: 'none',
    scope: 'organization',
    period_days: 0,
    threshold_days: 0,
    service: null,
    visual: defaultVisual(),
  }
  return { widget, total, truncated: false, buckets: [] }
}

function seedWidgets(): void {
  mocks.workspaceWidgets = [
    indicator('open', 2).widget,
    indicator('overdue', 1).widget,
    indicator('pending_follow_up', 3).widget,
    indicator('acceptance', 4).widget,
  ]
  mocks.workspaceResults = [
    indicator('open', 2),
    indicator('overdue', 1),
    indicator('pending_follow_up', 3),
    indicator('acceptance', 4),
  ]
}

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
  const wrapper = mount(HomeView, {
    global: { plugins: [router], stubs: { MetricChart: MetricChartStub } },
  })
  await flushPromises()
  return { wrapper, router }
}

describe('HomeView', () => {
  const originalScrollIntoView = Element.prototype.scrollIntoView

  afterEach(() => {
    Element.prototype.scrollIntoView = originalScrollIntoView
  })

  beforeEach(() => {
    mocks.load.mockClear()
    mocks.has.mockImplementation((permission: string) => permission === 'documents.view')
    mocks.getSummary.mockReset().mockResolvedValue(summary)
    mocks.workspaceSave.mockClear().mockResolvedValue(true)
    mocks.workspaceReset.mockClear().mockResolvedValue(true)
    mocks.workspacePreview.mockClear()
    mocks.workspaceOpenRows.mockClear()
    mocks.workspaceCloseRows.mockClear()
    mocks.workspaceFailed = false
    seedWidgets()
  })

  it('answers what requires a decision now: the report and the attention list', async () => {
    const { wrapper } = await mountHome()

    expect(wrapper.find('section[aria-label="Report template"]').exists()).toBe(true)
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

  it('keeps its default indicators when the report cannot be loaded', async () => {
    mocks.workspaceFailed = true
    mocks.workspaceWidgets = []
    mocks.workspaceResults = []
    const { wrapper } = await mountHome()

    // The template is an addition to the home, never a requirement: the screen
    // shows the four indicators of ADR-79 and is never blank.
    expect(wrapper.find('section[aria-label="Current status indicators"]').exists()).toBe(true)
    expect(wrapper.find('section[aria-label="Report template"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Open vulnerabilities')
    expect(wrapper.text()).toContain('Pending follow-ups')
    expect(wrapper.text()).toContain('R-01 · Review exposed service')
  })

  it('says the summary is unavailable when the API returns nothing', async () => {
    mocks.getSummary.mockResolvedValue(null)
    const { wrapper } = await mountHome()

    expect(wrapper.text()).toContain('No portfolio summary available')
  })

  it('enters the studio with a copy of the layout and the canvas alone', async () => {
    const { wrapper } = await mountHome()

    expect(wrapper.find('aside[aria-label="Widget inspector"]').exists()).toBe(false)
    const customize = wrapper.findAll('button').find((button) => button.text() === 'Customize')
    expect(customize).toBeDefined()

    await customize!.trigger('click')
    await flushPromises()

    // The panel takes a fixed column, so the studio opens with the canvas at
    // its full width and the panel closed.
    expect(wrapper.find('aside[aria-label="Widget inspector"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Done / Save view')
    expect(wrapper.text()).toContain('Show inspector')
    expect(wrapper.find('[data-studio-grid]').exists()).toBe(true)
    expect(mocks.workspaceSave).not.toHaveBeenCalled()
  })

  it('opens the inspector when a widget is selected and closes it on request', async () => {
    const { wrapper } = await mountHome()
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled

    await wrapper.findAll('button').find((button) => button.text() === 'Customize')!.trigger('click')
    await flushPromises()

    await wrapper.findAll('[data-widget-card]')[0]?.trigger('click')
    await flushPromises()
    expect(wrapper.find('aside[aria-label="Widget inspector"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Hide inspector')
    // The panel is under the canvas on a phone, so it comes into view.
    expect(scrolled).toHaveBeenCalled()

    // The way out of the inspector is a visible button, not only an icon.
    const close = wrapper.find('button[aria-label="Close the inspector"]')
    expect(close.text()).toContain('Close')
    await close.trigger('click')
    await flushPromises()

    expect(wrapper.find('aside[aria-label="Widget inspector"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Show inspector')
  })

  it('opens and closes the inspector from the toolbar', async () => {
    const { wrapper } = await mountHome()

    await wrapper.findAll('button').find((button) => button.text() === 'Customize')!.trigger('click')
    await flushPromises()

    await wrapper.findAll('button').find((button) => button.text() === 'Show inspector')!.trigger('click')
    await flushPromises()
    expect(wrapper.find('aside[aria-label="Widget inspector"]').exists()).toBe(true)

    await wrapper.findAll('button').find((button) => button.text() === 'Hide inspector')!.trigger('click')
    await flushPromises()
    expect(wrapper.find('aside[aria-label="Widget inspector"]').exists()).toBe(false)
  })

  it('leaves the studio without storing anything', async () => {
    const { wrapper } = await mountHome()

    await wrapper.findAll('button').find((button) => button.text() === 'Customize')!.trigger('click')
    await flushPromises()
    await wrapper.findAll('button').find((button) => button.text() === 'Exit without saving')!.trigger('click')
    await flushPromises()

    expect(mocks.workspaceSave).not.toHaveBeenCalled()
    expect(mocks.workspaceRefresh).toHaveBeenCalled()
    expect(wrapper.find('aside[aria-label="Widget inspector"]').exists()).toBe(false)
  })

  it('opens the rows behind the number of a widget, of the group that was pressed', async () => {
    const { wrapper } = await mountHome()

    const drills = wrapper.findAll('[data-testid="chart-drill"]')
    expect(drills.length).toBe(4)
    await drills[0]?.trigger('click')

    expect(mocks.workspaceOpenRows).toHaveBeenCalledTimes(1)
    expect(mocks.workspaceOpenRows.mock.calls[0]?.[1]).toBe('API')
  })
})
