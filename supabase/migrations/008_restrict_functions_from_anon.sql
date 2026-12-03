-- =============================================================================
-- 008 — Remove RPC functions from `anon` reach
--
-- The Supabase advisor does not detect this, but the official RLS anti-pattern guide does.
-- Verified 2026-11-28.
--
-- -----------------------------------------------------------------------------
-- THE PROBLEM
--
-- `public` is the schema exposed by the Data API. Any role with `EXECUTE` on a
-- function in `public` can call it over HTTP, **without a token or session**: that role is `anon`.
--
-- The five RPC functions in `005_rpc_functions.sql` are `security definer`, so they
-- run with the owner's privileges (`postgres`, which has `BYPASSRLS`). RLS does NOT
-- protect them: the function, not RLS, makes the decision.
--
-- Verified against the local stack on 2026-11-28:
--
--     set role anon;
--     select revoke_session('fake-session', now() + interval '1 hour');
--     -- INSERT 0 1   <-- unauthenticated write
--
-- `revoke_session` performed no checks: any visitor without a token could revoke
-- any user's session if they knew its `session_id` (included in the JWT). This is an
-- authentication denial of service. The other three did validate document or job ownership,
-- so they failed, but accidentally rather than by design: any new function in `public` has the same issue.
--
-- `my_permissions()` was also reachable, although it returned an empty set without a session.
--
-- -----------------------------------------------------------------------------
-- THE FIX
--
-- Move the RPC functions to the `security` schema, which is not exposed through the Data
-- API, and revoke `EXECUTE` from `anon`.
--
-- The `security` schema already exists (migration 002) and contains policy helper
-- functions. It is the natural place for privileged functions in this project.
--
-- Revoking from `anon` in `public` is not enough: a new function would still be
-- reachable by default. Moving the functions means the Data API no longer exposes the
-- entry point, making the permission a second barrier rather than the only one.
--
-- What does NOT change: the functions remain `security definer` with
-- `set row_security = off` so they can read tables with the owner's privileges without
-- triggering themselves (ADR-35). What changes is **who** can call them.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Move functions to the `security` schema
--
-- Recreate them with the same body and `search_path`. Their `search_path` already
-- included `public, security` because they call helper functions in `security`.
-- -----------------------------------------------------------------------------

create schema if not exists security;

-- --- save_analysis -------------------------------------------------------

create or replace function security.save_analysis(
  p_document_id        uuid,
  p_template_id        uuid,
  p_template_version   int,
  p_model              text,
  p_total_chunks       int,
  p_executive_summary   text,
  p_risks             jsonb,
  p_summaries           jsonb,
  p_chunks             jsonb
)
returns uuid
language plpgsql
security definer
set search_path = public, security
set row_security = off
as $$
declare
  v_user_id  uuid;
  v_analysis_id uuid;
  v_previous_analysis uuid;
begin
  -- The document must belong to the authenticated user: row access is checked here,
  -- not only in the policy.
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
  -- nothing is deleted, and the previous result remains referenced.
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

  -- Chunks are rewritten: a new analysis of the same document has new chunks. The
  -- previous chunks are deleted because they belong to the analysis, not its history
  -- (history stores the result, not the raw chunks).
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

  -- Current analysis: update it if one already exists; otherwise insert it.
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

  -- History points to the analysis that replaced it.
  if v_previous_analysis is not null then
    update analysis_history
       set replaced_by = v_analysis_id
     where document_id = p_document_id
       and replaced_by is null;
  end if;

  -- The document is marked `completed`: the pipeline has finished.
  update documents
     set status = 'completed',
         error_message = null,
         updated_at = now()
   where id = p_document_id;

  return v_analysis_id;
end;
$$;

-- --- record_activity ----------------------------------------------------

create or replace function security.record_activity(
  p_job_id     uuid,
  p_report_id     text,
  p_type           text,
  p_message        text,
  p_start_page  int,
  p_end_page    int,
  p_duration_ms    int
)
returns void
language plpgsql
security definer
set search_path = public, security
set row_security = off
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

-- --- update_job -----------------------------------------------------

create or replace function security.update_job(
  p_job_id   uuid,
  p_status       text,
  p_progress     int,
  p_current_step  text,
  p_error_message        text
)
returns void
language plpgsql
security definer
set search_path = public, security
set row_security = off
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

-- --- my_permissions -----------------------------------------------------------

create or replace function security.my_permissions()
returns text[]
language sql stable
security definer
set search_path = public, security
set row_security = off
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

-- --- revoke_session ----------------------------------------------------------

