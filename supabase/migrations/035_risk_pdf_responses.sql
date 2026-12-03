-- External answers in PDF, private and associated with a vulnerability.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('responses', 'responses', false, 52428800, array['application/pdf'])
on conflict (id) do update
  set public = false,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

create table public.risk_responses (
  id uuid primary key default gen_random_uuid(),
  risk_id uuid not null references public.risks(id) on delete cascade,
  user_id uuid references auth.users(id) on delete set null,
  file_path text not null unique,
  file_name text not null check (length(btrim(file_name)) between 1 and 255),
  size_bytes bigint not null check (size_bytes between 1 and 52428800),
  mime_type text not null check (mime_type = 'application/pdf'),
  created_at timestamptz not null default now()
);

create index risk_responses_risk_created_idx on public.risk_responses (risk_id, created_at desc);
alter table public.risk_responses enable row level security;
alter table public.risk_responses force row level security;
create policy risk_responses_visible on public.risk_responses
  for select to authenticated using (
    exists (
      select 1 from public.risks r
       where r.id = risk_id and security.document_is_visible(r.document_id)
    )
  );
create policy risk_responses_no_direct_write on public.risk_responses
  for all to authenticated using (false) with check (false);

create policy responses_storage_read on storage.objects
  for select to authenticated using (
    bucket_id = 'responses'
    and exists (
      select 1 from public.risks r
       where r.id::text = (storage.foldername(name))[2]
         and security.document_is_visible(r.document_id)
    )
  );
create policy responses_storage_upload on storage.objects
  for insert to authenticated with check (
    bucket_id = 'responses'
    and (storage.foldername(name))[1] = auth.uid()::text
    and security.user_has_permission('risks.manage')
    and exists (
      select 1 from public.risks r
       where r.id::text = (storage.foldername(name))[2]
         and r.detected_in_analysis
         and security.document_is_visible(r.document_id)
    )
  );

create or replace function public.register_risk_response(
  p_risk_id uuid,
  p_file_path text,
  p_file_name text,
  p_size_bytes bigint
)
returns uuid
language plpgsql
security definer
set search_path to 'public', 'security', 'storage'
set row_security to 'off'
as $$
declare
  v_id uuid;
begin
  if auth.uid() is null or not security.user_has_permission('risks.manage') then
    raise exception 'insufficient_permission' using errcode = '42501';
  end if;
  if not exists (
    select 1 from public.risks r
     where r.id = p_risk_id and r.detected_in_analysis
       and security.document_is_visible(r.document_id)
  ) then
    raise exception 'risk_not_found' using errcode = 'P0002';
  end if;
  if p_file_path !~ ('^' || auth.uid()::text || '/' || p_risk_id::text || '/[0-9a-f-]{36}\.pdf$')
     or p_size_bytes < 1 or p_size_bytes > 52428800
     or nullif(btrim(p_file_name), '') is null or length(p_file_name) > 255
     or not exists (
       select 1 from storage.objects o
        where o.bucket_id = 'responses' and o.name = p_file_path
     ) then
    raise exception 'invalid_response_file' using errcode = '22023';
  end if;
  insert into public.risk_responses
    (risk_id, user_id, file_path, file_name, size_bytes, mime_type)
  values (p_risk_id, auth.uid(), p_file_path, btrim(p_file_name), p_size_bytes,
          'application/pdf')
  returning id into v_id;
  return v_id;
end;
$$;

revoke all on function public.register_risk_response(uuid, text, text, bigint) from public, anon;
grant execute on function public.register_risk_response(uuid, text, text, bigint) to authenticated;

create or replace function public.list_risk_responses(p_risk_id uuid)
returns table (id uuid, file_name text, file_path text, size_bytes bigint, created_at timestamptz)
language sql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
  select a.id, a.file_name, a.file_path, a.size_bytes, a.created_at
    from public.risk_responses a
    join public.risks r on r.id = a.risk_id
   where a.risk_id = p_risk_id
     and security.document_is_visible(r.document_id)
   order by a.created_at desc
$$;

revoke all on function public.list_risk_responses(uuid) from public, anon;
grant execute on function public.list_risk_responses(uuid) to authenticated;
