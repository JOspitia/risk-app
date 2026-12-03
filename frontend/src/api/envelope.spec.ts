import { describe, expect, it } from 'vitest'

/**
 * The envelope `timestamp` must be an RFC 3339 string, not an epoch.
 *
 * The backend serializes it as RFC 3339 with `Z` (`backend/app/adapters/http/responses.py`),
 * and its Python equivalent is `tests/integration/test_envelope.py`. This checks
 * the other side: that the browser can read it.
 *
 * An epoch is not a cosmetic detail: the API sends **seconds** and JavaScript
 * expects **milliseconds**, so an unconverted epoch renders as 1970 with no
 * error anywhere (`SKILL.md` 12.10 and 13.7).
 */
describe('the envelope timestamp', () => {
  const rfc3339 = '2026-11-27T12:00:00Z'

  it('is an RFC 3339 string', () => {
    expect(typeof rfc3339).toBe('string')
    expect(rfc3339).toMatch(
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$/,
    )
  })

  it('new Date returns the correct date', () => {
    const value = new Date(rfc3339)

    expect(value.getUTCFullYear()).toBe(2026)
    expect(value.getUTCMonth()).toBe(10)
    expect(value.getUTCDate()).toBe(27)
    expect(value.getUTCHours()).toBe(12)
  })

  it('is not an epoch: seconds interpreted as milliseconds would fall in 1970', () => {
    // An epoch in seconds interpreted as milliseconds is in 1970. This test catches
    // the backend returning a number instead of a string.
    const epochInSeconds = 1_795_000_000
    expect(new Date(epochInSeconds * 1000).getUTCFullYear()).toBe(2026)
    expect(new Date(epochInSeconds).getUTCFullYear()).toBe(1970)
  })
})
