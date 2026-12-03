-- The native SDK upload uses the browser's JWT. The policy requires the permission,
-- the user's own path prefix, and a document registered by the API but not yet archived.
drop policy if exists storage_objects_insert on storage.objects;

create policy storage_objects_insert on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'documents'
    and security.user_has_permission('documents.analyze')
    and (storage.foldername(name))[1] = security.active_organization()::text
    and (storage.foldername(name))[2] = (select auth.uid())::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\.pdf$'
    and exists (
      select 1
      from public.documents d
      where split_part(name, '/', 3) = d.id::text || '.pdf'
        and d.organization_id::text = (storage.foldername(name))[1]
        and d.user_id = (select auth.uid())
        and d.file_path is null
        and d.deleted_at is null
    )
  );