create or replace function security.revoke_session(p_session_id text, p_expires_at timestamptz)
returns void
language plpgsql
security definer
set search_path = public, security
set row_security = off
as $$
begin
  -- The revoked session must belong to **the calling user**. Without this check,
  -- a visitor without a session could revoke anyone's session if they knew its `session_id`.
  -- Verified 2026-11-28: this was the gap that allowed unauthenticated writes.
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

-- -----------------------------------------------------------------------------
-- 2. Permissions: `authenticated` only, never `anon`
--
-- `anon` handles requests without a token. It must be the only role unable to reach
-- a privileged function.
--
-- Revoke explicitly from `anon`, not `public`: all roles inherit from `public`, and
-- revoking there also removes the permission from `authenticated`. Each `revoke` is
-- therefore followed by a `grant`.
-- -----------------------------------------------------------------------------

revoke execute on function security.save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) from anon;
grant  execute on function security.save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) to authenticated;

revoke execute on function security.record_activity(uuid, text, text, text, int, int, int) from anon;
grant  execute on function security.record_activity(uuid, text, text, text, int, int, int) to authenticated;

revoke execute on function security.update_job(uuid, text, int, text, text) from anon;
grant  execute on function security.update_job(uuid, text, int, text, text) to authenticated;

revoke execute on function security.my_permissions() from anon;
grant  execute on function security.my_permissions() to authenticated;

revoke execute on function security.revoke_session(text, timestamptz) from anon;
grant  execute on function security.revoke_session(text, timestamptz) to authenticated;

-- Policy helper functions are also closed to `anon`. Without a session they return
-- `false` or `{}`, so they did not grant access, but unnecessary `EXECUTE` is still
-- unnecessary: a new function relying on them would lack this barrier.
--
-- NOTE: revoke **explicitly** from `anon`, not `public`. All roles inherit from
-- `public`; revoking there also removes the permission from `authenticated`. The first
-- version of this migration did that, leaving policies unable to call their helpers
-- ("permission denied for function active_organization"). Verified 2026-11-28.
revoke execute on function security.active_organization() from anon;
revoke execute on function security.is_user_active() from anon;
revoke execute on function security.user_has_permission(text) from anon;
revoke execute on function security.is_member_of(uuid) from anon;
revoke execute on function security.document_is_visible(uuid) from anon;
revoke execute on function security.document_shared_with_user(uuid) from anon;
revoke execute on function security.document_belongs_to_user(uuid) from anon;
revoke execute on function security.document_belongs_to_organization(uuid) from anon;
revoke execute on function security.job_belongs_to_user(uuid) from anon;

-- Grant them back to `authenticated`, which needs them: policies run with the
-- request role's privileges.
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
-- 3. Remove the old functions from `public`
--
-- If left in place, they would remain reachable through the Data API. Remove them to
-- avoid two entry points to the same logic: the open `public` one and the restricted `security` one.
-- -----------------------------------------------------------------------------

drop function if exists save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb);
drop function if exists record_activity(uuid, text, text, text, int, int, int);
drop function if exists update_job(uuid, text, int, text, text);
drop function if exists my_permissions();
drop function if exists revoke_session(text, timestamptz);

-- -----------------------------------------------------------------------------
-- 4. `FORCE ROW LEVEL SECURITY`
--
-- Without this line, the table **owner** (`postgres`, which has `BYPASSRLS`) bypasses
-- RLS. This is what made point 1 exploitable: `security definer` functions ran with the owner's privileges.
--
-- With `FORCE`, RLS also applies to the owner. Functions in `security` can still read
-- what they need because they declare `set row_security = off`, disabling RLS **for that call**.
--
-- In other words: `FORCE` closes the door and `row_security = off` is the controlled
-- key used by privileged functions. Both are required.
--
-- Note: `FORCE` does not change `service_role` behavior; it has `BYPASSRLS` as a role,
-- not as the owner. The administration adapter (ADR-13) still sees everything as intended.
-- -----------------------------------------------------------------------------

alter table organizations                  force row level security;
alter table roles                           force row level security;
alter table permissions                        force row level security;
alter table role_permissions                    force row level security;
alter table profiles                        force row level security;
alter table organization_members         force row level security;
alter table revoked_sessions             force row level security;
alter table extraction_templates           force row level security;
alter table model_configurations             force row level security;
alter table documents                      force row level security;
alter table shared_documents          force row level security;
alter table chunks                         force row level security;
alter table document_analyses             force row level security;
alter table analysis_history              force row level security;
alter table jobs                        force row level security;
alter table job_activities             force row level security;
alter table audit_log                       force row level security;
