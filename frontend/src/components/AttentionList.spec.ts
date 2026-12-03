import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import AttentionList from '@/components/AttentionList.vue'
import type { Risk } from '@/services/risks'

/** The day the tests are written from. Every countdown is relative to it. */
const TODAY = new Date('2026-12-03T12:00:00Z')

const risk = {
  id: 'risk-1',
  document_id: 'document-1',
  document_name: 'pentest.pdf',
  analysis_id: null,
  key: 'C.1',
  title: 'Authorization issue',
  description: null,
  confidence: null,
  evidence: null,
  data: { code: 'C.1', severity: 'Critical' },
  detected_in_analysis: true,
  status: 'in_remediation',
  assignee: 'Alex Owner',
  target_date: '2026-12-20',
  decision: null,
  decision_at: null,
  notes: null,
  overdue: false,
  created_at: '2026-11-29T10:00:00Z',
  updated_at: '2026-11-29T10:00:00Z',
} satisfies Risk

type ListProps = { items: Risk[]; showSeverity?: boolean; emptyText?: string }

async function mountList(props: ListProps) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/risks', component: { template: '<div />' } }],
  })
  await router.push('/risks')
  await router.isReady()
  return mount(AttentionList, { props, global: { plugins: [router] } })
}

describe('AttentionList', () => {
  beforeEach(() => {
    // Only the clock is faked: the countdown must not depend on the day the
    // suite runs, and the promises of the router must still resolve.
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(TODAY)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('shows the code, the title, the report, the status, the owner, the deadline and the next action', async () => {
    const wrapper = await mountList({ items: [risk] })

    expect(wrapper.text()).toContain('C.1 · Authorization issue')
    expect(wrapper.text()).toContain('pentest.pdf · In remediation · Alex Owner')
    expect(wrapper.text()).toContain('Due in 17 days · Dec 20, 2026')
    expect(wrapper.text()).toContain('Record a follow-up')
  })

  it('says the owner is unassigned when the finding has none', async () => {
    const wrapper = await mountList({ items: [{ ...risk, assignee: null }] })

    expect(wrapper.text()).toContain('pentest.pdf · In remediation · Unassigned')
    expect(wrapper.text()).toContain('Assign an owner')
  })

  it('links the finding and its next action to the same detail', async () => {
    const wrapper = await mountList({ items: [risk] })

    const links = wrapper.findAll('a[href="/risks?document_id=document-1&risk_id=risk-1"]')
    expect(links).toHaveLength(2)
    expect(links[0]?.text()).toContain('Authorization issue')
    expect(links[1]?.text()).toBe('Record a follow-up')
  })

  it('shows the severity as reported only when it is asked for', async () => {
    const withoutSeverity = await mountList({ items: [risk] })
    expect(withoutSeverity.text()).not.toContain('Severity as reported')

    const withSeverity = await mountList({ items: [risk], showSeverity: true })
    expect(withSeverity.text()).toContain('Severity as reported: Critical')

    // An empty value is not a severity: nothing is drawn in its place.
    const withoutValue = await mountList({
      items: [{ ...risk, data: { code: 'C.1', severity: '   ' } }],
      showSeverity: true,
    })
    expect(withoutValue.text()).not.toContain('Severity as reported')
  })

  it('says there is nothing to attend when the list is empty', async () => {
    const wrapper = await mountList({ items: [] })

    expect(wrapper.text()).toContain('No vulnerabilities need attention.')
    expect(wrapper.find('ul').exists()).toBe(false)

    const custom = await mountList({ items: [], emptyText: 'No pending work.' })
    expect(custom.text()).toContain('No pending work.')
  })

  it('colors the left border and the deadline sentence from the deadline tone', async () => {
    const wrapper = await mountList({
      items: [
        { ...risk, id: 'overdue', target_date: '2026-11-30', overdue: true },
        { ...risk, id: 'warning', target_date: '2026-12-20' },
        { ...risk, id: 'neutral', target_date: '2027-03-01' },
        { ...risk, id: 'undated', target_date: null },
      ],
    })

    const rows = wrapper.findAll('li')
    expect(rows).toHaveLength(4)

    // The deadline is the second line of a row: report, status, and owner come first.
    expect(rows[0]?.classes()).toContain('border-error')
    expect(rows[0]?.findAll('p')[1]?.classes()).toContain('text-error-text')
    expect(rows[1]?.classes()).toContain('border-warning')
    expect(rows[1]?.findAll('p')[1]?.classes()).toContain('text-warning-text')
    expect(rows[2]?.classes()).toContain('border-border')
    expect(rows[2]?.findAll('p')[1]?.classes()).toContain('text-text-3')
    expect(rows[3]?.classes()).toContain('border-border')
    expect(rows[3]?.findAll('p')[1]?.classes()).toContain('text-text-3')
    expect(rows[3]?.text()).toContain('Follow-up required · No target date')
    expect(rows[3]?.text()).toContain('Set a target date')
  })

  it('never draws a key that is an internal identifier', async () => {
    const wrapper = await mountList({
      items: [{ ...risk, key: '12345678-1234-1234-1234-123456789012', data: {} }],
    })

    expect(wrapper.text()).toContain('Finding · Authorization issue')
    expect(wrapper.text()).not.toContain('12345678-1234-1234-1234-123456789012')
  })
})
