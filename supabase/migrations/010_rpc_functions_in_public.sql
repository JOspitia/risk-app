-- 010 - Return RPC functions to the `public` schema with restricted permissions
-- 010 - Return the RPC functions to the `public` schema with restricted permissions
--
-- PROBLEM
--
-- Migration 008 moved the five RPC functions to the `security` schema to
-- remove them from the reach of the `anon` role. The side effect was that they **stopped
-- being callable over HTTP**: PostgREST only resolves functions in exposed schemas,
-- and its default list is `public`. Verified on 2026-11-28 against the
-- cloud project: `POST /rest/v1/rpc/my_permissions` returned
--
--     PGRST202: Searched for the function public.my_permissions ... no matches
--
-- Schema-qualified variants (`rpc/security.my_permissions`, `rpc/public.my_permissions`)
-- do not work either: PostgREST does not accept a schema in the RPC route.
--
-- WHY THIS IS NOT SOLVED IN THE DASHBOARD
--
-- There would be two approaches that do not change code:
--
--   (a) Configure `extra_search_path` in Settings -> API -> Data API to expose
--       `security` in the Data API `search_path`.
--   (b) Configure `db_schemas = "public,security"`.
--
-- Both require a manual change in each project dashboard and are not
-- stored in code, so `supabase db reset` or a new project would
-- lose them. This project deploys through versioned migrations: anything not in
-- a migration is not deployed.
--
-- APPROACH
--
-- Return the functions to `public` **with the correct ACL**. Moving them is not enough:
-- revoke from `public` (the role everyone inherits from), then grant
-- permission to `authenticated`, in that order.
--
-- This satisfies both requirements:
--
--   - `anon` cannot execute them. Verified with `set role anon` in the test suite.
--   - The backend and frontend call them over HTTP, as ADR-04 specifies for
--     data access.
--
-- The actual protection for these functions is not the ACL: they are all
-- `security definer` with `set row_security = off` and **check ownership
-- in their own bodies** (`auth.uid()`, `security.user_has_permission(...)`).
-- A function invoked without a session cannot do anything useful: it only
-- fails its internal check and returns an error. The ACL reduces
-- noise; the function body is the gate.
--
-- -----------------------------------------------------------------------------
-- NOTE ABOUT THE `security` SCHEMA
--
-- The `security` schema **remains**. The nine RLS helper functions remain there:
-- (`active_organization`, `is_user_active`, ...); they do
-- need a separate schema to avoid triggering RLS recursion (ADR-35).
-- The change is that the five business RPC functions return to `public`.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. The five RPC functions return to `public`
--
-- The function bodies do not change: these are the same functions already
-- verified in the cloud. Only the schema changes.
-- -----------------------------------------------------------------------------

create or replace function public.save_analysis(
  p_document_id      uuid,
  p_template_id      uuid,
  p_template_version integer,
  p_model            text,
  p_total_chunks     integer,
  p_executive_summary text,
  p_risks           jsonb,
  p_summaries         jsonb,
  p_chunks           jsonb
)
returns uuid
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_user_id  uuid;
  v_analysis_id uuid;
  v_previous_analysis uuid;
