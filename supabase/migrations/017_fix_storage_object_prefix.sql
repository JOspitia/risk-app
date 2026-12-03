-- The agreed path is {organization}/{user}/{document}.pdf: it has two
-- directories and a file name. `storage.foldername` excludes the file,
-- so checking its third element rejected every valid upload.
drop policy if exists storage_objects_insert on storage.objects;

create policy storage_objects_insert on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'documents'
    and (storage.foldername(name))[1] = security.active_organization()::text
    and (storage.foldername(name))[2] = auth.uid()::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\.pdf$'
  );
