import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ get: vi.fn(), push: vi.fn() }))

vi.mock('@/api/client', () => ({
  apiClient: { GET: api.get },
  errorFromResponse: (_error: unknown, status: number) => new Error(`Error ${status}`),
}))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: api.push }) }))

import InlineNotice from '@/components/InlineNotice.vue'
import JobsView from '@/views/JobsView.vue'

function responseOk(data: unknown) {
  return { response: { ok: true, status: 200 }, data: { data } }
}

const job = {
  id: 'a0b00000-0000-0000-0000-000000000000',
  document_id: 'd0c00000-0000-0000-0000-000000000000',
  file_name: 'pentest-report.pdf',
  service: 'Cloud platform',
  service_version: '2.4',
  evaluation_name: 'Quarterly pentest',
  default_owner_name: 'Security team',
  report_date: '2026-11-28',
  due_date: null,
  status: 'in_progress',
  progress: 45,
  current_step: 'Block 2 of 4 analyzed.',
  mode: 'local_browser',
  started_at: '2026-11-29T10:00:00Z',
  finished_at: null,
  duration_ms: 12000,
  error_message: null,
  created_at: '2026-11-29T10:00:00Z',
  retry_count: 0,
  activities: [],
}

function detailOf(extra: Record<string, unknown> = {}) {
  return responseOk({
    ...job,
    activities: [{
      report_id: 'report-1',
      type: 'chunk',
      message: 'Block 2 completed.',
      start_page: 4,
      end_page: 6,
      duration_ms: 3000,
      created_at: '2026-11-29T10:00:12Z',
    }],
    ...extra,
  })
}

