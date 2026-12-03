-- =============================================================================
-- 031 — Management of the risk lifecycle (HU-13)
--
-- The analysis result remains the original evidence. This migration materializes
-- its findings so they can be given a state, an owner and follow-ups, keeping
-- those human fields when a document is re-analyzed.
-- =============================================================================

create table public.risks (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references public.documents(id) on delete cascade,
  analysis_id uuid references public.document_analyses(id) on delete set null,
  key text not null,
  title text not null,
  description text,
  confidence text,
  evidence jsonb,
  data jsonb not null default '{}'::jsonb,
  detected_in_analysis boolean not null default true,
  status text not null default 'open'
    check (status in ('open', 'in_remediation', 'pending_retest', 'pending_validation', 'accepted', 'closed')),
  assignee text,
  target_date date,
  decision text check (decision is null or decision in ('acceptance', 'exception')),
  decision_at date,
  notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (document_id, key)
);

create index risks_document_status_idx on public.risks (document_id, status);
create index risks_status_target_date_idx on public.risks (status, target_date);
create index risks_data_gin on public.risks using gin (data jsonb_path_ops);

create table public.risk_history (
  id uuid primary key default gen_random_uuid(),
  risk_id uuid not null references public.risks(id) on delete cascade,
  user_id uuid references auth.users(id) on delete set null,
  type text not null check (type in ('followup', 'status', 'decision', 'note', 'assignment')),
  note text,
  previous_status text,
  new_status text,
  created_at timestamptz not null default now()
);

create index risk_history_risk_created_idx
  on public.risk_history (risk_id, created_at desc);

-- Materializes the existing analyses so the HU-13 deployment does not leave
-- historical documents without manageable risks.
insert into public.risks (
  document_id, analysis_id, key, title, description, confidence, evidence, data
)
select a.document_id, a.id, r ->> 'key', r ->> 'title', r ->> 'description',
       r ->> 'confidence', r -> 'evidence', coalesce(r -> 'data', '{}'::jsonb)
  from public.document_analyses a
 cross join lateral jsonb_array_elements(
   case when jsonb_typeof(a.risks) = 'array' then a.risks else '[]'::jsonb end
 ) as r
 where nullif(btrim(r ->> 'key'), '') is not null
   and nullif(btrim(r ->> 'title'), '') is not null
on conflict (document_id, key) do nothing;

alter table public.risks enable row level security;
alter table public.risks force row level security;
alter table public.risk_history enable row level security;
alter table public.risk_history force row level security;

create policy risks_read on public.risks
  for select to authenticated
  using (security.document_is_visible(document_id));

create policy risks_no_direct_write on public.risks
  for all to authenticated
  using (false)
  with check (false);

create policy risk_history_read on public.risk_history
  for select to authenticated
  using (
    exists (
      select 1 from public.risks r
       where r.id = risk_id
         and security.document_is_visible(r.document_id)
    )
  );

create policy risk_history_no_direct_write on public.risk_history
  for all to authenticated
  using (false)
  with check (false);

insert into public.permissions (key, name, description)
values ('risks.manage', 'Manage vulnerabilities', 'Assign owners and manage the lifecycle of visible vulnerabilities.')
on conflict (key) do update
  set name = excluded.name,
      description = excluded.description;

insert into public.role_permissions (role, permission)
values ('admin', 'risks.manage'), ('analyst', 'risks.manage')
on conflict (role, permission) do nothing;

-- The management is written exclusively inside this function, under the user JWT
-- and with their effective permissions. The history is append-only.
create or replace function public.update_risk_management(
  p_risk_id uuid,
  p_status text,
  p_assignee text,
  p_target_date date,
  p_decision text,
  p_decision_at date,
  p_notes text,
  p_history_note text
)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_risk public.risks%rowtype;
  v_previous_status text;
  v_previous_decision text;
  v_previous_decision_at date;
  v_previous_assignee text;
  v_previous_target_date date;
