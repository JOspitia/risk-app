import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import RiskDetailsDialog from '@/components/RiskDetailsDialog.vue'
import type { RiskManagementChanges, RiskDetails } from '@/services/risks'

const details = {
  risk: {
    id: 'risk-1',
    document_id: 'document-1',
    document_name: 'report.pdf',
    key: 'finding-1',
    title: 'Example vulnerability',
    description: null,
    confidence: null,
    evidence: null,
    data: {},
    detected_in_analysis: true,
    status: 'open',
    assignee: null,
    target_date: null,
    decision: null,
    decision_at: null,
    notes: null,
    overdue: false,
    created_at: '2026-11-29T10:00:00Z',
    updated_at: '2026-11-29T10:00:00Z',
    analysis_id: null,
  },
  history: [],
} satisfies RiskDetails

/**
 * A history event as the API returns it.
 *
 * The fields come from the generated API types: the spec exercises the
 * contract as the API emits it.
 */
type HistoryEvent = RiskDetails['history'][number]

const statusEvent: HistoryEvent = {
  id: 'event-1',
  user_id: 'actor-1',
  user_name: 'Jordan Example',
  type: 'status',
  note: 'Started remediation',
  previous_status: 'open',
  new_status: 'in_remediation',
  created_at: '2026-11-30T10:08:56Z',
}

/**
 * The dialog props with a history.
 *
 * The payload keeps the generated contract: the history events are the ones
 * the API emits.
 */
function detailWithHistory(history: HistoryEvent[]): RiskDetails {
  return { ...details, history }
}

describe('RiskDetailsDialog', () => {
  it('emits management changes using the API field names', async () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: details,
        editable: true,
      },
    })

    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Save management changes')!
      .trigger('click')
    await flushPromises()

    expect(wrapper.emitted('save')?.[0]?.[0]).toEqual<RiskManagementChanges>({
      status: 'open',
      assignee: null,
      target_date: null,
      decision: null,
      decision_at: null,
      notes: null,
      history_note: null,
    })
  })

  it('keeps an acceptance from saving without its decision and expiry date', async () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: details,
        editable: true,
      },
    })

    await wrapper.get('select').setValue('accepted')
    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Save management changes')!
      .trigger('click')

    expect(wrapper.text()).toContain('An acceptance requires a decision type and an expiry date.')
    expect(wrapper.emitted('save')).toBeUndefined()
  })

  it('shows status history as a read-only transition timeline with the actor name', () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: detailWithHistory([statusEvent]),
        editable: false,
      },
    })

    expect(wrapper.text()).toContain('Open')
    expect(wrapper.text()).toContain('In remediation')
    expect(wrapper.text()).toContain('Jordan Example')
    expect(wrapper.text()).not.toContain('actor-1')
    expect(wrapper.find('[aria-labelledby="risk-history"] ol').exists()).toBe(true)
  })

  it('shows the missing user instead of the raw user id when the actor has no name', () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: detailWithHistory([{ ...statusEvent, user_name: null }]),
        editable: false,
      },
    })

    expect(wrapper.text()).toContain('Deleted user')
    expect(wrapper.text()).not.toContain('actor-1')
  })

  it('groups management events saved together and shows the shared note only once', () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: detailWithHistory([
          { ...statusEvent, id: 'event-decision', type: 'decision' },
          { ...statusEvent, id: 'event-owner', type: 'assignment' },
          { ...statusEvent, id: 'event-status' },
        ]),
        editable: false,
      },
    })

    expect(wrapper.text()).toContain('Management changes')
    expect(wrapper.text()).toContain('Decision updated')
    expect(wrapper.text()).toContain('Owner or target date updated')
    expect(wrapper.text().match(/Started remediation/g)).toHaveLength(1)
  })

  it('filters history and initially limits the timeline to five grouped entries', async () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: detailWithHistory(Array.from({ length: 7 }, (_, index) => ({
          ...statusEvent,
          id: `event-${index}`,
          type: index === 0 ? 'followup' : 'status',
          created_at: `2026-11-30T10:${String(index).padStart(2, '0')}:00Z`,
        }))),
        editable: false,
      },
    })

    expect(wrapper.find('[aria-label="Filter history"]').exists()).toBe(true)
    expect(wrapper.findAll('[aria-labelledby="risk-history"] ol > li')).toHaveLength(5)
    await wrapper.get('[aria-label="Filter history"] button:nth-child(2)').trigger('click')
    expect(wrapper.findAll('[aria-labelledby="risk-history"] ol > li')).toHaveLength(5)
    expect(wrapper.text()).toContain('View full history (1 older)')
  })
})
