import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  loaded: true,
  load: vi.fn(async () => {}),
  has: vi.fn((permission: string) => ['documents.view', 'documents.analyze'].includes(permission)),
  obtenerResumen: vi.fn(),
}))

vi.mock('@/stores/permissions', () => ({
  usePermissionsStore: () => mocks,
}))

vi.mock('@/services/risks', () => ({
  getRiskSummary: mocks.obtenerResumen,
}))

import HomeView from '@/views/HomeView.vue'

const resumen = {
  open: 2,
  overdue: 1,
  pending_follow_ups: 0,
  current_acceptances: 0,
  by_status: { open: 2, closed: 1 },
  by_pentest: [{
    document_id: 'report-1',
    document_name: 'Assessment.pdf',
    evaluation_name: 'Quarterly assessment',
    service: 'Payments',
    service_version: '2.1',
    total_vulnerabilities: 3,
    owner: 'Ana',
    due_date: null,
    by_status: { open: 2, closed: 1 },
  }],
  requiring_attention: [{
    id: 'risk-1',
    document_id: 'report-1',
    key: 'R-01',
    title: 'Review exposed service',
    document_name: 'Assessment.pdf',
    assignee: null,
    overdue: true,
    data: {},
  }],
}

async function montarInicio() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: HomeView },
      { path: '/risks', component: { template: '<p>Risks</p>' } },
      { path: '/reports', component: { template: '<p>Summary</p>' } },
      { path: '/documents/new', component: { template: '<p>New report</p>' } },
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
    mocks.has.mockImplementation((permission: string) => ['documents.view', 'documents.analyze'].includes(permission))
    mocks.obtenerResumen.mockReset().mockResolvedValue(resumen)
  })

  it('prioritizes the portfolio breakdown and attention queue over technical diagnostics', async () => {
    const { wrapper } = await montarInicio()

    expect(wrapper.text()).toContain('Portfolio by report')
    expect(wrapper.text()).toContain('Payments · 2.1')
    expect(wrapper.text()).toContain('Needs attention')
    expect(wrapper.text()).toContain('Next action')
    expect(wrapper.text()).not.toContain('Permissions of this session')
    expect(wrapper.text()).not.toContain('WebGPU')
    expect(wrapper.text()).not.toContain('Estimated graphics memory')
    expect(wrapper.text()).not.toContain('Log out')
  })

  it('provides actionable links to a report and a finding', async () => {
    const { wrapper } = await montarInicio()

    expect(wrapper.find('a[href="/risks?document_id=report-1"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/risks?document_id=report-1&risk_id=risk-1"]').exists()).toBe(true)
  })

  it('uses the available attention action to open the risk portfolio', async () => {
    const { wrapper, router } = await montarInicio()

    const action = wrapper.findAll('button').find((button) => button.text() === 'Review attention items')
    expect(action).toBeDefined()
    await action!.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/risks')
  })

  it('offers report creation when the user can analyze', async () => {
    const { wrapper } = await montarInicio()

    expect(wrapper.find('a[href="/documents/new"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('New report')
  })

  it('does not request or reveal the portfolio without permission', async () => {
    mocks.has.mockReturnValue(false)
    const { wrapper } = await montarInicio()

    expect(mocks.obtenerResumen).not.toHaveBeenCalled()
    expect(wrapper.text()).not.toContain('Payments')
    expect(wrapper.text()).not.toContain('documents.view')
  })

  it('shows the API error and offers retry', async () => {
    mocks.obtenerResumen.mockRejectedValueOnce(new Error('Portfolio unavailable'))
    const { wrapper } = await montarInicio()

    expect(wrapper.text()).toContain('Portfolio unavailable')
    expect(wrapper.text()).toContain('Retry')
  })
})
