-- The activity log is written only through the server's transactional RPCs.
drop policy if exists activities_insert on public.job_activities;