begin
  if auth.uid() is null or not security.user_has_permission('risks.manage') then
    raise exception 'risk_permission_required' using errcode = 'P0905';
  end if;

  select r.* into v_risk
    from public.risks r
    join public.documents d on d.id = r.document_id
   where r.id = p_risk_id
     and d.deleted_at is null
     and security.document_is_visible(d.id);
  if not found then
    raise exception 'risk_not_found' using errcode = 'P0002';
  end if;

  if p_status not in ('open', 'in_remediation', 'pending_retest', 'pending_validation', 'accepted', 'closed') then
    raise exception 'invalid_risk_status' using errcode = 'P0900';
  end if;
  if p_status = 'closed'
     and nullif(btrim(coalesce(p_history_note, p_notes)), '') is null then
    raise exception 'closure_without_validation' using errcode = 'P0901';
  end if;
  if p_status = 'accepted'
     and (p_decision is null or p_decision not in ('acceptance', 'exception') or p_decision_at is null) then
    raise exception 'incomplete_acceptance' using errcode = 'P0902';
  end if;
  v_previous_status := v_risk.status;
  v_previous_decision := v_risk.decision;
  v_previous_decision_at := v_risk.decision_at;
  v_previous_assignee := v_risk.assignee;
  v_previous_target_date := v_risk.target_date;
  update public.risks
     set status = p_status,
         assignee = nullif(btrim(p_assignee), ''),
         target_date = p_target_date,
         decision = p_decision,
         decision_at = p_decision_at,
         notes = p_notes,
         updated_at = now()
   where id = p_risk_id
   returning * into v_risk;

  if v_previous_status is distinct from p_status then
    insert into public.risk_history (
      risk_id, user_id, type, note, previous_status, new_status
    ) values (
      p_risk_id, auth.uid(), 'status', coalesce(p_history_note, p_notes),
      v_previous_status, p_status
    );
  end if;
  if v_previous_decision is distinct from p_decision
     or v_previous_decision_at is distinct from p_decision_at then
    insert into public.risk_history (risk_id, user_id, type, note)
    values (p_risk_id, auth.uid(), 'decision', p_history_note);
  end if;
  if v_previous_assignee is distinct from nullif(btrim(p_assignee), '')
     or v_previous_target_date is distinct from p_target_date then
    insert into public.risk_history (risk_id, user_id, type, note)
    values (p_risk_id, auth.uid(), 'assignment', p_history_note);
  end if;
  if v_previous_status is not distinct from p_status
     and v_previous_decision is not distinct from p_decision
     and v_previous_decision_at is not distinct from p_decision_at
     and v_previous_assignee is not distinct from nullif(btrim(p_assignee), '')
     and v_previous_target_date is not distinct from p_target_date then
    insert into public.risk_history (risk_id, user_id, type, note)
    values (p_risk_id, auth.uid(), 'note', p_history_note);
  end if;

  return to_jsonb(v_risk);
end;
$$;

revoke execute on function public.update_risk_management(uuid, text, text, date, text, date, text, text) from public;
revoke execute on function public.update_risk_management(uuid, text, text, date, text, date, text, text) from anon;
grant execute on function public.update_risk_management(uuid, text, text, date, text, date, text, text) to authenticated;

create or replace function public.record_risk_followup(p_risk_id uuid, p_note text)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_history public.risk_history%rowtype;
begin
  if auth.uid() is null or not security.user_has_permission('risks.manage') then
    raise exception 'risk_permission_required' using errcode = 'P0905';
  end if;
  if nullif(btrim(p_note), '') is null then
    raise exception 'followup_note_required' using errcode = 'P0904';
  end if;
  if not exists (
    select 1 from public.risks r
    join public.documents d on d.id = r.document_id
    where r.id = p_risk_id and d.deleted_at is null
      and security.document_is_visible(d.id)
  ) then
    raise exception 'risk_not_found' using errcode = 'P0002';
  end if;
  insert into public.risk_history (risk_id, user_id, type, note)
  values (p_risk_id, auth.uid(), 'followup', btrim(p_note))
  returning * into v_history;
  return to_jsonb(v_history);
end;
$$;

revoke execute on function public.record_risk_followup(uuid, text) from public;
revoke execute on function public.record_risk_followup(uuid, text) from anon;
grant execute on function public.record_risk_followup(uuid, text) to authenticated;

