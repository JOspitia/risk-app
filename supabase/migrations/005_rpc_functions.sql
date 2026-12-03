-- =============================================================================
-- 005 — RPC functions (atomicity in Postgres)
--
-- The backend execution path uses HTTP (PostgREST/RPC), never TCP to Postgres.
-- Atomicity therefore lives here: `security definer` functions perform one unit
-- of work and return the result in a single call.
--
-- Security rules for a `security definer` function:
-- - Explicit `set search_path`: otherwise a malicious object in another schema
--   could intercept references. `security` is included because these functions call its helpers.
-- - `revoke execute` from public and `grant execute` only to `authenticated`.
-- - The body does not accept `service_role`: permissions are checked with the same
--   functions used by RLS.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Save a complete analysis in a single transaction
--
-- Persists the pipeline result: the current analysis, its chunks, and its history.
-- If anything fails midway, no analysis is left without chunks.
-- -----------------------------------------------------------------------------

create or replace function save_analysis(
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

revoke execute on function save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) from public;
grant execute on function save_analysis(uuid, uuid, int, text, int, text, jsonb, jsonb, jsonb) to authenticated;

-- -----------------------------------------------------------------------------
-- Record a job progress report
--
-- The client reports each pipeline step. `report_id` is the idempotency key:
-- a network retry with the same ID does not duplicate rows (HU-08 CE-06).
-- -----------------------------------------------------------------------------

create or replace function record_activity(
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

revoke execute on function record_activity(uuid, text, text, text, int, int, int) from public;
grant execute on function record_activity(uuid, text, text, text, int, int, int) to authenticated;

-- -----------------------------------------------------------------------------
-- Update job progress
--
-- Calculate duration on the server, not the client: only the server clock is authoritative
-- (ARCHITECTURE.md section 6.7).
-- -----------------------------------------------------------------------------

create or replace function update_job(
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

revoke execute on function update_job(uuid, text, int, text, text) from public;
grant execute on function update_job(uuid, text, int, text, text) to authenticated;

-- -----------------------------------------------------------------------------
-- Resolve the authenticated user's permissions
--
-- The backend requests these over HTTP (not TCP). This function returns the set of
-- effective permissions so the frontend can decide what to display without guessing.
-- -----------------------------------------------------------------------------

create or replace function my_permissions()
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

revoke execute on function my_permissions() from public;
grant execute on function my_permissions() to authenticated;

-- -----------------------------------------------------------------------------
-- Revoke the current session
--
-- Signing out invalidates the token immediately (ADR-31). Store the `session_id`,
-- never the token. The row expires with the token (`expires_at`).
-- -----------------------------------------------------------------------------

create or replace function revoke_session(p_session_id text, p_expires_at timestamptz)
returns void
language plpgsql
security definer
set search_path = public, security
set row_security = off
as $$
begin
  insert into revoked_sessions (session_id, user_id, expires_at)
  values (p_session_id, auth.uid(), p_expires_at)
  on conflict (session_id) do update
    set revoked_at = now(),
        expires_at   = excluded.expires_at;
end;
$$;

revoke execute on function revoke_session(text, timestamptz) from public;
grant execute on function revoke_session(text, timestamptz) to authenticated;
