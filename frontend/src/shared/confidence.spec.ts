import { describe, expect, it } from 'vitest'

import { confidenceLabel } from './confidence'

describe('confidenceLabel', () => {
  it.each([
    ['high', 'High'],
    ['medium', 'Medium'],
    ['low', 'Low'],
  ])('maps %s to %s', (value, expected) => {
    expect(confidenceLabel(value)).toBe(expected)
  })
})
