import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'

const doubles = vi.hoisted(() => ({
  updatePentest: vi.fn(),
  listRisks: vi.fn(),
  getRisk: vi.fn(),
  addPentestFollowUp: vi.fn(),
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
  addPentestFollowUp: doubles.addPentestFollowUp,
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
  default_owner_name: 'Test Admin',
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

  it('expands findings inline in due-date order and keeps the detail shortcut', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-30T12:00:00Z'))
    doubles.get.mockResolvedValue({
      response: { ok: true },
      data: { data: { documents: [PENTEST] } },
    })
    doubles.listRisks.mockResolvedValue({
      items: [
        {
          id: 'risk-later',
          key: 'C2',
          data: { code: 'C2' },
          title: 'Later target',
          status: 'open',
          assignee: null,
          target_date: '2026-12-12',
          overdue: false,
        },
        {
          id: 'risk-today',
          key: 'C1',
          data: { code: 'C1' },
          title: 'Due today',
          status: 'open',
          assignee: 'Owner',
          target_date: '2026-11-30',
          overdue: false,
        },
      ],
      page: 1,
      size: 100,
      total: 2,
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

    const pentest = wrapper.find('details')
    expect(pentest.exists()).toBe(true)
    ;(pentest.element as HTMLDetailsElement).open = true
    await pentest.trigger('toggle')
    await flushPromises()

    expect(doubles.listRisks).toHaveBeenCalledWith({ documentId: DOCUMENTO_ID, size: 100 })
    expect(wrapper.text()).toContain('Due today · Nov 30, 2026')
    const vulnerabilityLinks = wrapper.findAll('[aria-label="Vulnerabilities ordered by target date"] a')
    expect(vulnerabilityLinks[0]?.text()).toContain('Due today')
    expect(vulnerabilityLinks[1]?.text()).toContain('Later target')
    expect(wrapper.text()).toContain('View findings / follow up')

    await vulnerabilityLinks[0]?.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.query).toEqual({
      document_id: DOCUMENTO_ID,
      risk_id: 'risk-today',
    })
    vi.useRealTimers()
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

  it('explains a follow-up email failure without asking the reader to inspect the server', async () => {
    doubles.get.mockResolvedValue({
      response: { ok: true },
      data: { data: { documents: [PENTEST] } },
    })
    doubles.listRisks.mockResolvedValue({
      items: [
        {
          id: 'risk-1',
          key: 'C1',
          data: { code: 'C1' },
          title: 'Finding to follow up',
          status: 'open',
          assignee: null,
          target_date: null,
          overdue: false,
        },
      ],
      page: 1,
      size: 100,
      total: 1,
    })
    doubles.listPentestResponseFiles.mockResolvedValue([])
    doubles.listRiskResponses.mockResolvedValue([])
    doubles.addPentestFollowUp.mockResolvedValue('error')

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

    await wrapper.findAll('input[type="checkbox"]')[0]?.setValue(true)
    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Save follow-up')!
      .trigger('click')
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Save without sending')!
      .trigger('click')
    await flushPromises()

    expect(doubles.addPentestFollowUp).toHaveBeenCalledWith(
      DOCUMENTO_ID,
      ['risk-1'],
      expect.any(String),
      [],
    )
    expect(wrapper.text()).toContain('The follow-up was saved, but the email could not be sent.')
    expect(wrapper.text()).toContain('It can be retried from the follow-up history.')
    expect(wrapper.text()).not.toContain('API logs')
    expect(wrapper.text()).not.toContain('SMTP')
  })
})
