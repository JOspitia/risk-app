-- La carga nativa del SDK usa el JWT del navegador. La política exige permiso,
-- prefijo propio y un documento sin archivar previamente registrado por la API.
drop policy if exists archivos_insertar on storage.objects;

create policy archivos_insertar on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'documentos'
    and security.usuario_tiene_permiso('documentos.analizar')
    and (storage.foldername(name))[1] = security.organizacion_activa()::text
    and (storage.foldername(name))[2] = (select auth.uid())::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\.pdf$'
    and exists (
      select 1
      from public.documentos d
      where split_part(name, '/', 3) = d.id::text || '.pdf'
        and d.organizacion_id::text = (storage.foldername(name))[1]
        and d.usuario_id = (select auth.uid())
        and d.ruta_archivo is null
        and d.eliminado_en is null
    )
  );
