-- =============================================================================
-- 009 — Revoke `public` access to `security` functions
--
-- Migration 008 revoked `EXECUTE` from `anon`, but that was insufficient. Verified
-- 2026-11-28: in the cloud, `anon` could **still** execute all five functions.
--
-- -----------------------------------------------------------------------------
-- WHY
--
-- A function's ACL specifies who can execute it. The ACL for the `security` functions
-- in the cloud before this migration was:
--
--     {=X/postgres,postgres=X/postgres,authenticated=X/postgres}
--
-- The `=X/postgres` on the left is the **`public`** role, which means "any role" in
-- Postgres. `revoke execute ... from anon` removes the privilege explicitly granted to
-- `anon`, but **not** the privilege inherited from `public`; `anon` still inherits it and
-- can execute the function.
--
-- Why this went unnoticed locally: there, `anon` is a built-in Postgres role with
-- different attributes from Supabase's `anon` role. In the cloud, `anon` is a platform
-- role with `rolinherit = true` and retains inherited privileges. The difference appears only after deployment.
--
-- -----------------------------------------------------------------------------
-- THE FIX
--
-- Revoke from `public` and **grant the permission back to `authenticated`**. These are
-- two parts of the same change: all roles inherit from `public`, so revoking there removes it from everyone.
--
-- Order matters: first revoke from `public`, then grant to `authenticated`. Reversing
-- the order removes the grant.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. RPC functions
-- -----------------------------------------------------------------------------

revoke execute on function security.save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) from public;
grant  execute on function security.save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) to authenticated;

revoke execute on function security.record_activity(uuid, text, text, text, int, int, int) from public;
grant  execute on function security.record_activity(uuid, text, text, text, int, int, int) to authenticated;

revoke execute on function security.update_job(uuid, text, int, text, text) from public;
grant  execute on function security.update_job(uuid, text, int, text, text) to authenticated;

revoke execute on function security.my_permissions() from public;
grant  execute on function security.my_permissions() to authenticated;

revoke execute on function security.revoke_session(text, timestamptz) from public;
grant  execute on function security.revoke_session(text, timestamptz) to authenticated;

-- -----------------------------------------------------------------------------
-- 2. Policy helper functions
--
-- End users cannot write through these, but leaving `EXECUTE` granted to everyone
-- leaves an open door: any new function relying on them would be reachable.
--
-- Revoke **explicitly from both `public` and `anon`**. A privilege granted directly to
-- a role survives a revoke from the role it inherits from: removing the inherited privilege
-- is not the same as removing the direct one.
-- -----------------------------------------------------------------------------

revoke execute on function security.active_organization() from public;
revoke execute on function security.active_organization() from anon;
revoke execute on function security.is_user_active() from public;
revoke execute on function security.is_user_active() from anon;
revoke execute on function security.user_has_permission(text) from public;
revoke execute on function security.user_has_permission(text) from anon;
revoke execute on function security.is_member_of(uuid) from public;
revoke execute on function security.is_member_of(uuid) from anon;
revoke execute on function security.document_is_visible(uuid) from public;
revoke execute on function security.document_is_visible(uuid) from anon;
revoke execute on function security.document_shared_with_user(uuid) from public;
revoke execute on function security.document_shared_with_user(uuid) from anon;
revoke execute on function security.document_belongs_to_user(uuid) from public;
revoke execute on function security.document_belongs_to_user(uuid) from anon;
revoke execute on function security.document_belongs_to_organization(uuid) from public;
revoke execute on function security.document_belongs_to_organization(uuid) from anon;
revoke execute on function security.job_belongs_to_user(uuid) from public;
revoke execute on function security.job_belongs_to_user(uuid) from anon;

-- Grant them back to `authenticated`, which needs them: policies run with the request
-- role's privileges. If it cannot call them, the policy fails and **the row is not filtered**.
grant execute on function security.active_organization() to authenticated;
grant execute on function security.is_user_active() to authenticated;
grant execute on function security.user_has_permission(text) to authenticated;
grant execute on function security.is_member_of(uuid) to authenticated;
grant execute on function security.document_is_visible(uuid) to authenticated;
grant execute on function security.document_shared_with_user(uuid) to authenticated;
grant execute on function security.document_belongs_to_user(uuid) to authenticated;
grant execute on function security.document_belongs_to_organization(uuid) to authenticated;
grant execute on function security.job_belongs_to_user(uuid) to authenticated;

-- -----------------------------------------------------------------------------
-- 3. The `anon` role must not be able to use the schema either
--
-- With `USAGE` on the `security` schema, `anon` can at least try to call the functions.
-- Without `USAGE`, access is closed at both levels.
--
-- Revoke explicitly from both `public` and `anon`. In the cloud, the `security` schema
-- ACL was `{postgres=UC,authenticated=U,anon=U}`: `anon` had **direct** `USAGE`, not an
-- inherited grant. Revoking only from `public` left the permission in place.
-- -----------------------------------------------------------------------------

revoke usage on schema security from public;
revoke usage on schema security from anon;
grant  usage on schema security to authenticated;

-- -----------------------------------------------------------------------------
-- 4. Verification
--
-- Each function ACL must have no leading `=X` (the `public` role) and must include
-- `authenticated=X`:
--
--     {postgres=X/postgres,authenticated=X/postgres}
--
-- Verified against the cloud project on 2026-11-28.
-- -----------------------------------------------------------------------------
