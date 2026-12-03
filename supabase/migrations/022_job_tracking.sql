-- HU-08: atomic job creation and progress reports, monotonic progress, and lazy expiration.

create or replace function public.open_job(p_document_id uuid)
returns jsonb
language plpgsql
security definer
set search_path = public, security
set row_security = off
as $$
declare
  v_document public.documents%rowtype;
  v_job public.jobs%rowtype;
begin
  if auth.uid() is null or not security.user_has_permission('documents.analyze') then
    raise exception 'permission_denied' using errcode = '42501';
  end if;

  select * into v_document
    from public.documents
   where id = p_document_id and deleted_at is null;
  if not found or v_document.user_id <> auth.uid() then
    raise exception 'document_not_found' using errcode = 'P0002';
  end if;

  update public.jobs
     set status = 'interrupted', finished_at = now(),
         duration_ms = case when started_at is not null
           then greatest(0, (extract(epoch from (now() - started_at)) * 1000)::bigint)
           else 0 end,
          error_message = 'The job was interrupted due to a missing heartbeat'
   where document_id = p_document_id
     and status in ('queued', 'in_progress')
     and last_heartbeat_at < now() - interval '2 minutes';

  if exists (
    select 1 from public.jobs
     where document_id = p_document_id and status in ('queued', 'in_progress')
  ) then
    raise exception 'job_already_active' using errcode = '23505';
  end if;
  if v_document.status = 'completed' then
    raise exception 'document_already_completed' using errcode = '23505';
  end if;

  insert into public.jobs(document_id, user_id, type, status, progress, mode, last_heartbeat_at)
  values (p_document_id, auth.uid(), 'analysis', 'queued', 0, 'browser_local', now())
  returning * into v_job;
  update public.documents set status = 'in_progress', error_message = null, updated_at = now()
   where id = p_document_id;
  return to_jsonb(v_job);
end;
$$;

revoke execute on function public.open_job(uuid) from public, anon;
grant execute on function public.open_job(uuid) to authenticated;

create or replace function public.report_job(p_job_id uuid, p_report jsonb)
returns jsonb
language plpgsql
security definer
set search_path = public, security
set row_security = off
as $$
declare
  v_job public.jobs%rowtype;
  v_activity jsonb;
  v_user_id uuid := auth.uid();
  v_progress int := (p_report->>'progress')::int;
  v_status text := coalesce(p_report->>'status', 'in_progress');
begin
  if v_user_id is null or not security.user_has_permission('documents.analyze') then
    raise exception 'permission_denied' using errcode = '42501';
  end if;
  select * into v_job from public.jobs where id = p_job_id for update;
  if not found then raise exception 'job_not_found' using errcode = 'P0002'; end if;
  if v_job.user_id <> v_user_id then
    raise exception 'job_not_owned' using errcode = '42501';
  end if;
  if v_job.status not in ('queued', 'in_progress') then
    raise exception 'job_closed' using errcode = 'P0801';
  end if;
  if v_status not in ('in_progress', 'error', 'canceled') then
    raise exception 'invalid_status' using errcode = 'P0802';
  end if;

  if v_job.status = 'queued' then
    update public.jobs set status = 'in_progress', started_at = now() where id = p_job_id;
  end if;
  update public.jobs
     set progress = greatest(progress, v_progress),
         current_step = coalesce(p_report->>'current_step', current_step),
         last_heartbeat_at = now(),
         status = v_status,
         error_message = case when v_status = 'error' then p_report->>'error_message' else null end,
         finished_at = case when v_status in ('error', 'canceled') then now() else null end,
         duration_ms = case when v_status in ('error', 'canceled') and started_at is not null
           then greatest(0, (extract(epoch from (now() - started_at)) * 1000)::bigint)
           else duration_ms end
   where id = p_job_id
   returning * into v_job;

  for v_activity in select value from jsonb_array_elements(coalesce(p_report->'activities', '[]'::jsonb)) loop
    insert into public.job_activities(
      job_id, report_id, type, message, start_page, end_page, duration_ms
    ) values (
      p_job_id, v_activity->>'report_id', v_activity->>'type',
      nullif(v_activity->>'message', ''),
      nullif(v_activity->>'start_page', '')::int,
      nullif(v_activity->>'end_page', '')::int,
      nullif(v_activity->>'duration_ms', '')::int
    ) on conflict (job_id, report_id) do nothing;
  end loop;

  if v_status in ('error', 'canceled') then
    update public.documents set status = 'error', error_message = v_job.error_message,
      updated_at = now() where id = v_job.document_id;
  end if;
  return to_jsonb(v_job);
end;
$$;

revoke execute on function public.report_job(uuid, jsonb) from public, anon;
grant execute on function public.report_job(uuid, jsonb) to authenticated;

create or replace function public.get_job(p_job_id uuid)
returns jsonb
language plpgsql
security definer
set search_path = public, security
set row_security = off
as $$
declare
  v_job public.jobs%rowtype;
  v_activities jsonb;
begin
  if auth.uid() is null or not security.user_has_permission('documents.view') then
    raise exception 'permission_denied' using errcode = '42501';
  end if;
  select * into v_job from public.jobs where id = p_job_id;
  if not found then raise exception 'job_not_found' using errcode = 'P0002'; end if;
  if v_job.user_id <> auth.uid() then
    raise exception 'job_not_owned' using errcode = '42501';
  end if;
  if v_job.status in ('queued', 'in_progress')
     and coalesce(v_job.last_heartbeat_at, v_job.created_at) < now() - interval '2 minutes' then
    update public.jobs
       set status = 'interrupted', finished_at = now(),
           duration_ms = case when started_at is not null
             then greatest(0, (extract(epoch from (now() - started_at)) * 1000)::bigint)
             else 0 end,
            error_message = 'The job was interrupted due to a missing heartbeat'
     where id = p_job_id returning * into v_job;
    update public.documents set status = 'error', error_message = v_job.error_message,
      updated_at = now() where id = v_job.document_id;
    insert into public.job_activities(job_id, report_id, type, message)
    values (p_job_id, 'expiration:' || p_job_id::text, 'persistence',
      'Job interrupted due to missing heartbeat') on conflict do nothing;
  end if;
  select coalesce(jsonb_agg(jsonb_build_object(
    'report_id', a.report_id, 'type', a.type, 'message', a.message,
    'start_page', a.start_page, 'end_page', a.end_page,
    'duration_ms', a.duration_ms, 'created_at', a.created_at
  ) order by a.created_at), '[]'::jsonb) into v_activities
    from public.job_activities a where a.job_id = p_job_id;
  return to_jsonb(v_job) || jsonb_build_object('activities', v_activities);
end;
$$;

revoke execute on function public.get_job(uuid) from public, anon;
grant execute on function public.get_job(uuid) to authenticated;
