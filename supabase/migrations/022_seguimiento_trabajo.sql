-- HU-08: aperturas y reportes atómicos, con progreso monotónico y expiración perezosa.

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
begin
  if auth.uid() is null or not security.usuario_tiene_permiso('documentos.analizar') then
    raise exception 'sin_permiso' using errcode = '42501';
  end if;

  select * into v_documento
    from public.documentos
   where id = p_documento_id and eliminado_en is null;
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

create or replace function public.reportar_trabajo(p_trabajo_id uuid, p_reporte jsonb)
returns jsonb
language plpgsql
security definer
set search_path = public, security
set row_security = off
as $$
declare
  v_trabajo public.trabajos%rowtype;
  v_actividad jsonb;
  v_usuario uuid := auth.uid();
  v_progreso int := (p_reporte->>'progreso')::int;
  v_estado text := coalesce(p_reporte->>'estado', 'en_proceso');
begin
  if v_usuario is null or not security.usuario_tiene_permiso('documentos.analizar') then
    raise exception 'sin_permiso' using errcode = '42501';
  end if;
  select * into v_trabajo from public.trabajos where id = p_trabajo_id for update;
  if not found then raise exception 'trabajo_no_encontrado' using errcode = 'P0002'; end if;
  if v_trabajo.usuario_id <> v_usuario then
    raise exception 'trabajo_no_pertenece' using errcode = '42501';
  end if;
  if v_trabajo.estado not in ('en_cola', 'en_proceso') then
    raise exception 'trabajo_cerrado' using errcode = 'P0801';
  end if;
  if v_estado not in ('en_proceso', 'error', 'cancelado') then
    raise exception 'estado_invalido' using errcode = 'P0802';
  end if;

  if v_trabajo.estado = 'en_cola' then
    update public.trabajos set estado = 'en_proceso', iniciado_en = now() where id = p_trabajo_id;
  end if;
  update public.trabajos
     set progreso = greatest(progreso, v_progreso),
         paso_actual = coalesce(p_reporte->>'paso_actual', paso_actual),
         ultimo_latido_en = now(),
         estado = v_estado,
         error_mensaje = case when v_estado = 'error' then p_reporte->>'error_mensaje' else null end,
         finalizado_en = case when v_estado in ('error', 'cancelado') then now() else null end,
         duracion_ms = case when v_estado in ('error', 'cancelado') and iniciado_en is not null
           then greatest(0, (extract(epoch from (now() - iniciado_en)) * 1000)::bigint)
           else duracion_ms end
   where id = p_trabajo_id
   returning * into v_trabajo;

  for v_actividad in select value from jsonb_array_elements(coalesce(p_reporte->'actividades', '[]'::jsonb)) loop
    insert into public.trabajo_actividades(
      trabajo_id, id_reporte, tipo, mensaje, pagina_inicio, pagina_fin, duracion_ms
    ) values (
      p_trabajo_id, v_actividad->>'id_reporte', v_actividad->>'tipo',
      nullif(v_actividad->>'mensaje', ''),
      nullif(v_actividad->>'pagina_inicio', '')::int,
      nullif(v_actividad->>'pagina_fin', '')::int,
      nullif(v_actividad->>'duracion_ms', '')::int
    ) on conflict (trabajo_id, id_reporte) do nothing;
  end loop;

  if v_estado in ('error', 'cancelado') then
    update public.documentos set estado = 'error', error_mensaje = v_trabajo.error_mensaje,
      actualizado_en = now() where id = v_trabajo.documento_id;
  end if;
  return to_jsonb(v_trabajo);
end;
$$;

revoke execute on function public.reportar_trabajo(uuid, jsonb) from public, anon;
grant execute on function public.reportar_trabajo(uuid, jsonb) to authenticated;

create or replace function public.consultar_trabajo(p_trabajo_id uuid)
returns jsonb
language plpgsql
security definer
set search_path = public, security
set row_security = off
as $$
declare
  v_trabajo public.trabajos%rowtype;
  v_actividades jsonb;
begin
  if auth.uid() is null or not security.usuario_tiene_permiso('documentos.ver') then
    raise exception 'sin_permiso' using errcode = '42501';
  end if;
  select * into v_trabajo from public.trabajos where id = p_trabajo_id;
  if not found then raise exception 'trabajo_no_encontrado' using errcode = 'P0002'; end if;
  if v_trabajo.usuario_id <> auth.uid() then
    raise exception 'trabajo_no_pertenece' using errcode = '42501';
  end if;
  if v_trabajo.estado in ('en_cola', 'en_proceso')
     and coalesce(v_trabajo.ultimo_latido_en, v_trabajo.creado_en) < now() - interval '2 minutes' then
    update public.trabajos
       set estado = 'interrumpido', finalizado_en = now(),
           duracion_ms = case when iniciado_en is not null
             then greatest(0, (extract(epoch from (now() - iniciado_en)) * 1000)::bigint)
             else 0 end,
           error_mensaje = 'El trabajo se interrumpió por falta de actividad'
     where id = p_trabajo_id returning * into v_trabajo;
    update public.documentos set estado = 'error', error_mensaje = v_trabajo.error_mensaje,
      actualizado_en = now() where id = v_trabajo.documento_id;
    insert into public.trabajo_actividades(trabajo_id, id_reporte, tipo, mensaje)
    values (p_trabajo_id, 'expiracion:' || p_trabajo_id::text, 'persistencia',
      'Trabajo interrumpido por falta de latido') on conflict do nothing;
  end if;
  select coalesce(jsonb_agg(jsonb_build_object(
    'id_reporte', a.id_reporte, 'tipo', a.tipo, 'mensaje', a.mensaje,
    'pagina_inicio', a.pagina_inicio, 'pagina_fin', a.pagina_fin,
    'duracion_ms', a.duracion_ms, 'creado_en', a.creado_en
  ) order by a.creado_en), '[]'::jsonb) into v_actividades
    from public.trabajo_actividades a where a.trabajo_id = p_trabajo_id;
  return to_jsonb(v_trabajo) || jsonb_build_object('actividades', v_actividades);
end;
$$;

revoke execute on function public.consultar_trabajo(uuid) from public, anon;
grant execute on function public.consultar_trabajo(uuid) to authenticated;
