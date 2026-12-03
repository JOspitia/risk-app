import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const report = vi.hoisted(() => ({
  downloadRiskReport: vi.fn(async () => {}),
}))

vi.mock('@/services/riskReport', () => ({
  downloadRiskReport: report.downloadRiskReport,
}))

import ReportsView from '@/views/ReportsView.vue'

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/reports', component: { template: '<p>summary</p>' } },
      { path: '/risks', component: { template: '<p>risks</p>' } },
      { path: '/follow-ups', component: { template: '<p>follow-ups</p>' } },
      { path: '/acceptances', component: { template: '<p>acceptances</p>' } },
      { path: '/vulnerability/reports', component: ReportsView },
    ],
  })
  await router.push('/vulnerability/reports')
  await router.isReady()
  return mount(ReportsView, { global: { plugins: [router] } })
}

describe('ReportsView', () => {
  beforeEach(() => report.downloadRiskReport.mockReset())

  it('shows Reports as an active section under Vulnerability', async () => {
    const wrapper = await mountView()
    const navigation = wrapper.get('[aria-label="Vulnerability sections"]')

    expect(navigation.findAll('a')).toHaveLength(5)
    expect(navigation.find('a[href="/vulnerability/reports"]').text()).toBe('Reports')
    expect(navigation.find('a[aria-current="page"]').text()).toBe('Reports')
  })

  it('presents the export on its own screen and generates the selected format', async () => {
    const wrapper = await mountView()

    expect(wrapper.find('h1').text()).toBe('Reports')
    expect(wrapper.text()).toContain('Export report')
    expect(wrapper.text()).toContain('Reports include only vulnerabilities visible to your account.')
    await wrapper.get('button').trigger('click')
    await flushPromises()

    expect(report.downloadRiskReport).toHaveBeenCalledWith('general', 'xlsx')
  })

  it('downloads the selected report format and displays generation errors', async () => {
    const wrapper = await mountView()
    report.downloadRiskReport.mockRejectedValueOnce(new Error('Export failed'))

    await wrapper.get('button').trigger('click')
    await flushPromises()

    expect(report.downloadRiskReport).toHaveBeenCalledWith('general', 'xlsx')
    expect(wrapper.get('[role="alert"]').text()).toContain('Export failed')
  })
})
