-- Persisting the result and recording its activity happen in the same transaction.
-- Client writes go through RPC, never directly through PostgREST.
drop policy jobs_insert on public.jobs;
drop policy jobs_update on public.jobs;
drop policy jobs_delete on public.jobs;
drop policy activities_insert on public.job_activities;

create or replace function public.record_job_completion_activity()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
  if new.status = 'completed' and old.status <> 'completed' then
    insert into public.job_activities(job_id, report_id, type, message)
    values (new.id, 'persistence:' || new.id::text, 'persistence', 'Result saved.')
    on conflict (job_id, report_id) do nothing;
  end if;
  return new;
end;
$$;

create trigger jobs_record_completion_activity
after update of status on public.jobs
for each row execute function public.record_job_completion_activity();
