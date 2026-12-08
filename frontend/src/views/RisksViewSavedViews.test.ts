import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

import RisksView from '@/views/RisksView.vue'

const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn(), PUT: vi.fn() }))
vi.mock('@/api/client', () => ({
  apiClient: api,
  errorFromResponse: (_error: unknown, status: number) => new Error(`API ${status}`),
}))
vi.mock('@/api/supabase', () => ({ supabase: {} }))
vi.mock('@/stores/session', () => ({ useSessionStore: () => session }))
vi.mock('@/services/riskResponses', () => ({}))

const session = reactive({
  session: { user: { id: 'reader' } } as { user: { id: string } } | null,
  profile: { organization_id: 'org-a' },
})
const path = '/api/v1/risks/saved-views'
const write = {
  name: 'Gateway review',
  filters: { report_search: ' Gateway ', finding_search: 'TLS', finding_status: 'open' },
}
const view = { id: '3dea190a-b641-58ec-ad56-8c4e88daff71', ...write }
const report = { document_id: 'gateway', file_name: 'Gateway.pdf', service: 'Gateway', service_version: '1' }
const finding = { id: 'tls', key: 'F-01', data: {}, title: 'TLS finding', status: 'open', overdue: false }
const success = (data: unknown) => ({ response: { ok: true }, data: { data } })
const page = (data: unknown[], number = 1, total = data.length) => ({
  response: { ok: true },
  data: { data, page: number, size: 20, total, totalPages: Math.ceil(total / 20), hasNext: number * 20 < total },
})

let saved: (typeof view)[]
let currentFinding = finding
let wrappers: ReturnType<typeof mountRisks>[] = []
function mountRisks(router: ReturnType<typeof createRouter>) {
  return mount(RisksView, {
    attachTo: document.body,
    global: { plugins: [router, createPinia()], stubs: { RiskPortfolioList: true } },
  })
}

async function openRisks() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/risks', component: RisksView }, { path: '/:other(.*)', component: { template: '<div />' } }],
  })
  await router.push('/risks')
  const wrapper = mountRisks(router)
  wrappers.push(wrapper)
  await flushPromises()
  return wrapper
}

async function click(wrapper: ReturnType<typeof mountRisks>, text: string) {
  const button = wrapper.findAll('button').find((element) => element.text() === text)
  expect(button, text).toBeDefined()
  await button?.trigger('click')
  await flushPromises()
}

async function expand(wrapper: ReturnType<typeof mountRisks>) {
  const details = wrapper.get('details')
  details.element.open = true
  await details.trigger('toggle')
  await flushPromises()
}

beforeEach(() => {
  vi.resetAllMocks()
  session.session = { user: { id: 'reader' } }
  session.profile.organization_id = 'org-a'
  currentFinding = finding
  saved = []
  api.GET.mockImplementation(async (route: string) => {
    if (route === path) return page(saved)
    if (route === '/api/v1/documents') return success({ documents: [report, { ...report, document_id: 'other', file_name: 'Other.pdf', service: 'Other' }] })
    return success([currentFinding, { ...finding, id: 'closed', status: 'closed' }, { ...finding, id: 'unrelated', title: 'Other finding' }])
  })
  api.POST.mockImplementation(async (_route, { body }) => {
    saved = [{ id: view.id, ...body }]
    return success(saved[0])
  })
  api.PUT.mockImplementation(async (_route, { body }) => {
    saved = [{ id: view.id, ...body }]
    return success(saved[0])
  })
})

afterEach(() => {
  for (const wrapper of wrappers) wrapper.unmount()
  wrappers = []
})

