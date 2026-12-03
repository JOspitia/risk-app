-- =============================================================================
-- 004 — Private bucket and storage policies
--
-- ADR-20: documents are archived in a private Supabase Storage bucket,
-- uploaded directly from the browser (the API cannot receive a 30 MB PDF).
--
-- The object path encodes the scope:
--   {organization_id}/{user_id}/{document_id}.pdf
-- This lets the policy resolve access by prefix, without a lookup table, and the file
-- inherits its document's isolation.
--
-- BOTH first segments are checked: validating only the first would let a user write
-- inside another user's folder in the same organization.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- The bucket
-- -----------------------------------------------------------------------------

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'documents', 'documents', false,
  52428800,                          -- 50 MB (Supabase Free plan limit)
  array['application/pdf']
)
on conflict (id) do update
  set name                = excluded.name,
      public              = excluded.public,
      file_size_limit     = excluded.file_size_limit,
      allowed_mime_types  = excluded.allowed_mime_types;

-- -----------------------------------------------------------------------------
-- Policies on storage.objects
--
-- These control all file operations, including signed URL creation.
-- -----------------------------------------------------------------------------

-- Upload: the prefix is {organization_id}/{user_id}/{document_id}.pdf, and its first
-- two segments must belong to the user.
create policy storage_objects_insert on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'documents'
    and (storage.foldername(name))[1] = security.active_organization()::text
    and (storage.foldername(name))[2] = auth.uid()::text
    and (storage.foldername(name))[3] is not null
    and lower(right(name, 4)) = '.pdf'
  );

-- Read: the organization folder, or an archived document owned by the user.
-- The second case covers the owner when the document's organization is no longer active
-- (for example, if the file belongs to a previous membership).
create policy storage_objects_read on storage.objects
  for select to authenticated
  using (
    bucket_id = 'documents'
    and (
      (storage.foldername(name))[1] = security.active_organization()::text
      or exists (
        select 1
        from documents d
        where d.file_path = name
          and d.user_id = auth.uid()
          and d.deleted_at is null
      )
    )
  );

-- Update: the object key is its path, and the path does not change. Only owned objects
-- can be updated, in case the same PDF is rewritten (same document, same hash).
-- Both `using` and `with check` require the same prefix.
create policy storage_objects_update on storage.objects
  for update to authenticated
  using (
    bucket_id = 'documents'
    and (storage.foldername(name))[1] = security.active_organization()::text
    and (storage.foldername(name))[2] = auth.uid()::text
  )
  with check (
    bucket_id = 'documents'
    and (storage.foldername(name))[1] = security.active_organization()::text
    and (storage.foldername(name))[2] = auth.uid()::text
  );

-- Delete: authorized by the same rule as read, restricted to the owner.
-- Without this policy, a user could not delete their own file as required by RF-25 (HU-12).
create policy storage_objects_delete on storage.objects
  for delete to authenticated
  using (
    bucket_id = 'documents'
    and exists (
      select 1
      from documents d
      where d.file_path = name
        and d.user_id = auth.uid()
        and d.deleted_at is null
    )
  );
