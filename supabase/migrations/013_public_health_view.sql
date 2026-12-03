-- 013 - Public view confirming that the schema is applied
-- 013 - Public view confirming that the schema is applied
--
-- PROBLEM
--
-- `docs/ARCHITECTURE.md` 8.1 specifies that the probe must query a
-- public view confirming that the database responds and migrations are
-- applied:
--
--     create or replace view public.health as
--       select
--         (select count(*) from public.roles) as roles_loaded,
--         (select count(*) from public.permissions) as permissions_loaded;
--
-- This view did not exist in any migration. The probe always returned 200 and
-- did not check the database: a healthy container and a failed database looked identical.
--
-- WHAT THIS FIXES
--
-- The view feeds `GET /ready`, the **readiness probe**, which is
-- different from `GET /health`, the **liveness probe**:
--
-- - `/health` checks the process. It is queried by the container
--   `HEALTHCHECK`, which only checks the exit code. If it depended on the database,
--   a Supabase outage would repeatedly restart a healthy FastAPI container.
-- - `/ready` checks the database. If Supabase does not respond, or the schema has not
--   been applied, it returns 503 and the orchestrator stops sending traffic instead
--   instead of restarting processes.
--
-- WHY IT IS PUBLIC
--
-- The view counts system catalog entries, not personal data: no email addresses or
-- assigned roles, or documents. Therefore it is readable by `anon` and
-- `authenticated`, so the probe **does not need the service key**: with
-- the service key, RLS would not apply and the probe would misrepresent what
-- the server actually sees.
--
-- `roles_loaded = 0` means the schema **is not applied**: without the
-- role matrix and permissions, there are no permissions to resolve.

create or replace view public.health as
  select
    (select count(*) from public.roles) as roles_loaded,
    (select count(*) from public.permissions) as permissions_loaded;

comment on view public.health is
  'Schema status: number of loaded roles and permissions. Contains no personal data.';

-- The view runs with its owner's permissions, so without these grants
-- no one could read it. Access is granted only to the two roles used by the probe.
revoke all on public.health from public;
grant select on public.health to anon, authenticated;