begin
  -- The document must belong to the authenticated user: row-level permission is
  -- checked here, not only in the policy.
  select d.user_id, d.organization_id
    into v_user_id
    from documents d
   where d.id = p_document_id
     and d.deleted_at is null
     and d.user_id = auth.uid();

  if v_user_id is null then
    raise exception 'Document not found or does not belong to the user'
      using errcode = 'P0002';
  end if;

  if not security.user_has_permission('documents.analyze') then
    raise exception 'Permission to analyze is required'
      using errcode = '42501';
  end if;

  -- The previous current analysis moves to history (ADR-25). History is append-only:
  -- Nothing is deleted; the previous result remains referenced.
  select id into v_previous_analysis
    from document_analyses
   where document_id = p_document_id;

  if v_previous_analysis is not null then
    insert into analysis_history (
      document_id, user_id, template_id, template_version, model,
      executive_summary, risks, summaries, created_at
    )
    select
      document_id, user_id, template_id, template_version, model,
      executive_summary, risks, summaries, now()
    from document_analyses
    where id = v_previous_analysis;
  end if;

  -- Chunks are rewritten: a new analysis for the same document has
  -- new chunks. The previous ones are deleted because they belong to the analysis, not
  -- the history (which stores the result, not the raw chunks).
  delete from chunks where document_id = p_document_id;

  insert into chunks (
    document_id, user_id, chunk_index, start_page, end_page,
    summary, structured_data
  )
  select
    p_document_id,
    v_user_id,
    (b ->> 'chunk_index')::int,
    (b ->> 'start_page')::int,
    (b ->> 'end_page')::int,
    b ->> 'summary',
    coalesce(b -> 'structured_data', '{}'::jsonb)
  from jsonb_array_elements(p_chunks) as b;

  -- The current analysis: update it if one exists; otherwise insert it.
  insert into document_analyses (
    document_id, user_id, template_id, template_version, model,
    total_chunks, executive_summary, risks, summaries
  )
  values (
    p_document_id, v_user_id, p_template_id, p_template_version, p_model,
    p_total_chunks, p_executive_summary, p_risks, p_summaries
  )
  on conflict (document_id) do update
    set template_id      = excluded.template_id,
        template_version = excluded.template_version,
        model            = excluded.model,
        total_chunks     = excluded.total_chunks,
        executive_summary = excluded.executive_summary,
        risks           = excluded.risks,
        summaries         = excluded.summaries,
        created_at         = now()
  returning id into v_analysis_id;

  -- The history points to the analysis that replaced it.
  if v_previous_analysis is not null then
    update analysis_history
       set replaced_by = v_analysis_id
     where document_id = p_document_id
       and replaced_by is null;
  end if;

  -- The document moves to `completed`: the pipeline has finished.
  update documents
     set status = 'completed',
         error_message = null,
         updated_at = now()
   where id = p_document_id;

  return v_analysis_id;
end;
$$;

