import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'

const summary = vi.hoisted(() => vi.fn())

vi.mock('@/services/risks', () => ({
  getRiskSummary: summary,
  listRisks: vi.fn(),
}))

import RiskSummaryView from '@/views/RiskSummaryView.vue'

describe('RiskSummaryView status labels', () => {
  it('displays English labels for stored Spanish status identifiers', async () => {
    summary.mockResolvedValue({
      open: 2,
      overdue: 0,
      pending_follow_ups: 0,
      current_acceptances: 0,
      by_status: { abierta: 2, en_remediacion: 0, pendiente_retest: 0, pendiente_validacion: 0, aceptada: 0, cerrada: 0 },
      by_pentest: [{
        document_id: 'report-1',
        document_name: 'Assessment.pdf',
        evaluation_name: 'Assessment',
        service: 'Payments',
        service_version: '1.0',
        total_vulnerabilities: 2,
        owner: 'Owner',
        due_date: null,
        by_status: { abierta: 2, en_remediacion: 0, pendiente_retest: 0, pendiente_validacion: 0, aceptada: 0, cerrada: 0 },
      }],
      requiring_attention: [],
    })
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/reports', component: RiskSummaryView }, { path: '/risks', component: { template: '<div />' } }],
    })
    await router.push('/reports')
    await router.isReady()
    const wrapper = mount(RiskSummaryView, { global: { plugins: [router] } })
    await flushPromises()

    for (const label of ['Open', 'In remediation', 'Pending retest', 'Pending validation', 'Accepted', 'Closed']) {
      expect(wrapper.text()).toContain(label)
    }
    for (const identifier of ['abierta', 'en_remediacion', 'pendiente_retest', 'pendiente_validacion', 'aceptada', 'cerrada']) {
      expect(wrapper.text()).not.toContain(identifier)
    }
  })
})
