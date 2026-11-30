-- External answers in PDF, private and associated with a vulnerability.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('respuestas', 'respuestas', false, 52428800, array['application/pdf'])
on conflict (id) do update
  set public = false,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

create table public.respuestas_riesgo (
  id uuid primary key default gen_random_uuid(),
  riesgo_id uuid not null references public.riesgos(id) on delete cascade,
  usuario_id uuid references auth.users(id) on delete set null,
  ruta_archivo text not null unique,
  nombre_archivo text not null check (length(btrim(nombre_archivo)) between 1 and 255),
  tamano_bytes bigint not null check (tamano_bytes between 1 and 52428800),
  tipo_mime text not null check (tipo_mime = 'application/pdf'),
  creado_en timestamptz not null default now()
);

create index respuestas_riesgo_fecha_idx on public.respuestas_riesgo (riesgo_id, creado_en desc);
alter table public.respuestas_riesgo enable row level security;
alter table public.respuestas_riesgo force row level security;
create policy respuestas_riesgo_visibles on public.respuestas_riesgo
  for select to authenticated using (
    exists (
      select 1 from public.riesgos r
       where r.id = riesgo_id and security.documento_visible(r.documento_id)
    )
  );
create policy respuestas_riesgo_sin_escritura on public.respuestas_riesgo
  for all to authenticated using (false) with check (false);

create policy respuestas_storage_lectura on storage.objects
  for select to authenticated using (
    bucket_id = 'respuestas'
    and exists (
      select 1 from public.riesgos r
       where r.id::text = (storage.foldername(name))[2]
         and security.documento_visible(r.documento_id)
    )
  );
create policy respuestas_storage_carga on storage.objects
  for insert to authenticated with check (
    bucket_id = 'respuestas'
    and (storage.foldername(name))[1] = auth.uid()::text
    and security.usuario_tiene_permiso('riesgos.editar')
    and exists (
      select 1 from public.riesgos r
       where r.id::text = (storage.foldername(name))[2]
         and r.detectado_en_analisis
         and security.documento_visible(r.documento_id)
    )
  );

create or replace function public.registrar_respuesta_riesgo(
  p_riesgo_id uuid,
  p_ruta_archivo text,
  p_nombre_archivo text,
  p_tamano_bytes bigint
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
  if auth.uid() is null or not security.usuario_tiene_permiso('riesgos.editar') then
    raise exception 'permiso insuficiente' using errcode = '42501';
  end if;
  if not exists (
    select 1 from public.riesgos r
     where r.id = p_riesgo_id and r.detectado_en_analisis
       and security.documento_visible(r.documento_id)
  ) then
    raise exception 'vulnerabilidad no encontrada' using errcode = 'P0002';
  end if;
  if p_ruta_archivo !~ ('^' || auth.uid()::text || '/' || p_riesgo_id::text || '/[0-9a-f-]{36}\.pdf$')
     or p_tamano_bytes < 1 or p_tamano_bytes > 52428800
     or nullif(btrim(p_nombre_archivo), '') is null or length(p_nombre_archivo) > 255
     or not exists (
       select 1 from storage.objects o
        where o.bucket_id = 'respuestas' and o.name = p_ruta_archivo
     ) then
    raise exception 'archivo de respuesta invalido' using errcode = '22023';
  end if;
  insert into public.respuestas_riesgo
    (riesgo_id, usuario_id, ruta_archivo, nombre_archivo, tamano_bytes, tipo_mime)
  values (p_riesgo_id, auth.uid(), p_ruta_archivo, btrim(p_nombre_archivo), p_tamano_bytes,
          'application/pdf')
  returning id into v_id;
  return v_id;
end;
$$;

revoke all on function public.registrar_respuesta_riesgo(uuid, text, text, bigint) from public, anon;
grant execute on function public.registrar_respuesta_riesgo(uuid, text, text, bigint) to authenticated;

create or replace function public.listar_respuestas_riesgo(p_riesgo_id uuid)
returns table (id uuid, nombre_archivo text, ruta_archivo text, tamano_bytes bigint, creado_en timestamptz)
language sql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
  select a.id, a.nombre_archivo, a.ruta_archivo, a.tamano_bytes, a.creado_en
    from public.respuestas_riesgo a
    join public.riesgos r on r.id = a.riesgo_id
   where a.riesgo_id = p_riesgo_id
     and security.documento_visible(r.documento_id)
   order by a.creado_en desc
$$;

revoke all on function public.listar_respuestas_riesgo(uuid) from public, anon;
grant execute on function public.listar_respuestas_riesgo(uuid) to authenticated;
