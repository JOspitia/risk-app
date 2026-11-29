-- Storage es una frontera publica de acceso directo: el permiso tambien debe
-- verificarse aqui, no solo en el caso de uso que firma enlaces de descarga.
drop policy if exists archivos_leer on storage.objects;

create policy archivos_leer on storage.objects
  for select to authenticated
  using (
    bucket_id = 'documentos'
    and security.usuario_tiene_permiso('archivos.descargar')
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
  );
