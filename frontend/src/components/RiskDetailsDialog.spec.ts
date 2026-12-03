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
})
