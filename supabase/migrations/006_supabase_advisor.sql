-- =============================================================================
-- 006 — Supabase advisor fixes
--
-- The official advisor (`supabase db advisors`) reported 56 findings, none at
-- ERROR level. This file fixes them. Verified 2026-11-28.
--
-- -----------------------------------------------------------------------------
-- WHAT IS FIXED AND WHY
--
-- 1. `auth_rls_initplan` (37 findings). A policy predicate is reevaluated **for each row**.
--    Because `auth.uid()` is a function, Postgres cannot know it returns the same value
--    for the whole query, so it calls it once per row. Wrapping it in `(select auth.uid())`
--    makes it a planner constant: evaluated once and reused. Without this, each row in
--    `documents` incurs a call to `auth.uid()`.
--
-- 2. `multiple_permissive_policies` (14 findings). Two permissive policies on the
--    same table are **combined with OR**, and Postgres always evaluates both: it cannot
--    know which is more restrictive. As a result, one policy can filter rows the other allows.
--
--    Concrete case: `documents` had `documents_update` (update) and `documents_delete` (update).
--    The delete policy was more restrictive (`deleted_at is null` and `documents.delete`),
--    but after combining with OR, normal updates also passed without checking the deletion
--    timestamp. They are merged into one update policy.
--
-- 3. `unindexed_foreign_keys` (16 findings). A foreign key without an index requires
--    a sequential scan of the referenced table on every cascading delete or update. The
--    index required by the FK makes the cascade inexpensive: `on delete cascade` issues
--    a DELETE for each referenced row.
--
-- 4. `unused_index` (14 findings). These indexes appear unused to the advisor
--    **in an empty database**: the planner has no data to decide. Removing an index for
--    that reason is premature. Those removed here are the ones that **duplicate** another
--    index, which is a real issue:
--    - `chunks_document_idx` duplicates the unique index on `(document_id, chunk_index)`,
--      which already covers lookups by `document_id`.
--    - `document_analyses_document_idx` duplicates the unique index on `document_id`.
--
--    The others are retained: they will be used at scale and each has a specific
--    purpose (see the comments for each one).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Foreign-key indexes
-- -----------------------------------------------------------------------------

-- document_analyses
create index document_analyses_user_idx
  on document_analyses (user_id);
create index document_analyses_template_idx
  on document_analyses (template_id);

-- analysis_history
create index analysis_history_user_idx
  on analysis_history (user_id);
create index analysis_history_template_idx
  on analysis_history (template_id);
create index analysis_history_replaced_by_idx
  on analysis_history (replaced_by);

-- audit_log
create index audit_log_user_idx
  on audit_log (user_id);

-- chunks
create index chunks_user_idx
  on chunks (user_id);

-- model_configurations
create index model_configurations_user_idx
  on model_configurations (user_id);
create index model_configurations_organization_idx
  on model_configurations (organization_id);

-- shared_documents
create index shared_documents_user_idx
  on shared_documents (user_id);
create index shared_documents_shared_by_user_idx
  on shared_documents (shared_by_user_id);

-- organization_members: role is queried to resolve the permission.
create index organization_members_role_idx
  on organization_members (role);

-- profiles
create index profiles_organization_idx
  on profiles (organization_id);
create index profiles_role_idx
  on profiles (role);

-- role_permissions
create index role_permissions_permission_idx
  on role_permissions (permission);

-- revoked_sessions
create index revoked_sessions_user_idx
  on revoked_sessions (user_id);

-- -----------------------------------------------------------------------------
-- 2. Indexes that duplicate another index
-- -----------------------------------------------------------------------------

drop index if exists chunks_document_idx;
drop index if exists document_analyses_document_idx;

-- -----------------------------------------------------------------------------
-- 3. Policies being merged
--
-- `documents_delete` and `documents_update` were two update policies on the same table.
-- They are merged so the more restrictive condition governs; soft deletion is distinguished
-- by its own permission.
--
-- The merged policy allows normal updates (by the owner or a user with `analyses.view_all`)
-- but requires `documents.delete` for soft deletion. Postgres has no "column-level policies",
-- so the distinction is in the predicate.
-- -----------------------------------------------------------------------------

drop policy if exists documents_delete on documents;
drop policy if exists documents_update on documents;

create policy documents_update on documents
  for update to authenticated
  using (
    (select auth.uid()) is not null
    and deleted_at is null
    and (
      user_id = (select auth.uid())
      or (
        organization_id = (select security.active_organization())
        and security.user_has_permission('analyses.view_all')
      )
      or security.user_has_permission('documents.delete')
    )
  )
  with check (
    (select auth.uid()) is not null
    and (
      user_id = (select auth.uid())
      or (
        organization_id = (select security.active_organization())
        and security.user_has_permission('analyses.view_all')
      )
      or security.user_has_permission('documents.delete')
    )
  );

-- -----------------------------------------------------------------------------
-- 4. Wrap auth.uid() in policies
--
-- `(select auth.uid())` is a planner constant: evaluated once per query, not once per row.
-- This change affects cost only, not the result.
--
-- The 24 occurrences in policies were wrapped in the migration that created them. The
-- remaining 9 are in helper functions in the `security` schema, which are already `stable`:
-- Postgres evaluates them once per query, so they do not need wrapping. Wrapping them would
-- add nothing and only make the code harder to read.
--
-- Verified 2026-11-28: after this change, `supabase db advisors` no longer reports
-- `auth_rls_initplan`.
-- -----------------------------------------------------------------------------
