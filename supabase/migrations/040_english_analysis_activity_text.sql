-- The activity text is visible in the interface, which the project presents in English.
-- The completion activity is the one whose report id is derived from the job id, so the
-- rewrite also reaches the rows written before the schema was translated to English.
update public.job_activities
   set message = 'Analysis result saved.'
 where type = 'persistence'
   and report_id like '%:' || job_id::text
   and report_id <> 'expiration:' || job_id::text;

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
    values (new.id, 'persistence:' || new.id::text, 'persistence', 'Analysis result saved.')
    on conflict (job_id, report_id) do nothing;
  end if;
  return new;
end;
$$;
