import type { AuthSession } from '@supabase/supabase-js'
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { apiClient, errorFromResponse, setToken } from '@/api/client'
import { supabase } from '@/api/supabase'
import type { components } from '@/api/types'
import { usePermissionsStore } from '@/stores/permissions'

export type UserProfile = components['schemas']['SessionProfileResource']

/**
 * Message shown for invalid credentials.
 *
 * It is **the same** for an unknown email and an incorrect password
 * (HU-01 SP-01 and CA-02), so the UI does not reveal whether an email exists.
 */
export const INVALID_CREDENTIALS_MESSAGE = 'Wrong email or password'

/**
 * Message shown when an account has not been confirmed (HU-03 SP-13).
 *
 * Supabase returns "Email not confirmed": the credential is **valid**, but
 * the email confirmation link has not been used. This is **not an invalid
 * password**, so the message differs from the generic invalid-credentials
 * message and asks the person to check their email.
 */
export const EMAIL_NOT_CONFIRMED_MESSAGE =
  'The account email is not confirmed. Check the received email and use the confirmation link to sign in.'

/** Code returned by Auth for an unconfirmed account. */
const EMAIL_NOT_CONFIRMED_CODE = 'email_not_confirmed'

/** Error returned by Auth when sign-in fails. */
type SignInError = {
  code?: string | undefined
  message?: string | undefined
}

/**
 * Message to display for a failed sign-in.
 *
 * Every failure other than an unconfirmed account gets the same message, so
 * the UI does not reveal whether the email exists (HU-01 CA-02).
 */
function signInErrorMessage(error: SignInError | null): string {
  if (error === null) {
    return INVALID_CREDENTIALS_MESSAGE
  }
  const code = error.code ?? ''
  const message = error.message ?? ''
  if (
    code === EMAIL_NOT_CONFIRMED_CODE ||
    /email not confirmed/i.test(message)
  ) {
    return EMAIL_NOT_CONFIRMED_MESSAGE
  }
  return INVALID_CREDENTIALS_MESSAGE
}

export type SignInResult = { ok: true } | { ok: false; message: string }

export type ChangePasswordResult =
  | { ok: true; notice: string | null }
  | { ok: false; message: string }

