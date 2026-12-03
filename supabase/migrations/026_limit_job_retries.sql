-- HU-08: prevent unlimited retry cycles for a failed document.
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
  v_retries integer;
begin
  if auth.uid() is null or not security.user_has_permission('documents.analyze') then
    raise exception 'permission_denied' using errcode = '42501';
  end if;

  select * into v_document
    from public.documents
   where id = p_document_id and deleted_at is null
   for update;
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
     and user_id = auth.uid()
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

  select count(*) into v_retries
    from public.jobs
   where document_id = p_document_id
     and user_id = auth.uid()
     and status = 'interrupted';
  if v_retries >= 3 then
    raise exception 'retry_limit_reached' using errcode = 'P0803';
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
