import { flushPromises, mount } from '@vue/test-utils'
import type { DOMWrapper, VueWrapper } from '@vue/test-utils'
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

/**
 * The follow-up control, found through its label.
 *
 * The field id is generated, so the association between the label and the
 * control is what identifies it: a missing label fails the test with a message
 * that says the follow-up action is absent.
 */
function followUpField(wrapper: VueWrapper): DOMWrapper<Element> {
  const label = wrapper.findAll('label').find((item) => item.text() === 'Follow-up note')
  if (!label) throw new Error('The follow-up note field is missing from the dialog')
  const fieldId = label.attributes('for')
  const field = wrapper.findAll('textarea').find((item) => item.attributes('id') === fieldId)
  if (!field) throw new Error('The follow-up note label has no control')
  return field
}

/** The follow-up action, by its visible text. */
function followUpButton(wrapper: VueWrapper): DOMWrapper<Element> {
  const button = wrapper.findAll('button').find((item) => item.text() === 'Save follow-up')
  if (!button) throw new Error('The follow-up action is missing from the dialog')
  return button
}

/**
 * The decision control, found through its label.
 *
 * The field id is generated, so the association between the label and the
 * control is what identifies it.
 */
function decisionField(wrapper: VueWrapper): DOMWrapper<Element> {
  const label = wrapper.findAll('label').find((item) => item.text() === 'Decision')
  if (!label) throw new Error('The decision field is missing from the dialog')
  const fieldId = label.attributes('for')
  const field = wrapper.findAll('select').find((item) => item.attributes('id') === fieldId)
  if (!field) throw new Error('The decision label has no control')
  return field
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

  it('offers the acceptance and remediation decisions, and sends the chosen one', async () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: details,
        editable: true,
      },
    })

    const decision = decisionField(wrapper)
    expect(decision.findAll('option').map((option) => option.text())).toEqual([
      'No decision',
      'Acceptance',
      'Remediation',
    ])

    await decision.setValue('remediation')
    await wrapper
      .findAll('button')
      .find((button) => button.text() === 'Save management changes')!
      .trigger('click')
    await flushPromises()

    expect(wrapper.emitted('save')?.[0]?.[0]).toMatchObject({ decision: 'remediation' })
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

  it('offers the follow-up action and says the entry is dated history', () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: details,
        editable: true,
      },
    })

    expect(followUpField(wrapper).exists()).toBe(true)
    expect(followUpButton(wrapper).exists()).toBe(true)
    expect(wrapper.text()).toContain('dated entry in the history')
  })

  it('refuses a follow-up without a note and emits nothing', async () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: details,
        editable: true,
      },
    })

    await followUpButton(wrapper).trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Enter a follow-up note.')
    expect(wrapper.emitted('followup')).toBeUndefined()

    // A note made only of spaces is not a note either.
    await followUpField(wrapper).setValue('   ')
    await followUpButton(wrapper).trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Enter a follow-up note.')
    expect(wrapper.emitted('followup')).toBeUndefined()
  })

  it('emits the follow-up note as the payload', async () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: details,
        editable: true,
      },
    })

    await followUpField(wrapper).setValue('  Retest scheduled for Friday  ')
    await followUpButton(wrapper).trigger('click')
    await flushPromises()

    expect(wrapper.emitted('followup')).toHaveLength(1)
    expect(wrapper.emitted('followup')?.[0]?.[0]).toBe('Retest scheduled for Friday')
    expect(wrapper.text()).not.toContain('Enter a follow-up note.')
    expect(followUpButton(wrapper).attributes('disabled')).toBeUndefined()
  })

  it('disables the follow-up action while the request is in flight', () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: details,
        editable: true,
        followUpSaving: true,
      },
    })

    expect(followUpButton(wrapper).attributes('disabled')).toBeDefined()
  })

  it('clears the follow-up note when another finding is opened', async () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: details,
        editable: true,
      },
    })

    await followUpField(wrapper).setValue('Reviewed the evidence')
    await wrapper.setProps({ detail: detailWithHistory([statusEvent]) })

    expect((followUpField(wrapper).element as HTMLTextAreaElement).value).toBe('')
  })

  it('does not offer the follow-up action to a reader without management permission', () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: details,
        editable: false,
      },
    })

    expect(wrapper.findAll('label').some((label) => label.text() === 'Follow-up note')).toBe(false)
    expect(wrapper.findAll('button').some((button) => button.text() === 'Save follow-up')).toBe(false)
  })

  it('labels an extracted field it does not know instead of showing its stored key', () => {
    const wrapper = mount(RiskDetailsDialog, {
      props: {
        open: true,
        detail: { ...details, risk: { ...details.risk, data: { affected_endpoint: '/api/orders' } } },
        editable: false,
      },
    })

    expect(wrapper.text()).toContain('Affected endpoint')
    expect(wrapper.text()).not.toContain('affected_endpoint')
  })
})
