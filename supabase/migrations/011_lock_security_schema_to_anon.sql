-- 011 - Restrict the `security` schema for the `anon` role
-- 011 - Restrict the `security` schema to the `anon` role
--
-- Migration 009 closed the functions to the `public` role, but in the cloud the schema ACL
-- the `security` schema ACL was:
--
--     {postgres=UC/postgres,authenticated=U/postgres,anon=U/postgres}
--
-- `anon=U` is a **direct** privilege, not an inherited one. Migration 008
-- granted it explicitly, so the `revoke ... from public` in 009 did not
-- remove it: revoking from an inherited role does not remove a permission that was
-- directly to a specific role.
--
-- Having `USAGE` on `security` does not allow `anon` to execute the helper
-- functions (their ACLs already exclude `anon`, verified 2026-11-28). But it leaves
-- the door ajar: any new function created in that schema
-- would be reachable by `anon`, and `anon` can enumerate the schema.
--
-- This migration closes both gaps:
--
--   - `USAGE` on the `security` schema only for `authenticated` (and `postgres`).
--   - `EXECUTE` on the nine helper functions only for `authenticated`.
--
-- With `FORCE ROW LEVEL SECURITY` on all 17 tables (migration 008), and these
-- functions defined as `security definer` with `set row_security = off`, policies
-- continue to work: policies run with the privileges of the request role,
-- and `authenticated` can call them.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Schema usage
--
-- Order matters: revoke first (from `public` and explicitly from `anon`),
-- then grant. In the reverse order, the grant is lost.
-- -----------------------------------------------------------------------------

revoke usage on schema security from public;
revoke usage on schema security from anon;
grant  usage on schema security to authenticated;

-- -----------------------------------------------------------------------------
-- 2. Policy helper functions
--
-- Revoking from `public` is insufficient for the same reason: `anon` may have a
-- direct privilege. Revoke from both roles.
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
-- 3. Verification
--
-- The schema ACL must be:
--
--     {postgres=UC/postgres,authenticated=U/postgres}
--
-- The ACL for each helper function must be:
--
--     {postgres=X/postgres,authenticated=X/postgres}
--
-- Verified against the cloud project on 2026-11-28.
-- -----------------------------------------------------------------------------
