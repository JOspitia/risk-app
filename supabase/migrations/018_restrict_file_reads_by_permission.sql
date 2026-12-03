-- Storage is a public direct-access boundary: the permission must also be
-- checked here, not only in the use case that signs download links.
drop policy if exists storage_objects_read on storage.objects;

create policy storage_objects_read on storage.objects
  for select to authenticated
  using (
    bucket_id = 'documents'
    and security.user_has_permission('files.download')
    and (
      (storage.foldername(name))[1] = security.active_organization()::text
      or exists (
        select 1
        from public.documents d
        where d.file_path = name
          and d.user_id = auth.uid()
          and d.deleted_at is null
      )
    )
  );