export const useSessionStore = defineStore('session', () => {
  const session = ref<AuthSession | null>(null)
  const profile = ref<UserProfile | null>(null)
  /** The stored session has been read, so the route guard can decide. */
  const restored = ref(false)
  const loading = ref(false)

  const authenticated = computed(() => session.value !== null)
  const mustChangePassword = computed(
    () => profile.value?.must_change_password === true,
  )

  let restorationPromise: Promise<void> | null = null
  let profilePromise: Promise<void> | null = null
  let listening = false

  function applySession(newSession: AuthSession | null): void {
    session.value = newSession
    setToken(newSession?.access_token ?? null)
  }

  /** Clear the session, token, profile, and permissions. */
  function clearSession(): void {
    session.value = null
    profile.value = null
    setToken(null)
    // Permissions belong to the session that just ended. If retained, the next
    // person using this browser would inherit them.
    usePermissionsStore().clear()
  }

  async function loadProfile(): Promise<UserProfile | null> {
    if (profilePromise === null) {
      profilePromise = (async () => {
        const result = await apiClient.GET('/api/v1/auth/me')
        if (!result.response.ok) {
          throw errorFromResponse(result.error, result.response.status)
        }
        profile.value = result.data?.data ?? null
      })()
    }
    try {
      await profilePromise
    } finally {
      profilePromise = null
    }
    return profile.value
  }

  /**
   * Keep the store synchronized with Supabase authentication events: token
   * refresh, sign-out in another tab, or password update.
   */
  function listen(): void {
    if (listening) {
      return
    }
    listening = true
    supabase.auth.onAuthStateChange((event, newSession) => {
      if (event === 'SIGNED_OUT') {
        clearSession()
        return
      }
      if (newSession !== null) {
        applySession(newSession)
        if (profile.value === null) {
          // The session may have been created in another tab, so fetch the profile.
          void loadProfile().catch(() => {
            // Fetch the profile again on the next navigation.
          })
        }
      }
    })
  }

  /**
   * Restore the session after a page reload.
   *
   * `supabase.auth.getSession()` reads it from browser storage: the SDK
   * persists the session, not the application. This is idempotent; calling it
   * more than once does not reread storage.
   */
  async function restoreSession(): Promise<void> {
    if (restored.value) {
      return
    }
    if (restorationPromise !== null) {
      await restorationPromise
      return
    }
    restorationPromise = (async () => {
      try {
        const { data } = await supabase.auth.getSession()
        if (data.session !== null) {
          applySession(data.session)
          try {
            await loadProfile()
          } catch {
            // Fetch the profile again. If a 401 caused this, the HTTP client
            // clears the session and redirects to sign-in.
          }
        }
      } catch {
        // If storage cannot be read, continue without a session and show the
        // sign-in screen.
      } finally {
        restored.value = true
        listen()
      }
    })()
    try {
      await restorationPromise
    } finally {
      restorationPromise = null
    }
  }

  /**
   * Sign in with an email address and password.
   *
   * Supabase Auth handles sign-in; the backend does not issue tokens
   * (HU-01 CA-03). The profile is then fetched from `GET /api/v1/auth/me`.
   */
  async function signIn(
    email: string,
    password: string,
  ): Promise<SignInResult> {
    loading.value = true
    try {
      const { data, error } = await supabase.auth.signInWithPassword({
        email,
        password,
      })
      if (error !== null || data.session === null) {
        return { ok: false, message: signInErrorMessage(error) }
      }
      applySession(data.session)
      try {
        await loadProfile()
      } catch {
        // The session remains active even if the profile has not loaded.
      }
      return { ok: true }
    } finally {
      loading.value = false
    }
  }

  /**
   * Sign out and revoke the session.
   *
   * HU-01 section 7.4 defines the order: first call the SDK's `signOut()` to
   * invalidate the Supabase refresh token, then call
   * `POST /api/v1/auth/logout` to revoke the backend session. Capture the
   * token **before** SDK sign-out so the backend can still resolve it.
   */
  async function signOut(): Promise<void> {
    const token = session.value?.access_token ?? null

    try {
      await supabase.auth.signOut()
    } catch {
      // Revoke the session in the backend even if SDK sign-out fails.
    }

    if (token !== null) {
      try {
        await revokeOnBackend(token)
      } catch {
        // The local session has ended; the token will expire on its own.
      }
    }

    clearSession()
  }

  async function revokeOnBackend(token: string): Promise<void> {
    // Restore the captured token: SDK sign-out removed it from storage, and
    // the backend needs it to revoke the session.
    setToken(token)
    try {
      const result = await apiClient.POST('/api/v1/auth/logout')
      if (!result.response.ok) {
        throw errorFromResponse(result.error, result.response.status)
      }
    } finally {
      setToken(null)
    }
  }

  /**
   * Change the user's password.
   *
   * Supabase Auth owns the credential, so the password is changed with the
   * SDK's `updateUser`. The backend is then notified through
   * `POST /api/v1/auth/change-password` to clear `profiles.must_change_password`
   * and record the event.
   *
   * The frontend never writes to `profiles`. Allowing the browser to write to
   * the permissions table could let a user change their own role.
   */
  async function changePassword(
    newPassword: string,
  ): Promise<ChangePasswordResult> {
    const { error } = await supabase.auth.updateUser({ password: newPassword })
    if (error !== null) {
      return {
        ok: false,
        message: error.message || 'The password could not be changed',
      }
    }

    let notice: string | null = null
    const result = await apiClient.POST('/api/v1/auth/change-password')
    if (!result.response.ok) {
      // The password **has already** changed in Supabase; only clearing the flag
      // could not be confirmed. Show a notice because the next sign-in will
      // request another password change.
      notice =
        'The password was changed, but the server could not confirm it. It will be requested again on the next sign in.'
    }

    if (profile.value !== null) {
      profile.value = { ...profile.value, must_change_password: false }
    }

    return { ok: true, notice }
  }

  return {
    session,
    profile,
    restored,
    loading,
    authenticated,
    mustChangePassword,
    restoreSession,
    loadProfile,
    signIn,
    signOut,
    changePassword,
    clearSession,
  }
})
