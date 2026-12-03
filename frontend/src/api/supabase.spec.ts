import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

import { supabase } from '@/api/supabase'

/**
 * The service key pattern is assembled from parts intentionally: if the full
 * pattern appeared in this file, the scanner would find it here and the test
 * would not prove anything.
 */
const SERVICE_KEY_PATTERN = new RegExp(['service', 'role'].join('[_-]?'), 'i')

function filesIn(directory: string): string[] {
  const files: string[] = []
  for (const entry of readdirSync(directory)) {
    const path = join(directory, entry)
    if (statSync(path).isDirectory()) {
      files.push(...filesIn(path))
      continue
    }
    // Tests are not part of the bundle, so they do not need to pass through here.
    if (path.endsWith('.spec.ts') || path.endsWith('.test.ts')) {
      continue
    }
    if (path.endsWith('.ts') || path.endsWith('.vue')) {
      files.push(path)
    }
  }
  return files
}

describe('Supabase client', () => {
  it('is created with the project URL and publishable key', () => {
    expect(supabase).toBeTruthy()
    expect(import.meta.env.VITE_SUPABASE_URL).toMatch(/^https?:\/\//)
    expect(import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY).toBeTruthy()
  })

  it('does not use the service key', () => {
    expect(import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY).not.toMatch(
      SERVICE_KEY_PATTERN,
    )
  })

  it('does not include the service key anywhere in the browser code', () => {
    // The service key bypasses RLS and must never be exposed in the browser bundle.
    // This test catches it before deployment. The frontend root is the working
    // directory when the test suite runs.
    const frontendRoot = join(process.cwd(), 'src')
    const offenders = filesIn(frontendRoot)
      .filter((path) => SERVICE_KEY_PATTERN.test(readFileSync(path, 'utf8')))
      .map((path) => path.slice(frontendRoot.length))

    expect(offenders).toEqual([])
  })
})
