import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'

const doubles = vi.hoisted(() => ({
  updatePentest: vi.fn(),
  listRisks: vi.fn(),
  getRisk: vi.fn(),
  listPentestResponseFiles: vi.fn(),
  listRiskResponses: vi.fn(),
  get: vi.fn(),
}))

vi.mock('@/api/client', () => ({
  apiClient: { GET: doubles.get },
  errorFromResponse: (_error: unknown, status: number) => new Error(`API ${status}`),
}))
vi.mock('@/services/risks', () => ({
  updatePentest: doubles.updatePentest,
  listRisks: doubles.listRisks,
  getRisk: doubles.getRisk,
  addPentestFollowUp: vi.fn(),
}))
vi.mock('@/services/riskResponses', () => ({
  openRiskResponse: vi.fn(),
  listPentestResponseFiles: doubles.listPentestResponseFiles,
  listRiskResponses: doubles.listRiskResponses,
  uploadPentestResponse: vi.fn(),
  uploadRiskResponse: vi.fn(),
}))

import RisksView from '@/views/RisksView.vue'

const DOCUMENTO_ID = '3dea190a-b641-58ec-ad56-8c4e88daff71'
const PENTEST = {
  document_id: DOCUMENTO_ID,
  file_name: 'report.pdf',
  service: 'Synthetic web application',
  service_version: '1.0',
  evaluation_name: 'Synthetic vulnerability assessment',
  default_owner_name: 'Admin de Prueba',
  default_owner_email: 'admin@example.test',
  report_date: null,
  due_date: null,
}

describe('RisksView pentest metadata', () => {
  it('edits and saves report fields and updates the selected pentest', async () => {
    doubles.get.mockResolvedValue({
      response: { ok: true },
      data: { data: { documents: [PENTEST] } },
    })
    doubles.listRisks.mockResolvedValue({ items: [] })
    doubles.listPentestResponseFiles.mockResolvedValue([])
    doubles.listRiskResponses.mockResolvedValue([])
    doubles.updatePentest.mockImplementation(async (_id, values) => ({
      documentId: DOCUMENTO_ID,
      service: values.service,
      serviceVersion: values.serviceVersion,
      evaluationName: values.evaluationName,
      defaultOwnerName: values.defaultOwnerName,
      defaultOwnerEmail: values.defaultOwnerEmail,
      reportDate: values.reportDate ?? null,
      dueDate: values.dueDate ?? null,
    }))

    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/risks', component: RisksView },
        { path: '/reports', component: { template: '<div />' } },
        { path: '/follow-ups', component: { template: '<div />' } },
        { path: '/acceptances', component: { template: '<div />' } },
      ],
    })
    await router.push(`/risks?document_id=${DOCUMENTO_ID}`)
    await router.isReady()
    const wrapper = mount(RisksView, {
      global: { plugins: [router], stubs: { RiskPortfolioList: true } },
    })
    await flushPromises()

    const botonEditar = wrapper.findAll('button').find((button) =>
      button.text().includes('Edit pentest details'),
    )
    expect(botonEditar).toBeDefined()
    await botonEditar?.trigger('click')
    await flushPromises()
    const fields = wrapper.findAll('input')
    await fields[3]?.setValue('New owner')
    await fields[4]?.setValue('new.owner@example.test')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(doubles.updatePentest).toHaveBeenCalledWith(
      DOCUMENTO_ID,
      expect.objectContaining({
        defaultOwnerName: 'New owner',
        defaultOwnerEmail: 'new.owner@example.test',
      }),
    )
    expect(wrapper.text()).toContain('New owner')
    expect(wrapper.text()).toContain('Pentest details updated.')
  })

  it('opens a vulnerability directly from the expandable pentest list', async () => {
    const risk = {
      id: 'risk-1',
      key: 'SQL-01',
      title: 'SQL Injection in Merchant Transaction Search',
      data: { code: 'SQL-01' },
    }
    doubles.get.mockResolvedValue({
      response: { ok: true },
      data: { data: { documents: [PENTEST] } },
    })
    doubles.listRisks.mockResolvedValue({ items: [risk], page: 1, size: 100, total: 1 })

    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/risks', component: RisksView },
        { path: '/reports', component: { template: '<div />' } },
        { path: '/follow-ups', component: { template: '<div />' } },
        { path: '/acceptances', component: { template: '<div />' } },
      ],
    })
    await router.push('/risks')
    await router.isReady()
    const wrapper = mount(RisksView, {
      global: { plugins: [router], stubs: { RiskPortfolioList: true } },
    })
    await flushPromises()

    const expandButton = wrapper.findAll('button').find((button) => button.text() === 'Show vulnerabilities')
    expect(expandButton).toBeDefined()
    await expandButton!.trigger('click')
    await flushPromises()

    const vulnerability = wrapper.findAll('button').find((button) =>
      button.text().includes('SQL Injection in Merchant Transaction Search'),
    )
    expect(vulnerability).toBeDefined()
    await vulnerability!.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.query).toEqual({
      document_id: DOCUMENTO_ID,
      risk_id: 'risk-1',
    })
  })

  it('filters the pentest overview by service, version, report, or owner', async () => {
    doubles.get.mockResolvedValue({
      response: { ok: true },
      data: { data: { documents: [PENTEST, { ...PENTEST, document_id: 'other-report', service: 'Other service', evaluation_name: 'Other assessment' }] } },
    })
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/risks', component: RisksView },
        { path: '/reports', component: { template: '<div />' } },
        { path: '/follow-ups', component: { template: '<div />' } },
        { path: '/acceptances', component: { template: '<div />' } },
      ],
    })
    await router.push('/risks')
    await router.isReady()
    const wrapper = mount(RisksView, {
      global: { plugins: [router], stubs: { RiskPortfolioList: true } },
    })
    await flushPromises()

    await wrapper.get('input[placeholder="Search by service, version, report, or owner"]').setValue('Other service')

    expect(wrapper.text()).toContain('Other service')
    expect(wrapper.text()).not.toContain('Synthetic vulnerability assessment')
    expect(wrapper.text()).not.toContain('No pentests match this search.')
  })
})
