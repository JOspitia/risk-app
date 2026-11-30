-- =============================================================================
-- 030 — Eliminacion logica del documento con limpieza atomica de dependencias
--
-- HU-12. Storage se elimina antes, con el JWT del actor. Esta funcion hace en
-- una sola transaccion el soft delete, la limpieza de las filas dependientes y
-- la auditoria. La fila de `documentos` y su hash sobreviven como tombstone.
-- =============================================================================

-- Un analista puede eliminar su propio archivo; un administrador puede
-- eliminar cualquier archivo de su organizacion. `documentos.borrar` se
-- valida en el caso de uso y tambien en la RPC, y no se confunde con el rol
-- administrativo al evaluar objetos ajenos.
drop policy if exists archivos_borrar on storage.objects;
create policy archivos_borrar on storage.objects
  for delete to authenticated
  using (
    bucket_id = 'documentos'
    and exists (
      select 1
      from public.documentos d
      where d.ruta_archivo = name
        and d.eliminado_en is null
        and security.usuario_tiene_permiso('documentos.borrar')
        and (
          d.usuario_id = (select auth.uid())
          or (
            d.organizacion_id = security.organizacion_activa()
            and security.usuario_tiene_permiso('usuarios.gestionar')
          )
        )
    )
  );

create or replace function public.eliminar_documento(
  p_documento_id uuid,
  p_ip           text default null,
  p_user_agent   text default null
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_documento public.documentos%rowtype;
  v_actor     text;
begin
  if auth.uid() is null or not security.usuario_tiene_permiso('documentos.borrar') then
    raise exception 'sin_permiso_eliminar_documento' using errcode = 'P0601';
  end if;

  select d.* into v_documento
    from public.documentos d
   where d.id = p_documento_id
     and d.eliminado_en is null
     and (
       d.usuario_id = auth.uid()
       or (
         d.organizacion_id = security.organizacion_activa()
         and security.usuario_tiene_permiso('usuarios.gestionar')
       )
     )
   for update;

  if not found then
    raise exception 'documento_no_encontrado' using errcode = 'P0600';
  end if;

  -- El historial apunta al analisis vigente que reemplazo cada version; hay
  -- que quitarlo antes de borrar ese analisis. Las actividades se eliminan
  -- por la cascada de trabajos.
  delete from public.documentos_compartidos
   where documento_id = p_documento_id;
  delete from public.bloques
   where documento_id = p_documento_id;
  delete from public.analisis_historial
   where documento_id = p_documento_id;
  delete from public.analisis_documentos
   where documento_id = p_documento_id;
  delete from public.trabajos
   where documento_id = p_documento_id;

  update public.documentos
     set eliminado_en = now(),
         ruta_archivo = null,
         actualizado_en = now()
   where id = p_documento_id;

  select coalesce(nullif(p.nombres || ' ' || p.apellido_1, ' '), p.correo)
    into v_actor
    from public.perfiles p
   where p.id = auth.uid();

  insert into public.auditoria (
    organizacion_id, usuario_id, actor, accion, entidad, entidad_id,
    detalles, ip, user_agent
  ) values (
    v_documento.organizacion_id,
    auth.uid(),
    coalesce(v_actor, auth.jwt() ->> 'email', auth.uid()::text),
    'documento.eliminado',
    'documento',
    p_documento_id,
    jsonb_build_object('archivo_eliminado', v_documento.ruta_archivo is not null),
    nullif(p_ip, '')::inet,
    p_user_agent
  );
end;
$$;

revoke execute on function public.eliminar_documento(uuid, text, text) from public;
revoke execute on function public.eliminar_documento(uuid, text, text) from anon;
grant execute on function public.eliminar_documento(uuid, text, text) to authenticated;

comment on function public.eliminar_documento(uuid, text, text) is
  'Soft delete del documento, limpieza transaccional de sus dependencias y auditoria (HU-12). Storage se elimina antes de invocar esta funcion.';
