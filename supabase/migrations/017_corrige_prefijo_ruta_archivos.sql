-- La ruta acordada es {organizacion}/{usuario}/{documento}.pdf: tiene dos
-- carpetas y un nombre de archivo. `storage.foldername` excluye el archivo,
-- por lo que comprobar su tercer elemento rechazaba todas las cargas validas.
drop policy if exists archivos_insertar on storage.objects;

create policy archivos_insertar on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'documentos'
    and (storage.foldername(name))[1] = security.organizacion_activa()::text
    and (storage.foldername(name))[2] = auth.uid()::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\.pdf$'
  );
