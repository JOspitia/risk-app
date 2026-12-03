-- 012 - Fix the guard for `public.revoke_session`
-- 012 - Fix the guard for `public.revoke_session`
--
-- PROBLEM
--
-- The current guard requires the row to **already exist** in `revoked_sessions`:
--
--   if not exists (
--     select 1
--     from revoked_sessions s
--     join auth.users u on u.id = s.user_id
--     where s.session_id = p_session_id
--       and s.user_id = auth.uid()
--   ) then
--     raise exception 'Session does not belong to the authenticated user'
--       using errcode = '42501';
--   end if;
--
-- That is the very row the function is about to insert. As a result,
-- **the first sign-out always fails** with 42501: the session is not
-- revoked yet, so the row does not exist, so the guard rejects the
-- operation. The `POST /api/v1/auth/logout` endpoint could not
-- revoke any session.
--
-- HOW OWNERSHIP IS VERIFIED
--
-- The actual ownership of `session_id` is checked against `auth.sessions`, the
-- table where Supabase Auth stores active sessions. The JWT `session_id` claim
-- is the `id` of that row.
--
-- But `auth.sessions` **is not sufficient by itself**: when signing out
-- of Supabase (`signOut()`), GoTrue **deletes** the row from
-- `auth.sessions`. Verified against the local stack on 2026-11-28: after
-- `POST /auth/v1/logout`, the row disappears from the table.
--
-- The backend `POST /api/v1/auth/logout` arrives **after** the browser
-- `signOut()` (HU-01, section 7.4), so by then the
-- session is no longer in `auth.sessions`. Checking ownership against only
-- that table would make sign-out ineffective in the very case that
-- matters, and the token would remain valid until `exp`.
--
-- THEREFORE, THE GUARD HAS TWO CHECKS
--
-- 1. **The token claim.** The `session_id` being revoked must be
--    the one in the caller's token. This claim is signed inside the
--    JWT, and PostgREST leaves it in `request.jwt.claims` **after** verifying the
--    signature. Comparing against it is a cryptographic proof of
--    ownership that does not depend on whether the `auth.sessions` row still
--    row exists: it survives `signOut()`.
--
-- 2. **The active session in `auth.sessions`.** If the session is still active, it
--    must belong to the authenticated user. This is the explicit check against the
--    table, and it prevents revoking another person's session.
--
-- Both reject with 42501 when the session does not belong to the user. The second
-- uses `auth.sessions`; the first still works after
-- sign-out from Supabase.
--
-- The insert policy for `revoked_sessions` is also tightened: until now,
-- an authenticated user could insert a revocation for **any**
-- `session_id` as long as they supplied their own `user_id`, allowing them to
-- invalidate another person's token. Now they can revoke only the session in
-- their own token, which is all the use case needs.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. The token `session_id`, as a policy helper function
--
-- It lives in the `security` schema because the `revoked_sessions` policy
-- needs it, and policy helper functions have lived there since
-- migration 002. It is not `security definer`: it reads no tables, only the
-- GUC that PostgREST sets with the verified token claims.
-- -----------------------------------------------------------------------------

create or replace function security.token_session_id()
returns text
language sql
stable
as $$
  select case
    when nullif(current_setting('request.jwt.claims', true), '') is null then null
    else (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'session_id')
  end
$$;

comment on function security.token_session_id() is
  'session_id claim from the current request JWT. Null if the request has no token.';

-- -----------------------------------------------------------------------------
-- 2. Insert policy: only the session in the caller's token
--
-- Replace the policy; do not edit migration 002: already-applied migrations
-- must not be modified (SKILL.md 12.2).
-- -----------------------------------------------------------------------------

drop policy if exists sessions_insert on revoked_sessions;

create policy sessions_insert on revoked_sessions
  for insert to authenticated
  with check (
    security.is_user_active()
    and (
      (
        user_id = (select auth.uid())
        and session_id = security.token_session_id()
      )
      or security.user_has_permission('users.manage')
    )
  );

-- -----------------------------------------------------------------------------
-- 3. The `revoke_session` guard
--
-- The body changes; the signature and ACL do not. Therefore,
-- `create or replace` is safe: no previous version with the same
-- signature remains, and the grant from migration 010 remains valid.
-- -----------------------------------------------------------------------------

create or replace function public.revoke_session(
  p_session_id text,
  p_expires_at  timestamptz
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_claims        text;
  v_session_claim text;
begin
  -- 1. The session being revoked must be the one in the caller's token.
  --    The claim is signed: comparing it IS the proof of ownership, and does not
  --    depend on the session remaining active in `auth.sessions`.
  v_claims := nullif(current_setting('request.jwt.claims', true), '');
  if v_claims is not null then
    begin
      v_session_claim := v_claims::jsonb ->> 'session_id';
    exception when others then
      v_session_claim := null;
    end;
  end if;

  if v_session_claim is null or v_session_claim <> p_session_id then
    raise exception 'Session does not belong to the authenticated user'
      using errcode = '42501';
  end if;

  -- 2. If the session is still active in `auth.sessions`, it must belong to this
  --    user. Without this check, another person's `session_id` whose session was
  --    already signed out from Supabase could be revoked using any token.
  if exists (
    select 1
    from auth.sessions s
    where s.id::text = p_session_id
      and s.user_id is distinct from auth.uid()
  ) then
    raise exception 'Session does not belong to the authenticated user'
      using errcode = '42501';
  end if;

  -- 3. The record is append-only: the revocation expires with the token, and
  --    a row is never deleted to "unrevoke" a session (SKILL.md 5.3).
  insert into revoked_sessions (session_id, user_id, expires_at)
  values (p_session_id, auth.uid(), p_expires_at)
  on conflict (session_id) do update
    set revoked_at = now(),
        expires_at   = excluded.expires_at;
end;
$$;

comment on function public.revoke_session(text, timestamptz) is
  'Revokes the caller''s token session. Rejects any session_id that does not belong to the caller with 42501.';
