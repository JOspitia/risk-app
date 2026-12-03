-- Distinguishes a missing permission from a row belonging to someone else when querying a job.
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
    raise exception 'permission_denied' using errcode = 'P0804';
  end if;
  select * into v_job from public.jobs where id = p_job_id;
  if not found or v_job.user_id <> auth.uid() then
    raise exception 'job_not_found' using errcode = 'P0002';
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
  return to_jsonb(v_job) || jsonb_build_object(
    'duration_ms', case
      when v_job.status in ('queued', 'in_progress') and v_job.started_at is not null
        then greatest(0, (extract(epoch from (now() - v_job.started_at)) * 1000)::bigint)
      else v_job.duration_ms
    end,
    'activities', v_activities
  );
end;
$$;

revoke execute on function public.get_job(uuid) from public, anon;
grant execute on function public.get_job(uuid) to authenticated;
