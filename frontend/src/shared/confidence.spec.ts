import { describe, expect, it } from 'vitest'

import { confidenceLabel } from './confidence'

describe('confidenceLabel', () => {
  it.each([
    ['alta', 'High'],
    ['media', 'Medium'],
    ['baja', 'Low'],
    ['high', 'High'],
  ])('maps %s to %s', (value, expected) => {
    expect(confidenceLabel(value)).toBe(expected)
  })
})