describe('JobsView', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    api.get.mockReset()
    api.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') return responseOk([job])
      return detailOf()
    })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('lists the analyses with the document written once', async () => {
    const wrapper = mount(JobsView)
    await flushPromises()

    expect(wrapper.text()).toContain('Analyses')
    expect(wrapper.text()).toContain('Quarterly pentest')
    // The document identity is written once: the file, the service and the
    // owner are not repeated on every attempt.
    expect(wrapper.text()).toContain('pentest-report.pdf · Cloud platform · 2.4 · Security team')
    expect(wrapper.text()).toContain('Analyses')
    // The status is a readable label, never the key the system stores
    // (section 14 of `docs/FRONTEND-ARCHITECTURE.md`).
    expect(wrapper.text()).toContain('Analyzing')
    expect(wrapper.text()).not.toContain('in_progress')
    expect(wrapper.text()).toContain('Block 2 of 4 analyzed.')
    expect(wrapper.text()).toContain('00:12')
    expect(wrapper.text()).not.toContain(job.id)
    expect(wrapper.text()).not.toContain(job.document_id)
  })

  it('groups the attempts of the same document under it', async () => {
    api.get.mockResolvedValue(responseOk([
      { ...job, id: 'job-2', started_at: '2026-11-29T12:00:00Z', status: 'completed' },
      { ...job, id: 'job-1', started_at: '2026-11-29T10:00:00Z', status: 'completed' },
    ]))
    const wrapper = mount(JobsView)
    await flushPromises()

    // One document, two attempts: the document is written once.
    expect(wrapper.text().match(/Quarterly pentest/g)).toHaveLength(1)
    expect(wrapper.findAll('li')).toHaveLength(2)
  })

  it('shows an empty state when no analyses have started', async () => {
    api.get.mockResolvedValue(responseOk([]))
    const wrapper = mount(JobsView)
    await flushPromises()

    expect(wrapper.text()).toContain('No analyses yet')
  })

  it('humanizes a step that was stored as a key, and leaves a reported sentence alone', async () => {
    api.get.mockResolvedValue(responseOk([{ ...job, current_step: 'synthetic_demo_loaded' }]))
    const wrapper = mount(JobsView)
    await flushPromises()

    // A raw key is never a label (section 14 of `docs/FRONTEND-ARCHITECTURE.md`).
    expect(wrapper.text()).toContain('Synthetic demo loaded')
    expect(wrapper.text()).not.toContain('synthetic_demo_loaded')
  })

  it('shows an API error in the notice component with its token border', async () => {
    api.get.mockResolvedValue({ response: { ok: false, status: 500 }, error: undefined })
    const wrapper = mount(JobsView)
    await flushPromises()

    // The notice is the shared component: an error is never drawn by hand with
    // a class that is not a token (sections 10 and 12 of
    // `docs/FRONTEND-ARCHITECTURE.md`).
    const notice = wrapper.findComponent(InlineNotice)
    expect(notice.exists()).toBe(true)
    expect(notice.props('tone')).toBe('error')

    const alert = wrapper.get('[role="alert"]')
    expect(alert.text()).toContain('Error 500')
    expect(alert.classes()).toContain('border-error')
    expect(alert.classes()).toContain('border-l-3')
    expect(alert.classes()).not.toContain('border-error-border')
  })

  it('opens the activity of an attempt under the attempt', async () => {
    const wrapper = mount(JobsView)
    await flushPromises()

    const details = wrapper.findAll('button').find((button) => button.text() === 'Details')
    expect(details).toBeDefined()
    await details?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Block 2 completed.')
    expect(wrapper.text()).toContain('pages 4–6')
    expect(wrapper.text()).not.toContain(job.id)
    expect(wrapper.text()).not.toContain(job.document_id)
  })

  it('labels an activity without a message instead of showing its key', async () => {
    api.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') return responseOk([job])
      return detailOf({
        activities: [{
          report_id: 'report-1',
          type: 'chunk',
          message: null,
          start_page: null,
          end_page: null,
          duration_ms: null,
          created_at: '2026-11-29T10:00:12Z',
        }],
      })
    })
    const wrapper = mount(JobsView)
    await flushPromises()
    const details = wrapper.findAll('button').find((button) => button.text() === 'Details')
    await details?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Chunk')
    expect(wrapper.text()).not.toContain('chunk')
  })

  it('offers retry for a stopped attempt and hides the action at the limit', async () => {
    api.get.mockResolvedValue(responseOk([
      { ...job, status: 'interrupted', retry_count: 2 },
    ]))
    const wrapper = mount(JobsView)
    await flushPromises()

    // A stopped attempt is "Stopped" for the person reading it.
    expect(wrapper.text()).toContain('Stopped')

    const retryButton = wrapper.findAll('button').find((button) => button.text() === 'Retry analysis')
    expect(retryButton).toBeDefined()
    await retryButton?.trigger('click')
    expect(api.push).toHaveBeenCalledWith({
      name: 'document-analysis',
      params: { id: job.document_id },
    })

    api.get.mockResolvedValue(responseOk([
      { ...job, status: 'interrupted', retry_count: 3 },
    ]))
    await wrapper.find('button').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('button').some((button) => button.text() === 'Retry analysis')).toBe(false)
  })

  it('automatically refreshes the running attempt every two seconds', async () => {
    let detail = 0
    api.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return responseOk([{ ...job, progress: detail === 0 ? 45 : 70 }])
      }
      detail += 1
      return detailOf({
        progress: detail === 1 ? 45 : 70,
        activities: [{
          report_id: `report-${detail}`,
          type: 'chunk',
          message: detail === 1 ? 'Block 2 completed.' : 'Block 3 completed.',
          start_page: 4,
          end_page: 6,
          duration_ms: 3000,
          created_at: '2026-11-29T10:00:12Z',
        }],
      })
    })
    const wrapper = mount(JobsView)
    await flushPromises()
    const details = wrapper.findAll('button').find((button) => button.text() === 'Details')
    await details?.trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Block 2 completed.')

    await vi.advanceTimersByTimeAsync(2000)
    await flushPromises()

    expect(wrapper.text()).toContain('Block 3 completed.')
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('70')
  })
})