create or replace function public.record_activity(
  p_job_id     uuid,
  p_report_id     text,
  p_type           text,
  p_message        text,
  p_start_page  integer,
  p_end_page     integer,
  p_duration_ms    integer
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  if not exists (
    select 1
    from jobs t
    where t.id = p_job_id
      and t.user_id = auth.uid()
  ) then
    raise exception 'Job not found or does not belong to the user'
      using errcode = 'P0002';
  end if;

  insert into job_activities (
    job_id, report_id, type, message,
    start_page, end_page, duration_ms
  )
  values (
    p_job_id, p_report_id, p_type, p_message,
    p_start_page, p_end_page, p_duration_ms
  )
  on conflict (job_id, report_id) do nothing;
end;
$$;

create or replace function public.update_job(
  p_job_id   uuid,
  p_status       text,
  p_progress     integer,
  p_current_step  text,
  p_error_message        text
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  if not exists (
    select 1
    from jobs t
    where t.id = p_job_id
      and t.user_id = auth.uid()
  ) then
    raise exception 'Job not found or does not belong to the user'
      using errcode = 'P0002';
  end if;

  update jobs
     set status          = coalesce(p_status, status),
         progress        = coalesce(p_progress, progress),
         current_step     = coalesce(p_current_step, current_step),
         error_message   = p_error_message,
         started_at     = coalesce(started_at, case when p_status = 'in_progress' then now() end),
         finished_at   = case
                             when p_status in ('completed', 'error', 'canceled') then now()
                             else null
                           end,
         duration_ms     = case
                             when p_status in ('completed', 'error', 'canceled')
                               and started_at is not null
                             then extract(epoch from (now() - started_at)) * 1000
                             else duration_ms
                           end,
         last_heartbeat_at = now()
   where id = p_job_id;
end;
$$;

create or replace function public.my_permissions()
returns text[]
language sql
stable
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
  select coalesce(array_agg(distinct rp.permission), '{}')
    from organization_members m
    join role_permissions rp on rp.role = m.role
    join profiles p on p.id = m.user_id
   where m.user_id = auth.uid()
     and m.organization_id = security.active_organization()
     and p.active
     and p.deleted_at is null;
$$;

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
begin
  -- The session being revoked must belong to **the calling user**. Without this
  -- check, an unauthenticated visitor could revoke anyone else's session
  -- if they knew its `session_id`. Verified on 2026-11-28: this was the gap that
  -- allowed unauthenticated writes.
  if not exists (
    select 1
    from revoked_sessions s
    join auth.users u on u.id = s.user_id
    where s.session_id = p_session_id
      and s.user_id = auth.uid()
  ) then
    raise exception 'Session does not belong to the authenticated user'
      using errcode = '42501';
  end if;

  insert into revoked_sessions (session_id, user_id, expires_at)
  values (p_session_id, auth.uid(), p_expires_at)
  on conflict (session_id) do update
    set revoked_at = now(),
        expires_at   = excluded.expires_at;
end;
$$;

-- The copies in the `security` schema are removed: otherwise two functions with
-- the same database name remain, and the `public` function is not the only one. They are
-- dropped with `cascade` because no policy references them by their
-- qualified names (policies use `security.active_organization()` and
 -- the helper functions remain there).
drop function if exists security.save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) cascade;
drop function if exists security.record_activity(uuid, text, text, text, int, int, int) cascade;
drop function if exists security.update_job(uuid, text, int, text, text) cascade;
drop function if exists security.my_permissions() cascade;
drop function if exists security.revoke_session(text, timestamptz) cascade;

-- -----------------------------------------------------------------------------
-- 2. The RPC function ACL
--
-- Order matters: first revoke from the `public` role (the role everyone
-- inherits from), then grant permission to `authenticated`. In the opposite order, the grant
-- the grant is lost.
--
-- Verified on 2026-11-28 in the cloud: revoking only from `anon` is insufficient because
-- the privilege inherited from `public` remains. The ACL must be:
--
--     {postgres=X/postgres,authenticated=X/postgres}
--
-- Without the `=X` on the left, which represents the `public` role.
--
-- Also revoke **explicitly from `anon`**, not only from `public`. Migration
-- 008 left a direct `EXECUTE` privilege for `anon`, and revoking from the role
-- a direct privilege survives a `revoke` from `public`: revoking from the role
-- it inherits from does not remove a permission granted directly.
--
-- Verified on 2026-11-28 in the local stack: with `revoke` only from `public`,
-- the ACL for all five functions was
--
--     {postgres=X,anon=X,authenticated=X,service_role=X}
--
-- and `set role anon` executed them without error. With the explicit revoke from `anon`,
-- the ACL is
--
--     {postgres=X/postgres,authenticated=X/postgres,service_role=X/postgres}
--
-- -----------------------------------------------------------------------------

revoke execute on function public.save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) from public;
revoke execute on function public.save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) from anon;
grant  execute on function public.save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) to authenticated;

revoke execute on function public.record_activity(uuid, text, text, text, int, int, int) from public;
revoke execute on function public.record_activity(uuid, text, text, text, int, int, int) from anon;
grant  execute on function public.record_activity(uuid, text, text, text, int, int, int) to authenticated;

revoke execute on function public.update_job(uuid, text, int, text, text) from public;
revoke execute on function public.update_job(uuid, text, int, text, text) from anon;
grant  execute on function public.update_job(uuid, text, int, text, text) to authenticated;

revoke execute on function public.my_permissions() from public;
revoke execute on function public.my_permissions() from anon;
grant  execute on function public.my_permissions() to authenticated;

revoke execute on function public.revoke_session(text, timestamptz) from public;
revoke execute on function public.revoke_session(text, timestamptz) from anon;
grant  execute on function public.revoke_session(text, timestamptz) to authenticated;

-- -----------------------------------------------------------------------------
-- 3. Verification
--
-- Each ACL must have no `=X` on the left and must include
-- `authenticated=X`.
-- -----------------------------------------------------------------------------
