-- =============================================================================
-- 007 — Policies split by operation
--
-- The Supabase advisor reported 7 `multiple_permissive_policies` findings:
-- tables with two permissive policies for the same operation.
--
-- -----------------------------------------------------------------------------
-- WHY THIS IS A BUG, NOT A STYLE ISSUE
--
-- In Postgres, two permissive policies on the same table **are combined with OR**,
-- and Postgres always evaluates **both**: it cannot know which is more restrictive.
-- As a result, one policy can allow rows that the other forbids.
--
-- The issue was concrete in this project. These seven tables had read and write
-- policies declared as `for all`:
--
--     chunks                  { chunks_write, chunks_read }
--     document_analyses      { analyses_write, analyses_read }
--     analysis_history       { analysis_history_write, analysis_history_read }
--     model_configurations      { model_configurations_write, model_configurations_read }
--     organization_members  { members_write, members_read }
--     extraction_templates    { templates_write, templates_read }
--     jobs                 { jobs_write, jobs_read }
--
-- Because `for all` includes SELECT, each table had **two** read policies, and the
-- write predicate also applied to read-only queries. For example, the `chunks` write
-- condition required the document to belong to the user; combined with the read policy
-- using OR, reads passed without that check.
--
-- -----------------------------------------------------------------------------
-- THE FIX
--
-- Each `for all` policy is split into `for insert`, `for update`, and `for delete`
-- with the same condition. Each operation then has **one policy**, with no combination.
--
-- This preserves the behavior verified on 2026-11-28: owners see their own data,
-- shared data is visible through the share, and organization scope is respected.
-- The change prevents conditions from leaking across operations.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- chunks
-- -----------------------------------------------------------------------------

drop policy if exists chunks_write on chunks;

create policy chunks_insert on chunks
  for insert to authenticated
  with check (
    security.is_user_active()
    and security.document_belongs_to_user(chunks.document_id)
  );

create policy chunks_update on chunks
  for update to authenticated
  using (
    security.is_user_active()
    and security.document_belongs_to_user(chunks.document_id)
  )
  with check (
    security.is_user_active()
    and security.document_belongs_to_user(chunks.document_id)
  );

create policy chunks_delete on chunks
  for delete to authenticated
  using (
    security.is_user_active()
    and security.document_belongs_to_user(chunks.document_id)
  );

-- -----------------------------------------------------------------------------
-- document_analyses
-- -----------------------------------------------------------------------------

drop policy if exists analyses_write on document_analyses;

create policy analyses_insert on document_analyses
  for insert to authenticated
  with check (
    security.is_user_active()
    and security.document_belongs_to_user(document_analyses.document_id)
  );

create policy analyses_update on document_analyses
  for update to authenticated
  using (
    security.is_user_active()
    and security.document_belongs_to_user(document_analyses.document_id)
  )
  with check (
    security.is_user_active()
    and security.document_belongs_to_user(document_analyses.document_id)
  );

create policy analyses_delete on document_analyses
  for delete to authenticated
  using (
    security.is_user_active()
    and security.document_belongs_to_user(document_analyses.document_id)
  );

-- -----------------------------------------------------------------------------
-- analysis_history
-- -----------------------------------------------------------------------------

drop policy if exists analysis_history_write on analysis_history;

create policy analysis_history_insert on analysis_history
  for insert to authenticated
  with check (
    security.is_user_active()
    and security.document_belongs_to_user(analysis_history.document_id)
  );

create policy analysis_history_update on analysis_history
  for update to authenticated
  using (
    security.is_user_active()
    and security.document_belongs_to_user(analysis_history.document_id)
  )
  with check (
    security.is_user_active()
    and security.document_belongs_to_user(analysis_history.document_id)
  );

create policy analysis_history_delete on analysis_history
  for delete to authenticated
  using (
    security.is_user_active()
    and security.document_belongs_to_user(analysis_history.document_id)
  );

