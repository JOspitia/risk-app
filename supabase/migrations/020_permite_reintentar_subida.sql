-- La subida va siempre a la misma ruta ({documento_id}.pdf). Sin poder
-- reescribir ese objeto, el reintento queda en un callejon: si la subida
-- funciona y la confirmacion falla, o si la subida se interrumpe a mitad, el
-- objeto ya esta en Storage y el reintento choca contra el mismo nombre.
--
-- Estas dos politicas cierran el reintento (CA-10, SP-04, EC-06):
--
-- 1. `archivos_leer` se amplía: el objeto propio de un documento que todavia
--    no esta archivado se puede leer sin `archivos.descargar`. La
--    confirmacion solo exige `documentos.analizar` y necesita leer los
--    metadatos del objeto para compararlos con los declarados.
-- 2. `archivos_actualizar` permite reescribir ese mismo objeto, con las
--    mismas condiciones que la politica de insercion de la migracion 019.
--
-- `ruta_archivo IS NULL` es la condicion de las dos: un documento ya
-- archivado no se reescribe nunca.
drop policy if exists archivos_leer on storage.objects;

create policy archivos_leer on storage.objects
  for select to authenticated
  using (
    bucket_id = 'documentos'
    and (
      (
        security.usuario_tiene_permiso('archivos.descargar')
        and (
          (storage.foldername(name))[1] = security.organizacion_activa()::text
          or exists (
            select 1
            from public.documentos d
            where d.ruta_archivo = name
              and d.usuario_id = auth.uid()
              and d.eliminado_en is null
          )
        )
      )
      or exists (
        -- El objeto propio de un documento que todavia no esta archivado. El
        -- prefijo de la ruta tiene que ser el del propio usuario y hace falta
        -- una organizacion activa: sin las dos cosas, un usuario que ya no
        -- pertenece a la organizacion seguia leyendo su objeto.
        select 1
        from public.documentos d
        where split_part(name, '/', 3) = d.id::text || '.pdf'
          and d.organizacion_id::text = (storage.foldername(name))[1]
          and (storage.foldername(name))[2] = auth.uid()::text
          and d.usuario_id = auth.uid()
          and d.ruta_archivo is null
          and d.eliminado_en is null
          and security.organizacion_activa() is not null
      )
    )
  );

drop policy if exists archivos_actualizar on storage.objects;

create policy archivos_actualizar on storage.objects
  for update to authenticated
  using (
    bucket_id = 'documentos'
    and security.usuario_tiene_permiso('documentos.analizar')
    and (storage.foldername(name))[1] = security.organizacion_activa()::text
    and (storage.foldername(name))[2] = auth.uid()::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\.pdf$'
    and exists (
      select 1
      from public.documentos d
      where split_part(name, '/', 3) = d.id::text || '.pdf'
        and d.organizacion_id::text = (storage.foldername(name))[1]
        and d.usuario_id = auth.uid()
        and d.ruta_archivo is null
        and d.eliminado_en is null
    )
  )
  with check (
    bucket_id = 'documentos'
    and security.usuario_tiene_permiso('documentos.analizar')
    and (storage.foldername(name))[1] = security.organizacion_activa()::text
    and (storage.foldername(name))[2] = auth.uid()::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\.pdf$'
    and exists (
      select 1
      from public.documentos d
      where split_part(name, '/', 3) = d.id::text || '.pdf'
        and d.organizacion_id::text = (storage.foldername(name))[1]
        and d.usuario_id = auth.uid()
        and d.ruta_archivo is null
        and d.eliminado_en is null
    )
  );