-- Extends the current atomic persistence. The body keeps the contract of 021 and
-- adds the upsert of the findings; on conflict only the data
-- extracted fields, never human-managed fields.
create or replace function public.save_analysis(
  p_document_id uuid,
  p_template_id uuid,
  p_template_version integer,
  p_model text,
  p_total_chunks integer,
  p_executive_summary text,
  p_risks jsonb,
  p_summaries jsonb,
  p_chunks jsonb
)
returns uuid
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_user_id uuid;
  v_analysis_id uuid;
  v_previous_analysis uuid;
begin
  select d.user_id into v_user_id
    from public.documents d
   where d.id = p_document_id
     and d.deleted_at is null
     and d.user_id = auth.uid();
  if v_user_id is null then
    raise exception 'Document not found or does not belong to the user' using errcode = 'P0002';
  end if;
  if not security.user_has_permission('documents.analyze') then
    raise exception 'Permission to analyze is required' using errcode = '42501';
  end if;

  select id into v_previous_analysis
    from public.document_analyses
   where document_id = p_document_id;
  if v_previous_analysis is not null then
    insert into public.analysis_history (
      document_id, user_id, template_id, template_version, model,
      executive_summary, risks, summaries, created_at
    )
    select document_id, user_id, template_id, template_version, model,
           executive_summary, risks, summaries, now()
      from public.document_analyses
     where id = v_previous_analysis;
  end if;

  delete from public.chunks where document_id = p_document_id;
  insert into public.chunks (
    document_id, user_id, chunk_index, start_page, end_page, summary, structured_data
  )
  select p_document_id, v_user_id, (b ->> 'chunk_index')::int,
         (b ->> 'start_page')::int, (b ->> 'end_page')::int,
         b ->> 'summary', coalesce(b -> 'structured_data', '[]'::jsonb)
    from jsonb_array_elements(p_chunks) as b;

  insert into public.document_analyses (
    document_id, user_id, template_id, template_version, model,
    total_chunks, executive_summary, risks, summaries
  ) values (
    p_document_id, v_user_id, p_template_id, p_template_version, p_model,
    p_total_chunks, p_executive_summary, p_risks, p_summaries
  )
  on conflict (document_id) do update
    set template_id = excluded.template_id,
        template_version = excluded.template_version,
        model = excluded.model,
        total_chunks = excluded.total_chunks,
        executive_summary = excluded.executive_summary,
        risks = excluded.risks,
        summaries = excluded.summaries,
        created_at = now()
  returning id into v_analysis_id;

  if v_previous_analysis is not null then
    update public.analysis_history
       set replaced_by = v_analysis_id
     where document_id = p_document_id
       and replaced_by is null;
  end if;

  insert into public.risks (
    document_id, analysis_id, key, title, description, confidence, evidence, data,
    detected_in_analysis
  )
  select p_document_id, v_analysis_id, r ->> 'key', r ->> 'title',
         r ->> 'description', r ->> 'confidence', r -> 'evidence',
         coalesce(r -> 'data', '{}'::jsonb), true
    from jsonb_array_elements(p_risks) as r
  on conflict (document_id, key) do update
    set analysis_id = excluded.analysis_id,
        title = excluded.title,
        description = excluded.description,
        confidence = excluded.confidence,
        evidence = excluded.evidence,
        data = excluded.data,
        detected_in_analysis = true,
        updated_at = now();

  update public.risks
     set detected_in_analysis = false,
         updated_at = now()
   where document_id = p_document_id
     and not (key = any(array(
       select r ->> 'key' from jsonb_array_elements(p_risks) as r
     )));

  update public.documents
     set status = 'completed', error_message = null, updated_at = now()
   where id = p_document_id;
  update public.jobs
      set status = 'completed', progress = 100, current_step = 'persisted',
         error_message = null, finished_at = now(),
         duration_ms = case when started_at is not null
           then extract(epoch from (now() - started_at)) * 1000 else duration_ms end,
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

comment on table public.risks is 'Manageable findings materialized from the current analysis (HU-13).';
comment on table public.risk_history is 'Append-only history of human management actions for each risk (HU-13).';
comment on function public.save_analysis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) is
  'Persists the analysis and synchronizes risks without overwriting their management fields (HU-13).';
