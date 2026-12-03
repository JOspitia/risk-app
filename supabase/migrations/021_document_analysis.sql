-- 021 - Generic organization template and job completion
-- 021 - Generic organization template and job completion
--
-- HU-07 (T1). Two changes:
--
-- 1. `extraction_templates` had no read path: the browser needs the active
--    template **before** analysis because its `instruction` builds the prompt
--    and its `schema` builds the JSON Schema. Generic templates are seeded here.
--
-- 2. `save_analysis` marked the document `completed` but did **not close the
--    job** in `jobs`. Section 7.0 of `ARCHITECTURE.md` and ADR-29 require
--    step 6 to close the job as well.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Generic templates
--
-- PP-13 remains open: the client defines the specific risk fields.
-- The generic template described by the HU extracts the risk envelope and
-- leaves organization-specific fields for the client to define.
--
-- **The content matches `supabase/seed.sql`** ("Generic v1"), already
-- `[DECIDIDO]` for the project: a system template visible to everyone,
-- using JSON Schema (the validated subset).
--
-- **Two** kinds of rows are seeded:
--
-- - The system row (`organization_id` is null), normally created by `seed.sql`.
--   This migration creates it only if absent because `db push` does not apply
--   seeds; without it, a migrated project would have no template.
-- - One per organization, copied from the system template. Each organization
--   gets a generic template it can version and edit once the client defines
--   its fields (PP-13). Organizations created later use the system template.
--
-- The resolution rule lives in the use case: prefer the organization template,
-- falling back to the system template.
--
-- The unique `chunk_index` on the system template prevents duplicate rows:
-- `seed.sql` uses `on conflict do nothing`, which requires a conflict target.
-- -----------------------------------------------------------------------------

insert into extraction_templates (
  organization_id, name, version, schema, instruction, active
)
select
  null,
  'Generic v1',
  1,
  '{
    "type": "object",
    "properties": {
      "risk_field_1": {
        "type": ["string", "null"],
        "description": "First risk field"
      },
      "risk_field_2": {
        "type": ["string", "null"],
        "description": "Second risk field"
      }
    },
    "required": [],
    "additionalProperties": false
  }'::jsonb,
  'Extract the risk fields from the document. If a field does not appear, leave it null. Do not invent values.',
  true
where not exists (
  select 1 from extraction_templates
  where organization_id is null
    and deleted_at is null
);

insert into extraction_templates (
  organization_id, name, version, schema, instruction, active
)
select
  o.id,
  p.name,
  p.version,
  p.schema,
  p.instruction,
  true
from organizations o
join lateral (
  select name, version, schema, instruction
    from extraction_templates
   where organization_id is null
     and deleted_at is null
   order by version desc, created_at desc
   limit 1
) p on true
where not exists (
  select 1 from extraction_templates q
  where q.organization_id = o.id
    and q.deleted_at is null
);

create unique index if not exists extraction_templates_system_unique
  on extraction_templates (name)
  where organization_id is null
    and deleted_at is null;

-- -----------------------------------------------------------------------------
-- 2. `save_analysis` also closes the job
--
-- The body is based on migration 010, with one additional final step: the
-- document's job is marked `completed`, with duration calculated by the
-- server (ADR-29, section 7.0).
--
-- The job **may not exist**: HU-08 creates it when analysis starts (ADR-47),
-- and this migration does not depend on it. If there is no job, the `update`
-- affects no rows and the analysis is still persisted.
--
-- Duration uses the same clock as `update_job`: the server's, not the client's.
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
  -- The document must belong to the authenticated user: row access is checked
  -- here, not only in the policy.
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

  -- Chunks are rewritten: a new analysis of the same document has new chunks.
  -- The previous ones are deleted because they belong to the analysis, not its
  -- history (which stores the result, not the raw chunks).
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
    coalesce(b -> 'structured_data', '[]'::jsonb)
  from jsonb_array_elements(p_chunks) as b;

  -- Current analysis: update it if one exists; otherwise insert it.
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

  -- The job is also closed (ADR-29, section 7.0). HU-08 creates it when
  -- analysis starts (ADR-47): if it does not exist yet, this `update` affects
  -- no rows and the analysis is still persisted.
  update jobs
     set status           = 'completed',
         progress         = 100,
          current_step      = 'persisted',
         error_message    = null,
         finished_at    = now(),
         duration_ms      = case
                              when started_at is not null
                                then extract(epoch from (now() - started_at)) * 1000
                              else duration_ms
                            end,
         last_heartbeat_at = now()
   where document_id = p_document_id
     and user_id = auth.uid()
     and deleted_at is null
     and status in ('queued', 'in_progress');

  return v_analysis_id;
end;
$$;

revoke execute on function public.save_analysis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) from public;
revoke execute on function public.save_analysis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) from anon;
grant execute on function public.save_analysis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) to authenticated;

comment on function public.save_analysis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) is
  'Persists the analysis result in one transaction: document, chunks, analysis, and history. Also closes the document job if it exists (ADR-29, ADR-47).';
