import { createClient } from '@supabase/supabase-js'

/**
 * Supabase client.
 *
 * This is the only place where the application communicates with Supabase Auth.
 * The backend does not issue tokens (HU-01 CA-03): the SDK issues and stores
 * them in the browser, and the frontend sends them with each request.
 *
 * The key is the **publishable** key (`VITE_SUPABASE_PUBLISHABLE_KEY`). The
 * service key never reaches the browser: it bypasses RLS and is public there.
 */
declare global {
  interface ImportMetaEnv {
    /**
     * Supabase project's publishable key.
     *
     * `frontend/env.d.ts` still declares `VITE_SUPABASE_ANON_KEY`, which is no
     * longer present in `.env`. This declaration stays here until that file is
     * updated.
     */
    readonly VITE_SUPABASE_PUBLISHABLE_KEY: string
  }
}

export const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL,
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY,
  {
    auth: {
      // The SDK stores the session in browser storage and restores it on reload
      // (HU-01 7.1). No custom persistence plugin is needed.
      persistSession: true,
      autoRefreshToken: true,
      // The application does not use OAuth callbacks: sessions are issued with
      // email and password.
      detectSessionInUrl: false,
    },
  },
)
