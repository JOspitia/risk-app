-- 044 - Delete the PDF response objects of a report when the report is deleted
--
-- HU-13 uploads private PDF responses into the `responses` bucket: one for a
-- finding (`risk_responses`) and one for the pentest report
-- (`pentest_responses`). The rows cascaded with their parent, but the
-- **objects in Storage did not**: deleting a report left its response files
-- in the bucket forever (gate 13.1 and 13.5 of `CHECKLIST.md`).
--
-- Two things are needed:
--
-- 1. A delete policy for the `responses` bucket. The bucket had only a read
--    and an upload policy, so no user could remove an object. The rule
--    mirrors the rule of the `documents` bucket (migration 030): the actor
--    needs `documents.delete`, and the document must be the actor's own or
--    belong to the actor's organization with the administrative permission.
--
-- 2. The `delete_document` function removes the response rows in the same
--    transaction as the rest of the dependent rows. The objects are deleted
--    by the API **before** this function is called, with the actor's JWT,
--    exactly like the archived PDF of the document itself.
-- =============================================================================

-- Delete: authorized by the same rule as the read of the bucket, restricted
-- to the actor who may delete the document the response belongs to.
create policy responses_storage_delete on storage.objects
  for delete to authenticated
  using (
    bucket_id = 'responses'
    and security.user_has_permission('documents.delete')
    and (
      exists (
        select 1
        from public.risk_responses rr
          join public.risks r on r.id = rr.risk_id
          join public.documents d on d.id = r.document_id
         where rr.file_path = name
           and d.deleted_at is null
           and (
             d.user_id = (select auth.uid())
             or (
               d.organization_id = security.active_organization()
               and security.user_has_permission('users.manage')
             )
           )
      )
      or exists (
        select 1
        from public.pentest_responses pr
          join public.documents d on d.id = pr.document_id
         where pr.file_path = name
           and d.deleted_at is null
           and (
             d.user_id = (select auth.uid())
             or (
               d.organization_id = security.active_organization()
               and security.user_has_permission('users.manage')
             )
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

  -- The PDF responses of the report and of its findings. Their objects in
  -- Storage are deleted by the API before this function runs, with the
  -- actor's JWT, exactly like the archived PDF of the document itself.
  delete from public.risk_responses
   where risk_id in (
     select id from public.risks where document_id = p_document_id
   );
  delete from public.pentest_responses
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
  'Soft-deletes the document and transactionally cleans up its dependencies, its PDF responses, and the audit log (HU-12, HU-13). Storage is deleted before this function is called.';
