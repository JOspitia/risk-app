import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ReportDataTable from '@/components/ReportDataTable.vue'
import type { WidgetRow } from '@/services/metrics'

function row(overrides: Partial<WidgetRow> = {}): WidgetRow {
  return {
    id: '11111111-1111-1111-1111-111111111111',
    key: 'RISK-1',
    title: 'Missing authorization check',
    status: 'open',
    assignee: 'Ada Lovelace',
    target_date: '2026-12-20',
    service: 'Payments API',
    service_version: '2.1.0',
    severity: 'high',
    score: 7.5,
    ...overrides,
  }
}

describe('ReportDataTable', () => {
  it('shows the rows behind the number', () => {
    const wrapper = mount(ReportDataTable, {
      props: {
        rows: [
          row(),
          row({
            id: '22222222-2222-2222-2222-222222222222',
            key: 'RISK-2',
            title: 'Weak password policy',
            status: 'closed',
            assignee: null,
            target_date: null,
            service: null,
            score: null,
          }),
        ],
        loading: false,
        truncated: false,
        title: 'Open vulnerabilities',
      },
    })

    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(2)
    expect(rows[0]?.text()).toContain('Missing authorization check')
    expect(rows[0]?.text()).toContain('Open')
    expect(rows[0]?.text()).toContain('Ada Lovelace')
    expect(rows[0]?.text()).toContain('Payments API')
    expect(rows[0]?.text()).toContain('7.5')

    // The key of the finding is an identifier of the application, not
    // information the reader came for: the table does not show it (ADR-93).
    expect(rows[0]?.text()).not.toContain('RISK-1')
    // A raw status is never a label: the status reads as words.
    expect(rows[1]?.text()).toContain('Closed')
    expect(rows[1]?.text()).not.toContain('closed')
    // An absent value is an em dash, not an empty cell.
    expect(rows[1]?.text()).toContain('—')
  })

  it('names the table for the screen readers', () => {
    const wrapper = mount(ReportDataTable, {
      props: { rows: [row()], loading: false, truncated: false, title: 'Overdue' },
    })

    expect(wrapper.find('caption').text()).toBe('Overdue')
  })

  it('says that there is no data behind the number when there are no rows', () => {
    const wrapper = mount(ReportDataTable, {
      props: { rows: [], loading: false, truncated: false, title: 'Overdue' },
    })

    expect(wrapper.text()).toContain('There is no data behind this number')
  })

  it('says when the answer was cut', () => {
    const wrapper = mount(ReportDataTable, {
      props: { rows: [row()], loading: false, truncated: true, title: 'Overdue' },
    })

    expect(wrapper.text()).toContain('Only the first rows are shown.')
  })

  it('shows the loading state instead of an empty state while the rows are read', () => {
    const wrapper = mount(ReportDataTable, {
      props: { rows: [], loading: true, truncated: false, title: 'Overdue' },
    })

    expect(wrapper.text()).toContain('Loading data...')
    expect(wrapper.text()).not.toContain('There is no data behind this number')
  })
})
