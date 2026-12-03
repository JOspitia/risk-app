-- Uploads always use the same path ({document_id}.pdf). Without being able to
-- overwrite that object, a retry gets stuck: if the upload succeeds but
-- confirmation fails, or if the upload is interrupted, the
-- object is already in Storage and the retry conflicts with the same name.
--
-- These two policies enable retries (AC-10, SP-04, EC-06):
--
-- 1. `storage_objects_read` is expanded: the object belonging to a document that is not yet
--    archived can be read without `files.download`. The
--    confirmation only requires `documents.analyze` and needs to read the
--    object metadata to compare it with the declared values.
-- 2. `storage_objects_update` allows rewriting that same object under the
--    same conditions as the insert policy in migration 019.
--
-- `file_path IS NULL` is the condition for both: a document that has already
-- an archived file is never rewritten.
drop policy if exists storage_objects_read on storage.objects;

create policy storage_objects_read on storage.objects
  for select to authenticated
  using (
    bucket_id = 'documents'
    and (
      (
        security.user_has_permission('files.download')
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
      )
      or exists (
        -- The object belonging to a document that has not yet been archived. The
        -- path prefix must belong to the user, and an active
        -- organization is required: without both, a user who no longer
        -- belongs to the organization could still read the object.
        select 1
        from public.documents d
        where split_part(name, '/', 3) = d.id::text || '.pdf'
          and d.organization_id::text = (storage.foldername(name))[1]
          and (storage.foldername(name))[2] = auth.uid()::text
          and d.user_id = auth.uid()
          and d.file_path is null
          and d.deleted_at is null
          and security.active_organization() is not null
      )
    )
  );

drop policy if exists storage_objects_update on storage.objects;

create policy storage_objects_update on storage.objects
  for update to authenticated
  using (
    bucket_id = 'documents'
    and security.user_has_permission('documents.analyze')
    and (storage.foldername(name))[1] = security.active_organization()::text
    and (storage.foldername(name))[2] = auth.uid()::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\.pdf$'
    and exists (
      select 1
      from public.documents d
      where split_part(name, '/', 3) = d.id::text || '.pdf'
        and d.organization_id::text = (storage.foldername(name))[1]
        and d.user_id = auth.uid()
        and d.file_path is null
        and d.deleted_at is null
    )
  )
  with check (
    bucket_id = 'documents'
    and security.user_has_permission('documents.analyze')
    and (storage.foldername(name))[1] = security.active_organization()::text
    and (storage.foldername(name))[2] = auth.uid()::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\.pdf$'
    and exists (
      select 1
      from public.documents d
      where split_part(name, '/', 3) = d.id::text || '.pdf'
        and d.organization_id::text = (storage.foldername(name))[1]
        and d.user_id = auth.uid()
        and d.file_path is null
        and d.deleted_at is null
    )
  );
