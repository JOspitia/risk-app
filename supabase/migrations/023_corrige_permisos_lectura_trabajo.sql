-- Distingue una falta de permiso de una fila ajena al consultar un trabajo.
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
    raise exception 'sin_permiso' using errcode = 'P0804';
  end if;
  select * into v_trabajo from public.trabajos where id = p_trabajo_id;
  if not found or v_trabajo.usuario_id <> auth.uid() then
    raise exception 'trabajo_no_encontrado' using errcode = 'P0002';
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
  return to_jsonb(v_trabajo) || jsonb_build_object(
    'duracion_ms', case
      when v_trabajo.estado in ('en_cola', 'en_proceso') and v_trabajo.iniciado_en is not null
        then greatest(0, (extract(epoch from (now() - v_trabajo.iniciado_en)) * 1000)::bigint)
      else v_trabajo.duracion_ms
    end,
    'actividades', v_actividades
  );
end;
$$;

revoke execute on function public.consultar_trabajo(uuid) from public, anon;
grant execute on function public.consultar_trabajo(uuid) to authenticated;
