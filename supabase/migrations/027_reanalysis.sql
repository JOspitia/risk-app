-- 027 - Reanalysis with the current template
-- 027 - Reanalysis with the current template
--
-- HU-10 (T1). The `open_job` RPC (migration 022, updated in 026) cannot
-- open a reanalysis:
--
-- 1. it rejects documents in `completed`, which are precisely those already
--    analyzed and eligible for reanalysis,
-- 2. it hardcodes `type = 'analysis'`, while reanalysis is a job with its own
--    type (CA-03),
-- 3. it does not check whether the current template **changed** since the
--    original analysis; without that change there is nothing to reanalyze (SP-02).
--
-- This migration adds `open_reanalysis`, which can:
--
-- - Requires the document to be **archived** (`file_path` is not null): without
--   the file in private storage there can be no reanalysis; it must be uploaded
--   again (SP-01).
-- - Requires the document to be `completed` or `error`, to retry a reanalysis
--   that failed midway (SP-08)—and to have **no** other active job (SP-03).
-- - Checks that the supplied template is still **active**, belongs to the
--   organization (CE-01), and has a version **different** from the original (SP-02).
-- - Creates the job with `type = 'reanalysis'` (CA-03) and sets the document
--   to `in_progress` (HU assumption 9).
--
-- The template used is the **current** one, resolved by the use case using
-- the same rule as analysis. This check ensures it is still active, so a
-- reanalysis cannot start with a version the client has retired.
--
-- **Result persistence is unchanged.** The `save_analysis` RPC (migration 021)
-- moves the previous analysis to `analysis_history`, updates the current one
-- in the same transaction (CA-02, CA-11), and closes the document job. Reanalysis
-- uses that RPC, so the previous job is untouched (CA-03) and the previous
-- analysis remains current if anything fails (CA-06).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- The function that opens the reanalysis job
--
-- It is `security definer` because the job is inserted into `jobs`, which the
-- user cannot write directly. Therefore **the permission is checked here**,
-- not only in the router (ADR-30, `SKILL.md` 6.1).
--
-- Rejections use error codes that the adapter maps to the use case's HTTP
-- semantics: 404 if the document does not belong to the actor, 409 if it
-- cannot be reanalyzed, and 422 if the template is not current.
-- -----------------------------------------------------------------------------
create or replace function public.open_reanalysis(
  p_document_id      uuid,
  p_template_id      uuid,
  p_template_version integer
)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_document public.documents%rowtype;
  v_template public.extraction_templates%rowtype;
  v_analysis  public.document_analyses%rowtype;
  v_job   public.jobs%rowtype;
begin
  -- Check the permission inside the function (ADR-30).
  if auth.uid() is null or not security.user_has_permission('documents.analyze') then
    raise exception 'permission_denied' using errcode = '42501';
  end if;

  -- The document must belong to the authenticated user: row access is checked
  -- here, not only in the policy.
  select * into v_document
    from public.documents
   where id = p_document_id
     and deleted_at is null;
  if not found or v_document.user_id <> auth.uid() then
    raise exception 'document_not_found' using errcode = 'P0002';
  end if;

  -- Reanalysis requires the archived file (SP-01).
  if v_document.file_path is null then
    raise exception 'document_not_archived' using errcode = '23505';
  end if;

  -- Only a completed document can be reanalyzed. `error` is also accepted:
  -- a reanalysis that failed midway leaves the document in `error` and can be retried (SP-08).
  if v_document.status not in ('completed', 'error') then
    raise exception 'document_not_completed' using errcode = '23505';
  end if;

-- One active job per document.
  if exists (
    select 1
      from public.jobs
     where document_id = p_document_id
       and deleted_at is null
       and status in ('queued', 'in_progress')
  ) then
    raise exception 'job_already_active' using errcode = '23505';
  end if;

  -- The template must be current: active, at that version, and owned by the
  -- document's organization or by the system (CE-01).
  select * into v_template
    from public.extraction_templates
   where id = p_template_id
     and deleted_at is null
     and active
     and version = p_template_version
     and (organization_id is null or organization_id = v_document.organization_id);
  if not found then
    raise exception 'template_not_active' using errcode = 'P0802';
  end if;

  -- Reanalysis requires a previous analysis to compare against (CA-12) and a
  -- template version that could have changed.
  select * into v_analysis
    from public.document_analyses
   where document_id = p_document_id;
  if not found then
    raise exception 'document_has_no_analysis' using errcode = '23505';
  end if;

  -- If the template has not changed, there is nothing to update (SP-02).
  if v_analysis.template_id = p_template_id
     and v_analysis.template_version = p_template_version then
    raise exception 'template_unchanged' using errcode = '23505';
  end if;

  -- The reanalysis job has its own type, progress, and activity log (CA-03).
  -- The previous analysis job is untouched.
  insert into public.jobs(
    document_id, user_id, type, status, progress, mode, last_heartbeat_at
  )
  values (
    p_document_id, auth.uid(), 'reanalysis', 'queued', 0, 'browser_local', now()
  )
  returning * into v_job;

  -- The document is `in_progress` during reanalysis and returns to `completed`
  -- when `save_analysis` persists it (HU assumption 9).
  update public.documents
     set status = 'in_progress',
         error_message = null,
         updated_at = now()
   where id = p_document_id;

  return to_jsonb(v_job);
end;
$$;

revoke execute on function public.open_reanalysis(uuid, uuid, integer) from public;
revoke execute on function public.open_reanalysis(uuid, uuid, integer) from anon;
grant execute on function public.open_reanalysis(uuid, uuid, integer) to authenticated;

comment on function public.open_reanalysis(uuid, uuid, integer) is
  'Opens a reanalysis job for an archived document using the current template (HU-10). Requires an archived document, no active job, a previous analysis, and a current template different from the original. Creates the job with type = ''reanalysis''.';
