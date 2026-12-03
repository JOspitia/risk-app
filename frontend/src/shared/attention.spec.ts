import { describe, expect, it } from 'vitest'

import { deadlineContext, nextAction } from './attention'

/** The day the tests are written from. Every countdown is relative to it. */
const TODAY = new Date('2026-12-03T12:00:00Z')

/** The date as the reader sees it, formatted exactly as the module formats it. */
function visibleDate(targetDate: string): string {
  const [year, month, day] = targetDate.split('-').map(Number)
  return new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' }).format(
    new Date(Date.UTC(year ?? 0, (month ?? 1) - 1, day ?? 1)),
  )
}

describe('deadlineContext', () => {
  it('says there is no target date when the finding has none', () => {
    expect(deadlineContext(null, false, TODAY)).toEqual({
      text: 'Follow-up required · No target date',
      tone: 'undated',
      days: null,
    })
  })

  it('counts the days a finding is overdue by when the API flags it', () => {
    const result = deadlineContext('2026-11-30', true, TODAY)
    expect(result.tone).toBe('critical')
    expect(result.days).toBe(-3)
    expect(result.text).toBe(`Overdue by 3 days · ${visibleDate('2026-11-30')}`)
  })

  it('treats a past date as overdue even when the API did not flag it', () => {
    const result = deadlineContext('2026-11-30', false, TODAY)
    expect(result.tone).toBe('critical')
    expect(result.text).toContain('Overdue by 3 days')
  })

  it('says due today on the target date', () => {
    const result = deadlineContext('2026-12-03', false, TODAY)
    expect(result.days).toBe(0)
    expect(result.tone).toBe('critical')
    expect(result.text).toBe(`Due today · ${visibleDate('2026-12-03')}`)
  })

  it('keeps seven days critical', () => {
    expect(deadlineContext('2026-12-10', false, TODAY).tone).toBe('critical')
  })

  it('turns amber from the eighth day to the thirtieth', () => {
    expect(deadlineContext('2026-12-11', false, TODAY).tone).toBe('warning')
    expect(deadlineContext('2027-01-02', false, TODAY).tone).toBe('warning')
  })

  it('stays neutral beyond thirty days', () => {
    const result = deadlineContext('2027-01-03', false, TODAY)
    expect(result.tone).toBe('neutral')
    expect(result.days).toBe(31)
    expect(result.text).toBe(`Due in 31 days · ${visibleDate('2027-01-03')}`)
  })

  it('uses the current day when no day is given', () => {
    const result = deadlineContext('2999-01-01', false)
    expect(result.tone).toBe('neutral')
    expect(result.days).toBeGreaterThan(30)
  })
})

describe('nextAction', () => {
  it('asks for an owner before anything else', () => {
    expect(nextAction({ status: 'open', assignee: null, target_date: '2026-12-20' }, TODAY)).toBe(
      'Assign an owner',
    )
  })

  it('asks for a target date when the finding has an owner and no date', () => {
    expect(nextAction({ status: 'open', assignee: 'Ana', target_date: null }, TODAY)).toBe(
      'Set a target date',
    )
  })

  it('asks for a follow-up when the deadline is overdue, today, or within seven days', () => {
    expect(
      nextAction(
        { status: 'open', assignee: 'Ana', target_date: '2026-11-30', overdue: true },
        TODAY,
      ),
    ).toBe('Record a follow-up')
    expect(nextAction({ status: 'open', assignee: 'Ana', target_date: '2026-12-03' }, TODAY)).toBe(
      'Record a follow-up',
    )
    expect(nextAction({ status: 'open', assignee: 'Ana', target_date: '2026-12-10' }, TODAY)).toBe(
      'Record a follow-up',
    )
  })

  it('names the step the status is waiting for when the deadline is far away', () => {
    const far = '2027-06-01'
    expect(nextAction({ status: 'pending_validation', assignee: 'Ana', target_date: far }, TODAY))
      .toBe('Validate the closure')
    expect(nextAction({ status: 'pending_retest', assignee: 'Ana', target_date: far }, TODAY))
      .toBe('Review the retest')
    expect(nextAction({ status: 'open', assignee: 'Ana', target_date: far }, TODAY))
      .toBe('Start remediation')
    expect(nextAction({ status: 'in_remediation', assignee: 'Ana', target_date: far }, TODAY))
      .toBe('Record a follow-up')
  })

  it('falls back to a neutral action for a status it does not know', () => {
    expect(nextAction({ status: 'accepted', assignee: 'Ana', target_date: '2027-06-01' }, TODAY))
      .toBe('Review the finding')
  })
})