-- -----------------------------------------------------------------------------
-- model_configurations
-- -----------------------------------------------------------------------------

drop policy if exists model_configurations_write on model_configurations;

create policy model_configurations_insert on model_configurations
  for insert to authenticated
  with check (
    security.is_user_active()
    and (
      (scope = 'user' and user_id = (select auth.uid()))
      or (scope = 'organization' and organization_id = security.active_organization())
    )
  );

create policy model_configurations_update on model_configurations
  for update to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and (
      (scope = 'user' and user_id = (select auth.uid()))
      or (scope = 'organization' and organization_id = security.active_organization())
    )
    and security.user_has_permission('model_configuration.edit')
  )
  with check (
    security.is_user_active()
    and (
      (scope = 'user' and user_id = (select auth.uid()))
      or (scope = 'organization' and organization_id = security.active_organization())
    )
  );

create policy model_configurations_delete on model_configurations
  for delete to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and (
      (scope = 'user' and user_id = (select auth.uid()))
      or (scope = 'organization' and organization_id = security.active_organization())
    )
    and security.user_has_permission('model_configuration.edit')
  );

-- -----------------------------------------------------------------------------
-- organization_members
-- -----------------------------------------------------------------------------

drop policy if exists members_write on organization_members;

create policy members_insert on organization_members
  for insert to authenticated
  with check (
    security.is_user_active()
    and organization_id = security.active_organization()
    and (
      security.user_has_permission('organization.manage')
      or security.user_has_permission('users.manage')
    )
  );

create policy members_update on organization_members
  for update to authenticated
  using (
    security.is_user_active()
    and organization_id = security.active_organization()
    and (
      security.user_has_permission('organization.manage')
      or security.user_has_permission('users.manage')
    )
  )
  with check (
    security.is_user_active()
    and organization_id = security.active_organization()
    and (
      security.user_has_permission('organization.manage')
      or security.user_has_permission('users.manage')
    )
  );

create policy members_delete on organization_members
  for delete to authenticated
  using (
    security.is_user_active()
    and organization_id = security.active_organization()
    and (
      security.user_has_permission('organization.manage')
      or security.user_has_permission('users.manage')
    )
  );

-- -----------------------------------------------------------------------------
-- extraction_templates
-- -----------------------------------------------------------------------------

drop policy if exists templates_write on extraction_templates;

create policy templates_insert on extraction_templates
  for insert to authenticated
  with check (
    security.is_user_active()
    and organization_id = security.active_organization()
    and security.user_has_permission('templates.edit')
  );

create policy templates_update on extraction_templates
  for update to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and organization_id = security.active_organization()
    and security.user_has_permission('templates.edit')
  )
  with check (
    security.is_user_active()
    and organization_id = security.active_organization()
    and security.user_has_permission('templates.edit')
  );

create policy templates_delete on extraction_templates
  for delete to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and organization_id = security.active_organization()
    and security.user_has_permission('templates.edit')
  );

-- -----------------------------------------------------------------------------
-- jobs
-- -----------------------------------------------------------------------------

drop policy if exists jobs_write on jobs;

create policy jobs_insert on jobs
  for insert to authenticated
  with check (
    security.is_user_active()
    and user_id = (select auth.uid())
  );

create policy jobs_update on jobs
  for update to authenticated
  using (
    security.is_user_active()
    and user_id = (select auth.uid())
  )
  with check (
    security.is_user_active()
    and user_id = (select auth.uid())
  );

create policy jobs_delete on jobs
  for delete to authenticated
  using (
    security.is_user_active()
    and user_id = (select auth.uid())
  );

-- -----------------------------------------------------------------------------
-- document: the only table left with two policies for the same operation
--
-- `documents_insert` (insert) and `documents_update` (update) apply to different
-- operations, so they are not combined. Leave them as they are.
-- -----------------------------------------------------------------------------
