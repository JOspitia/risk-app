-- HU-08: no permitir ciclos ilimitados de reintento sobre un documento roto.
create or replace function public.abrir_trabajo(p_documento_id uuid)
returns jsonb
language plpgsql
security definer
set search_path = public, security
set row_security = off
as $$
declare
  v_documento public.documentos%rowtype;
  v_trabajo public.trabajos%rowtype;
  v_reintentos integer;
begin
  if auth.uid() is null or not security.usuario_tiene_permiso('documentos.analizar') then
    raise exception 'sin_permiso' using errcode = '42501';
  end if;

  select * into v_documento
    from public.documentos
   where id = p_documento_id and eliminado_en is null
   for update;
  if not found or v_documento.usuario_id <> auth.uid() then
    raise exception 'documento_no_encontrado' using errcode = 'P0002';
  end if;

  update public.trabajos
     set estado = 'interrumpido', finalizado_en = now(),
         duracion_ms = case when iniciado_en is not null
           then greatest(0, (extract(epoch from (now() - iniciado_en)) * 1000)::bigint)
           else 0 end,
         error_mensaje = 'El trabajo se interrumpió por falta de actividad'
   where documento_id = p_documento_id
     and usuario_id = auth.uid()
     and estado in ('en_cola', 'en_proceso')
     and ultimo_latido_en < now() - interval '2 minutes';

  if exists (
    select 1 from public.trabajos
     where documento_id = p_documento_id and estado in ('en_cola', 'en_proceso')
  ) then
    raise exception 'trabajo_activo' using errcode = '23505';
  end if;
  if v_documento.estado = 'completado' then
    raise exception 'documento_ya_completado' using errcode = '23505';
  end if;

  select count(*) into v_reintentos
    from public.trabajos
   where documento_id = p_documento_id
     and usuario_id = auth.uid()
     and estado = 'interrumpido';
  if v_reintentos >= 3 then
    raise exception 'limite_reintentos' using errcode = 'P0803';
  end if;

  insert into public.trabajos(documento_id, usuario_id, tipo, estado, progreso, modo, ultimo_latido_en)
  values (p_documento_id, auth.uid(), 'analisis', 'en_cola', 0, 'navegador_local', now())
  returning * into v_trabajo;
  update public.documentos set estado = 'en_proceso', error_mensaje = null, actualizado_en = now()
   where id = p_documento_id;
  return to_jsonb(v_trabajo);
end;
$$;

revoke execute on function public.abrir_trabajo(uuid) from public, anon;
grant execute on function public.abrir_trabajo(uuid) to authenticated;
