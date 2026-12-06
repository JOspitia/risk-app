-- 043 - Correct the advisor findings: the health view, a search path and two trigger functions
--
-- PROBLEM
--
-- 1. `public.health` is a view that runs with the privileges of its owner
--    (SECURITY DEFINER), which the Supabase advisor reports as an ERROR
--    (lint 0010). The view exists for the public readiness probe: it counts
--    the role and permission catalogs, so the probe can tell whether the
--    schema is applied and the matrix is loaded.
-- 2. `security.token_session_id()` has no `search_path` of its own, which
--    the advisor reports as a WARN (lint 0011).
-- 3. `public.protect_privileged_columns()` and
--    `public.record_job_completion_activity()` keep an EXECUTE grant for the
--    `anon` role, which the advisor reports as a WARN (lint 0028). Both are
--    trigger functions: nothing calls them through the Data API.
--
-- WHAT THIS FIXES
--
-- 1. The view is recreated with `security_invoker = true`, so it enforces the
--    permissions and the RLS policies of the querying role instead of the
--    ones of its owner. For that, the catalogs must be readable by the role
--    the probe uses, which is `anon`: the probe is a public endpoint and it
--    never reads with the service key, because bypassing RLS would make the
--    probe misrepresent what the server can see. The catalogs hold the role
--    keys and the permission keys: system reference data with no personal
--    data, which the interface already shows to a signed-in user. Two
--    policies therefore extend the read of those two catalogs to `anon`.
-- 2. The function gets a fixed `search_path`. It reads no relation: it only
--    reads the session claim of the JWT from a GUC.
-- 3. The EXECUTE grant is revoked from `public` and, explicitly, from
--    `anon`: a direct grant to `anon` survives a revoke from `public`.
--    PostgreSQL does not check the EXECUTE privilege of a trigger function
--    when the trigger fires, so the triggers keep working.
--
-- VERIFICATION
--
--    select reloptions from pg_class where relname = 'health';
--      {security_invoker=true}
--    select proconfig from pg_proc where proname = 'token_session_id';
--      {search_path=""}
--    select proacl from pg_proc
--      where proname = 'protect_privileged_columns';
--      {postgres=X/postgres,authenticated=X/postgres,service_role=X/postgres}
--    select proacl from pg_proc
--      where proname = 'record_job_completion_activity';
--      {postgres=X/postgres}
--    select get rls status of the catalogs:
--      select policyname, roles from pg_policies
--       where tablename in ('roles','permissions') order by policyname;
--      roles_read, roles_read_anon, permissions_read, permissions_read_anon

-- -----------------------------------------------------------------------------
-- 1. The health view reads with the privileges of the querying role.
-- -----------------------------------------------------------------------------

create or replace view public.health
with (security_invoker = true)
as
  select
    (select count(*) from public.roles) as roles_loaded,
    (select count(*) from public.permissions) as permissions_loaded;

comment on view public.health is
  'Schema status: number of loaded roles and permissions. Contains no personal data.';

revoke all on public.health from public;
grant select on public.health to anon, authenticated;

-- -----------------------------------------------------------------------------
-- 2. The catalogs are readable by the role the readiness probe uses.
-- -----------------------------------------------------------------------------

create policy roles_read_anon on public.roles
  for select to anon
  using (true);

create policy permissions_read_anon on public.permissions
  for select to anon
  using (true);

-- -----------------------------------------------------------------------------
-- 3. The helper that reads the session claim has a fixed search path.
-- -----------------------------------------------------------------------------

create or replace function security.token_session_id()
returns text
language sql
stable
set search_path = ''
as $$
  select case
    when nullif(current_setting('request.jwt.claims', true), '') is null then null
    else (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'session_id')
  end
$$;

-- -----------------------------------------------------------------------------
-- 4. The trigger functions are not callable by an anonymous visitor.
-- -----------------------------------------------------------------------------

revoke all on function public.protect_privileged_columns() from public;
revoke all on function public.protect_privileged_columns() from anon;
grant execute on function public.protect_privileged_columns() to authenticated, service_role;

revoke all on function public.record_job_completion_activity() from public;
revoke all on function public.record_job_completion_activity() from anon;
