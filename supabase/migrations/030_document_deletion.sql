-- 030 - Soft-delete a document and atomically clean up its dependencies
-- 030 - Soft-delete the document and atomically clean up its dependencies
--
-- HU-12. Storage is deleted first using the actor's JWT. This function performs
-- the soft delete, dependent-row cleanup, and audit log in one transaction. The
-- `documents` row and its hash remain as a tombstone.
-- =============================================================================

-- An analyst can delete their own file; an administrator can
-- delete any file in their organization. `documents.delete` is
-- checked in both the use case and the RPC; it is not confused with the
-- administrative role when evaluating other users' objects.
drop policy if exists storage_objects_delete on storage.objects;
create policy storage_objects_delete on storage.objects
  for delete to authenticated
  using (
    bucket_id = 'documents'
    and exists (
      select 1
      from public.documents d
      where d.file_path = name
        and d.deleted_at is null
        and security.user_has_permission('documents.delete')
        and (
          d.user_id = (select auth.uid())
          or (
            d.organization_id = security.active_organization()
            and security.user_has_permission('users.manage')
          )
        )
    )
  );

create or replace function public.delete_document(
  p_document_id uuid,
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
  v_document public.documents%rowtype;
  v_actor     text;
begin
  if auth.uid() is null or not security.user_has_permission('documents.delete') then
    raise exception 'document_delete_permission_required' using errcode = 'P0601';
  end if;

  select d.* into v_document
    from public.documents d
   where d.id = p_document_id
     and d.deleted_at is null
     and (
       d.user_id = auth.uid()
       or (
         d.organization_id = security.active_organization()
         and security.user_has_permission('users.manage')
       )
     )
   for update;

  if not found then
    raise exception 'document_not_found' using errcode = 'P0600';
  end if;

  -- History points to the current analysis that replaced each version; it must be
  -- removed before deleting that analysis. Activities are deleted through the jobs cascade.
  delete from public.shared_documents
   where document_id = p_document_id;
  delete from public.chunks
   where document_id = p_document_id;
  delete from public.analysis_history
   where document_id = p_document_id;
  delete from public.document_analyses
   where document_id = p_document_id;
  delete from public.jobs
   where document_id = p_document_id;

  update public.documents
     set deleted_at = now(),
         file_path = null,
         updated_at = now()
   where id = p_document_id;

  select coalesce(nullif(p.first_name || ' ' || p.last_name, ' '), p.email)
    into v_actor
    from public.profiles p
   where p.id = auth.uid();

  insert into public.audit_log (
    organization_id, user_id, actor, action, entity, entity_id,
    details, ip, user_agent
  ) values (
    v_document.organization_id,
    auth.uid(),
    coalesce(v_actor, auth.jwt() ->> 'email', auth.uid()::text),
    'document.deleted',
    'document',
    p_document_id,
    jsonb_build_object('file_deleted', v_document.file_path is not null),
    nullif(p_ip, '')::inet,
    p_user_agent
  );
end;
$$;

revoke execute on function public.delete_document(uuid, text, text) from public;
revoke execute on function public.delete_document(uuid, text, text) from anon;
grant execute on function public.delete_document(uuid, text, text) to authenticated;

comment on function public.delete_document(uuid, text, text) is
  'Soft-deletes the document and transactionally cleans up its dependencies and audit log (HU-12). Storage is deleted before this function is called.';
