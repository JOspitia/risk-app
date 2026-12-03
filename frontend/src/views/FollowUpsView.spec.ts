import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const doubles = vi.hoisted(() => ({
  get: vi.fn(),
  listFollowUpRisks: vi.fn(),
  listPentestFollowUps: vi.fn(),
  addPentestFollowUp: vi.fn(),
}))

vi.mock('@/api/client', () => ({
  apiClient: { GET: doubles.get },
  errorFromResponse: (_error: unknown, status: number) => new Error(`API ${status}`),
}))

vi.mock('@/services/risks', () => ({
  listFollowUpRisks: doubles.listFollowUpRisks,
  listPentestFollowUps: doubles.listPentestFollowUps,
  addPentestFollowUp: doubles.addPentestFollowUp,
}))

vi.mock('@/services/riskResponses', () => ({
  openRiskResponse: vi.fn(),
  listPentestResponses: vi.fn(),
}))

import FollowUpsView from '@/views/FollowUpsView.vue'

const followUps = [
  {
    id: 'follow-up-1',
    document_id: 'document-1',
    user_id: 'user-1',
    service: 'Synthetic web application',
    service_version: '1.0',
    evaluation_name: 'Synthetic vulnerability assessment',
    document_name: 'report.pdf',
    note: 'This is a local Mailpit delivery test.',
    recipients: [],
    email_status: 'error',
    created_at: '2026-11-30T10:23:10Z',
    vulnerabilities: [
      {
        risk_id: 'risk-1',
        key: 'C.1',
        title: 'Broken object-level authorization in invoice API',
      },
      {
        risk_id: 'risk-2',
        key: 'C.2',
        title: 'Password-reset tokens not invalidated after use',
      },
    ],
  },
  {
    id: 'follow-up-2',
    document_id: 'document-1',
    user_id: 'user-1',
    service: 'Synthetic web application',
    service_version: '1.0',
    evaluation_name: 'Synthetic vulnerability assessment',
    document_name: 'report.pdf',
    note: 'A local SMTP connectivity check.',
    recipients: [],
    email_status: 'sent',
    created_at: '2026-11-30T10:12:02Z',
    vulnerabilities: [
      { risk_id: 'risk-1', key: 'C.1', title: 'Broken object-level authorization in invoice API' },
    ],
  },
  {
    id: 'follow-up-3',
    document_id: 'document-1',
    user_id: 'user-1',
    service: 'Synthetic web application',
    service_version: '1.0',
    evaluation_name: 'Synthetic vulnerability assessment',
    document_name: 'report.pdf',
    note: 'Example follow up',
    recipients: [],
    email_status: 'error',
    created_at: '2026-11-30T09:57:31Z',
    vulnerabilities: [
      { risk_id: 'risk-2', key: 'C.2', title: 'Password-reset tokens not invalidated after use' },
    ],
  },
]

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/follow-ups', component: FollowUpsView },
      { path: '/reports', component: { template: '<div />' } },
      { path: '/risks', component: { template: '<div />' } },
      { path: '/acceptances', component: { template: '<div />' } },
      { path: '/vulnerability/reports', component: { template: '<div />' } },
    ],
  })
  await router.push('/follow-ups')
  await router.isReady()
  const wrapper = mount(FollowUpsView, {
    global: { plugins: [router], stubs: { RiskPortfolioList: true } },
  })
  await flushPromises()
  return wrapper
}

describe('FollowUpsView history', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    doubles.get.mockResolvedValue({
      response: { ok: true },
      data: { data: { documents: [] } },
    })
    doubles.listFollowUpRisks.mockResolvedValue([])
    doubles.listPentestFollowUps.mockResolvedValue(followUps)
  })

  it('presents each follow-up as a timeline entry with distinct sections', async () => {
    const wrapper = await mountView()

    const history = wrapper.find('[aria-label="Follow-up history for Synthetic web application"]')
    expect(history.find('ol').exists()).toBe(true)
    expect(history.text()).toContain('Synthetic vulnerability assessment')
    expect(history.text()).toContain('Follow-up')
    expect(history.text()).toContain('Selected vulnerabilities (2)')
    expect(history.text()).toContain('C.1')
    expect(history.text()).toContain('Broken object-level authorization in invoice API')
    expect(history.text()).toContain('C.2')
    expect(history.text()).toContain('Follow-up note')
    expect(history.text()).toContain('This is a local Mailpit delivery test.')
    expect(history.text()).toContain('Email delivery failed')
    expect(history.text()).toContain('Edit and retry email')
  })

  it('filters history entries and reports the visible result count', async () => {
    const wrapper = await mountView()

    await wrapper.get('input[placeholder="Report, vulnerability, or note"]').setValue('broken')
    await flushPromises()

    expect(wrapper.text()).toContain('Follow-up history (2 of 3)')
    expect(wrapper.findAll('[aria-label="Follow-up history for Synthetic web application"] ol > li'))
      .toHaveLength(2)
    expect(wrapper.text()).toContain('Broken object-level authorization in invoice API')
    // The first matching follow-up retains all its selected vulnerabilities.
    expect(wrapper.text()).toContain('Password-reset tokens not invalidated after use')
    expect(wrapper.text()).not.toContain('Example follow up')
  })

  it('says what happened and what to do next when the email could not be sent', async () => {
    doubles.addPentestFollowUp.mockResolvedValue('error')
    const wrapper = await mountView()

    const retry = wrapper.findAll('button').find((button) => button.text() === 'Edit and retry email')
    expect(retry).toBeDefined()
    await retry?.trigger('click')
    await flushPromises()

    const recipientsLabel = wrapper
      .findAll('label')
      .find((label) => label.text() === 'Email recipients')
    expect(recipientsLabel).toBeDefined()
    await wrapper.get(`[id="${recipientsLabel?.attributes('for')}"]`).setValue('owner@example.com')

    const send = wrapper.findAll('button').find((button) => button.text() === 'Save and send email')
    expect(send).toBeDefined()
    await send?.trigger('click')
    await flushPromises()

    expect(doubles.addPentestFollowUp).toHaveBeenCalled()
    // The message states what happened and what the person can do next; it never
    // asks the reader to inspect the server (ADR-79).
    const notice = wrapper.get('p[role="alert"]')
    expect(notice.text()).toBe(
      'Follow-up saved, but the email could not be sent. It can be retried from the follow-up history.',
    )
    expect(notice.text()).not.toContain('API logs')
    expect(notice.text()).not.toContain('SMTP')
  })
})