describe('personal saved risk views on the grouped screen', () => {
  it('creates only the three criteria, reopens against current findings after sign-in, and updates only on request', async () => {
    const first = await openRisks()
    expect(first.text()).toContain('No saved views yet.')
    expect(first.findAll('details')).toHaveLength(2)
    expect(api.GET.mock.calls.map(([route]) => route).sort()).toEqual(['/api/v1/documents', path])
    await first.get('#report-search').setValue(write.filters.report_search)
    await first.get('#finding-search').setValue(write.filters.finding_search)
    await first.get('#finding-status').setValue(write.filters.finding_status)
    await expand(first)
    expect(first.findAll('details')).toHaveLength(1)
    expect(first.findAll('details a').map((link) => link.text())).toEqual(['F-01 · TLS finding'])
    await first.get('#saved-view-name').setValue('  Gateway review  ')
    await click(first, 'Save as new view')
    expect(api.POST).toHaveBeenCalledExactlyOnceWith(path, expect.objectContaining({ body: write }))
    expect(first.text()).toContain('Saved view created.')

    await first.get('#finding-status').setValue('closed')
    expect(api.PUT).not.toHaveBeenCalled()
    session.session = null
    await flushPromises()
    expect(first.find('#saved-risk-view').exists()).toBe(false)
    wrappers.pop()?.unmount()
    session.session = { user: { id: 'reader' } }
    currentFinding = { ...finding, title: 'TLS finding after retest' }

    const reopened = await openRisks()
    expect(reopened.findAll('details')).toHaveLength(2)
    expect(reopened.get('#saved-risk-view').text()).toContain(view.name)
    await expand(reopened)
    const readsBeforeOpen = api.GET.mock.calls.length
    await reopened.get('#saved-risk-view').setValue(view.id)
    await click(reopened, 'Open view')
    expect(reopened.get<HTMLInputElement>('#report-search').element.value).toBe(write.filters.report_search)
    expect(reopened.get<HTMLInputElement>('#finding-search').element.value).toBe(write.filters.finding_search)
    expect(reopened.get<HTMLSelectElement>('#finding-status').element.value).toBe('open')
    expect(reopened.findAll('details a').map((link) => link.text())).toEqual(['F-01 · TLS finding after retest'])
    expect(reopened.get('details a').attributes('href')).toBe('/risks?document_id=gateway&risk_id=tls')
    expect(api.GET.mock.calls.length).toBe(readsBeforeOpen)

    await reopened.get('#finding-search').setValue('no match')
    await reopened.get('#finding-status').setValue('')
    expect(reopened.text()).toContain('No vulnerabilities match these filters.')
    expect(api.PUT).not.toHaveBeenCalled()
    await click(reopened, 'Update selected view')
    expect(api.PUT).toHaveBeenCalledExactlyOnceWith(`${path}/{view_id}`, expect.objectContaining({
      params: { path: { view_id: view.id } },
      body: { name: write.name, filters: { ...write.filters, finding_search: 'no match', finding_status: null } },
    }))
    expect(reopened.text()).toContain('Saved view updated.')
    await reopened.get('#finding-search').setValue('temporary')
    await click(reopened, 'Open view')
    expect(reopened.get<HTMLInputElement>('#finding-search').element.value).toBe('no match')
    expect(reopened.get<HTMLSelectElement>('#finding-status').element.value).toBe('')
  })

  it('paginates only saved metadata and retries a failed read without blocking the reports', async () => {
    api.GET.mockImplementation(async (route: string, options?: { params: { query: { page: number } } }) => {
      if (route !== path) return success({ documents: [report] })
      if (options?.params.query.page === 2) return page([view], 2, 21)
      return { response: { ok: false, status: 403 } }
    })
    const wrapper = await openRisks()
    expect(wrapper.text()).toContain('Gateway.pdf')
    expect(wrapper.text()).toContain('Could not load saved views.')
    api.GET.mockImplementation(async (_route, options) => options.params.query.page === 2
      ? page([view], 2, 21) : page([], 1, 21))
    await click(wrapper, 'Retry')
    expect(wrapper.text()).toContain('Page 1 of 2')
    await click(wrapper, 'Next')
    expect(wrapper.text()).toContain('Page 2 of 2')
    expect(wrapper.get('#saved-risk-view').text()).toContain(view.name)
    expect(api.GET.mock.calls.filter(([route]) => route !== path).map(([, options]) => options)).toEqual([
      { params: { query: { page: 1, size: 100 } } },
    ])
  })

  it('clears private criteria on a scope change and ignores an old request completing afterward', async () => {
    saved = [view]
    const wrapper = await openRisks()
    await wrapper.get('#saved-risk-view').setValue(view.id)
    await click(wrapper, 'Open view')
    let finishSave: (result: unknown) => void = () => undefined
    api.PUT.mockReturnValue(new Promise((resolve) => { finishSave = resolve }))
    await click(wrapper, 'Update selected view')
    expect(wrapper.text()).toContain('Saving…')

    saved = []
    session.profile.organization_id = 'org-b'
    await flushPromises()
    expect(wrapper.get('#saved-risk-view').text()).not.toContain(view.name)
    expect(wrapper.get<HTMLInputElement>('#report-search').element.value).toBe('')
    expect(wrapper.get<HTMLInputElement>('#finding-search').element.value).toBe('')
    expect(wrapper.get<HTMLSelectElement>('#finding-status').element.value).toBe('')
    finishSave(success(view))
    await flushPromises()
    expect(wrapper.text()).toContain('No saved views yet.')
    expect(wrapper.text()).not.toContain('Saved view updated.')
    expect(wrapper.get('#saved-risk-view').text()).not.toContain(view.name)
  })
})
