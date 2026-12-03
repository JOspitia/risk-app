import createClient from 'openapi-fetch'

import { supabase } from './supabase'
import type { components, paths } from './types'

export type ErrorDetail = components['schemas']['DetalleError']

/**
 * API error.
 *
 * The API always returns the same envelope (`success`, `message`, `data`,
 * `errors`, `timestamp`). The error includes the HTTP status and a
 * machine-readable code: `no_autenticado`, `perfil_inexistente`, ...
 */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly detail: string

  constructor(status: number, code: string, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.detail = detail
  }
}

/**
 * The token sent in the `Authorization` header.
 *
 * It lives here and nowhere else: **no application `fetch` writes this header
 * manually** (SKILL.md 11.2). The store updates it when the session changes,
 * and logout restores the captured token so the backend session can be revoked
 * after `signOut`.
 */
let currentToken: string | null = null

/** A 401 has already been handled: do not redirect again until a new session starts. */
let handled401 = false

export function setToken(token: string | null): void {
  currentToken = token
  if (token !== null) {
    // A new session re-enables 401 handling.
    handled401 = false
  }
}

export function getCurrentToken(): string | null {
  return currentToken
}

/** Download an authenticated binary using the API client's origin and token. */
export async function downloadFile(path: string): Promise<Response> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL
  const url = new URL(path, baseUrl)
  const headers = new Headers()
  const token = currentToken ?? (await getSupabaseToken())
  if (token !== null) headers.set('Authorization', `Bearer ${token}`)
  const response = await globalThis.fetch(url, { headers: headers })
  if (response.status === 401) await handleUnauthenticated()
  return response
}

/** Send an authenticated request outside OpenAPI while keeping token handling centralized. */
export async function authenticatedRequest(path: string, init: RequestInit = {}): Promise<Response> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL
  const url = new URL(path, baseUrl)
  const headers = new Headers(init.headers)
  const token = currentToken ?? (await getSupabaseToken())
  if (token !== null) headers.set('Authorization', `Bearer ${token}`)
  const response = await globalThis.fetch(url, { ...init, headers })
  if (response.status === 401) await handleUnauthenticated()
  return response
}

/**
 * Handles an unauthenticated response from the backend.
 *
 * Registered in `main.ts` to clear the session and return to sign-in. Using a
 * callback keeps the HTTP client independent from the store and router, avoiding
 * a circular import between these modules.
 */
export type UnauthenticatedHandler = () => void | Promise<void>

let unauthenticatedHandler: UnauthenticatedHandler | null = null

export function registerUnauthenticatedHandler(
  handler: UnauthenticatedHandler | null,
): void {
  unauthenticatedHandler = handler
}

async function handleUnauthenticated(): Promise<void> {
  if (handled401) {
    return
  }
  handled401 = true
  await unauthenticatedHandler?.()
}

async function getSupabaseToken(): Promise<string | null> {
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}

/**
 * HTTP API client.
 *
 * A single interceptor adds the bearer token and handles 401 responses. Types
 * come from the generated backend OpenAPI definitions (`api/types.ts`).
 */
export const apiClient = createClient<paths>({
  baseUrl: import.meta.env.VITE_API_BASE_URL,
  // Resolve `fetch` on each call instead of when creating the client. Otherwise,
  // the client would always use the original `fetch` reference and tests could
  // not intercept it.
  fetch: (request) => globalThis.fetch(request),
})

// A single interceptor adds the bearer token and handles 401 responses. The
// global middleware is registered with `use`: in `createClient`, middleware is
// applied per request.
apiClient.use({
  async onRequest({ request }) {
    const token = currentToken ?? (await getSupabaseToken())
    if (token !== null) {
      request.headers.set('Authorization', `Bearer ${token}`)
    }
  },
  async onResponse({ response }) {
    if (response.status === 401) {
      await handleUnauthenticated()
    }
  },
})

type ErrorEnvelope = {
  message: string
  errors: ErrorDetail[]
}

/**
 * Reads the error envelope from a response.
 *
 * OpenAPI does not document error responses, so the body is untyped. Validate
 * it at the boundary; malformed envelopes produce a generic error with the HTTP
 * status rather than an `undefined` value disguised as an error.
 */
function readErrorEnvelope(error: unknown): ErrorEnvelope | null {
  if (typeof error !== 'object' || error === null) {
    return null
  }
  const record = error as Record<string, unknown>
  const message = record['message']
  if (typeof message !== 'string') {
    return null
  }
  const errors: ErrorDetail[] = []
  const list = record['errors']
  if (Array.isArray(list)) {
    for (const item of list) {
      if (typeof item !== 'object' || item === null) {
        continue
      }
      const fields = item as Record<string, unknown>
      const code = fields['codigo']
      // The API emits `detail` (`DetalleError`); `codigo` stays as it is:
      // the machine-readable code is a public contract.
      const detail = fields['detail']
      if (typeof code === 'string' && typeof detail === 'string') {
        errors.push({ codigo: code, detail: detail })
      }
    }
  }
  return { message: message, errors: errors }
}

/**
 * Converts an error response body into an `ApiError`.
 *
 * `code` is the machine-readable identifier; `detail` is the explanation
 * shown to the reader.
 */
export function errorFromResponse(error: unknown, status: number): ApiError {
  const envelope = readErrorEnvelope(error)
  if (envelope === null) {
    return new ApiError(
      status,
      'error_desconocido',
      `The API returned status ${status}`,
    )
  }
  const first = envelope.errors[0]
  if (first === undefined) {
    return new ApiError(status, 'error_desconocido', envelope.message)
  }
  return new ApiError(status, first.codigo, first.detail)
}
