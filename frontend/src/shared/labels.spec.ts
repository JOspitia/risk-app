import { describe, expect, it } from 'vitest'

import { STATUS_OPTIONS, humanizeKey, roleLabel, statusLabel } from './labels'

describe('humanizeKey', () => {
  it('replaces the underscores and capitalizes the first letter', () => {
    expect(humanizeKey('in_remediation')).toBe('In remediation')
  })

  it('keeps a key that is already a single word readable', () => {
    expect(humanizeKey('severity')).toBe('Severity')
  })

  it('returns an em dash for an empty key, because an empty label says nothing', () => {
    expect(humanizeKey('   ')).toBe('—')
  })
})

describe('statusLabel', () => {
  it.each([
    ['open', 'Open'],
    ['in_remediation', 'In remediation'],
    ['pending_retest', 'Pending retest'],
    ['pending_validation', 'Pending validation'],
    ['accepted', 'Accepted'],
    ['closed', 'Closed'],
  ])('maps %s to %s', (value, expected) => {
    expect(statusLabel(value)).toBe(expected)
  })

  it('humanizes an unknown status instead of showing the stored key', () => {
    expect(statusLabel('pending_approval')).toBe('Pending approval')
  })
})

describe('roleLabel', () => {
  it.each([
    ['admin', 'Administrator'],
    ['analyst', 'Analyst'],
    ['auditor', 'Auditor'],
  ])('maps %s to %s', (value, expected) => {
    expect(roleLabel(value)).toBe(expected)
  })

  it('humanizes an unknown role instead of showing the stored key', () => {
    expect(roleLabel('security_lead')).toBe('Security lead')
  })
})

describe('STATUS_OPTIONS', () => {
  it('offers the six statuses of the domain, in the order the domain declares them', () => {
    expect(STATUS_OPTIONS.map((option) => option.value)).toEqual([
      'open',
      'in_remediation',
      'pending_retest',
      'pending_validation',
      'accepted',
      'closed',
    ])
  })

  it('labels every option, so a form never shows a key', () => {
    expect(STATUS_OPTIONS.every((option) => option.text.length > 0)).toBe(true)
  })
})
