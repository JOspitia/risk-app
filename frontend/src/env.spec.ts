import { describe, expect, it } from 'vitest'

/**
 * Verify that Vite exposes the frontend environment variables.
 *
 * The bundler defines the `VITE_` prefix. A bad name does not fail at startup:
 * the variable reaches the browser as `undefined`, and the error appears in
 * the production browser console without a build warning.
 *
 * This test fails during the build when `.env` is invalid, which is the right
 * place to catch the problem.
 */
describe('variables de entorno', () => {
  it('exposes the Supabase URL', () => {
    expect(import.meta.env.VITE_SUPABASE_URL).toBeTruthy()
    expect(import.meta.env.VITE_SUPABASE_URL).toMatch(/^https?:\/\//)
  })

  it('exposes the Supabase publishable key', () => {
    expect(import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY).toBeTruthy()
  })

  it('exposes the API URL', () => {
    expect(import.meta.env.VITE_API_BASE_URL).toBeTruthy()
  })

  it('does not expose the service key', () => {
    // If a `service_role` key ever enters the browser bundle, this test catches
    // it. In the browser it is public and bypasses RLS.
    //
    // Only `VITE_` variables are checked because they are the **only** ones Vite
    // exposes in the bundle. Scanning the entire process environment would make
    // the test fail on variables outside the project (a system key, a
    // model-provider key, or a terminal variable), which says nothing about the
    // bundle. What matters is what reaches the browser.
    const expuestas = Object.entries(import.meta.env).filter(
      ([clave]) => clave.startsWith('VITE_') && /service_role|secret/i.test(clave),
    )
    expect(expuestas).toEqual([])
  })
})
