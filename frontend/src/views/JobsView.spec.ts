import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ get: vi.fn(), push: vi.fn() }))

vi.mock('@/api/client', () => ({
  apiClient: { GET: api.get },
  errorFromResponse: (_error: unknown, status: number) => new Error(`Error ${status}`),
}))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: api.push }) }))

import JobsView from '@/views/JobsView.vue'

function responseOk(data: unknown) {
  return { response: { ok: true, status: 200 }, data: { data } }
}

const trabajo = {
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

describe('JobsView', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    api.get.mockReset()
    api.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') return responseOk([trabajo])
  return responseOk({ ...trabajo, activities: [{
        report_id: 'reporte-1',
        type: 'chunk',
        message: 'Block 2 completed.',
        start_page: 4,
        end_page: 6,
        duration_ms: 3000,
        created_at: '2026-11-29T10:00:12Z',
      }] })
    })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('lists job progress and opens its activity log', async () => {
    const wrapper = mount(JobsView)
    await flushPromises()

    expect(wrapper.text()).toContain('Analysis tracking')
    expect(wrapper.text()).toContain('In progress')
    expect(wrapper.text()).toContain('Block 2 of 4 analyzed.')
    expect(wrapper.text()).toContain('00:12')
    expect(wrapper.text()).toContain('Quarterly pentest')
    expect(wrapper.text()).toContain('Cloud platform')
    expect(wrapper.text()).toContain('Security team')
    expect(wrapper.text()).not.toContain(trabajo.id)
    expect(wrapper.text()).not.toContain(trabajo.document_id)

    const viewActivity = wrapper.findAll('button').find((button) => button.text() === 'View activity')
    expect(viewActivity).toBeDefined()
    await viewActivity?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Block 2 completed.')
    expect(wrapper.text()).toContain('pages 4–6')
    expect(wrapper.text()).not.toContain(trabajo.id)
    expect(wrapper.text()).not.toContain(trabajo.document_id)
  })

  it('shows an empty state when no jobs have started', async () => {
    api.get.mockResolvedValue(responseOk([]))
    const wrapper = mount(JobsView)
    await flushPromises()

    expect(wrapper.text()).toContain('No analyses started')
  })

  it('offers retry for an interrupted job and hides the action at the limit', async () => {
    api.get.mockResolvedValue(responseOk([
      { ...trabajo, status: 'interrupted', retry_count: 2 },
    ]))
    const wrapper = mount(JobsView)
    await flushPromises()

    const retryButton = wrapper.findAll('button').find((button) => button.text() === 'Retry analysis')
    expect(retryButton).toBeDefined()
    await retryButton?.trigger('click')
    expect(api.push).toHaveBeenCalledWith({
      name: 'document-analysis',
      params: { id: trabajo.document_id },
    })

    api.get.mockResolvedValue(responseOk([
      { ...trabajo, status: 'interrupted', retry_count: 3 },
    ]))
    await wrapper.find('button').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('button').some((button) => button.text() === 'Retry analysis')).toBe(false)
  })

  it('automatically refreshes the selected job every two seconds', async () => {
    let detail = 0
    api.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return responseOk([{ ...trabajo, progress: detail === 0 ? 45 : 70 }])
      }
      detail += 1
      return responseOk({
        ...trabajo,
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
    const viewActivity = wrapper.findAll('button').find((button) => button.text() === 'View activity')
    await viewActivity?.trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Block 2 completed.')

    await vi.advanceTimersByTimeAsync(2000)
    await flushPromises()

    expect(wrapper.text()).toContain('Block 3 completed.')
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('70')
  })
})
