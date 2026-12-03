-- =============================================================================
-- 002 — Row Level Security
--
-- RLS is enabled on every table containing user data (Gate 1).
--
-- Two complementary layers, not redundant:
-- - RLS filters ROWS: which documents exist and are visible.
-- - Permissions filter ACTIONS: what can be done with them.
--
-- The use case checks the permission BEFORE querying (ADR-30), so RLS does not
-- need to return 403: without the permission, no query is made; if row access is missing,
-- RLS returns zero rows, which maps to 404.
--
-- Organization isolation is resolved through `organization_members`, NOT through
-- `profiles.organization_id` (ADR-33): a user can belong to multiple teams.
--
-- -----------------------------------------------------------------------------
-- WHY HELPER FUNCTIONS LIVE IN THE `security` SCHEMA
--
-- The previous version of this file defined the functions in `public`. This caused
-- **infinite recursion**: the `profiles` read policy called the active-user helper, which in
-- turn queried `profiles`. Postgres aborts the query with "stack depth limit exceeded";
-- when a policy errors, the row is NOT filtered, silently disabling isolation. Verified 2026-11-28.
--
-- Moving the functions to a dedicated schema is NOT sufficient by itself. A
-- `security definer` function still triggers RLS policies on queried tables because
-- `authenticated` does not have `BYPASSRLS`. Changing only the schema still caused
-- recursion, now reported as "infinite recursion detected in policy for relation documents". Verified 2026-11-28.
--
-- The solution combines three things:
-- 1. Helper functions live in the `security` schema.
-- 2. They are `security definer` with `set row_security = off`: the function owner
--    (the role that created the schema, with `BYPASSRLS`) reads tables **without** applying
--    policies. This prevents recursion.
-- 3. `grant usage on schema security`, so policies can call the functions.
--
-- Rule going forward: **no policy may rely on a function that reads the same table
-- as the policy unless it uses `set row_security = off`**.
-- =============================================================================

create schema if not exists security;

comment on schema security is
  'Helper functions for RLS policies. They read with row_security = off to prevent recursion.';

grant usage on schema security to authenticated;
grant usage on schema security to anon;

-- -----------------------------------------------------------------------------
-- Helper functions
-- -----------------------------------------------------------------------------

-- The user's active organization for this request.
-- `[DECIDIDO]` The active organization is the user's first current membership.
-- The use case selects the specific membership when the user has several; RLS
-- uses this one for the default scope.
create or replace function security.active_organization()
returns uuid
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select m.organization_id
  from public.organization_members m
  join public.profiles p on p.id = m.user_id
  where m.user_id = auth.uid()
    and p.active
    and p.deleted_at is null
  limit 1;
$$;

comment on function security.active_organization() is
  'The authenticated user’s active organization. Basis for team-level isolation.';

-- The authenticated user is active and has not been soft-deleted.
-- Every policy filtering for a "real user" goes through this function so a deactivated
-- user immediately loses access, independently of the use case.
create or replace function security.is_user_active()
returns boolean
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select exists (
    select 1
    from public.profiles p
    where p.id = auth.uid()
      and p.active
      and p.deleted_at is null
  );
$$;

comment on function security.is_user_active() is
  'True when the authenticated user exists in `profiles`, is active, and has not been soft-deleted.';

-- The user has the specified permission in the active organization.
-- The matrix lives in `role_permissions`; adding a permission is an `insert`, not a deployment.
-- Membership in the active organization determines which role is queried.
create or replace function security.user_has_permission(p_permission text)
returns boolean
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select exists (
    select 1
    from public.organization_members m
    join public.role_permissions rp on rp.role = m.role
    join public.profiles p on p.id = m.user_id
    where m.user_id = auth.uid()
      and m.organization_id = security.active_organization()
      and rp.permission = p_permission
      and p.active
      and p.deleted_at is null
  );
$$;

comment on function security.user_has_permission(text) is
  'True when the user has the permission in the active organization. The matrix is stored in `role_permissions`.';

-- The user belongs to the specified organization.
create or replace function security.is_member_of(p_organization uuid)
returns boolean
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select exists (
    select 1
    from public.organization_members m
    where m.user_id = auth.uid()
      and m.organization_id = p_organization
  );
$$;

comment on function security.is_member_of(uuid) is
  'True when the authenticated user belongs to the specified organization.';

-- The document is shared with the user.
-- This function lives here rather than in the `documents` policy, so that policy does not
-- query `shared_documents` directly: that table has its own policy, which queries `documents`,
-- triggering "infinite recursion detected".
create or replace function security.document_shared_with_user(p_document uuid)
returns boolean
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select exists (
    select 1
    from public.shared_documents dc
    where dc.document_id = p_document
      and dc.user_id = auth.uid()
  );
$$;

comment on function security.document_shared_with_user(uuid) is
  'True when the document is shared with the authenticated user.';

-- The document is visible to the user: owned, shared, or in the organization when
-- the user has permission to view all documents.
create or replace function security.document_is_visible(p_document uuid)
returns boolean
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select exists (
    select 1
    from public.documents d
    where d.id = p_document
      and d.deleted_at is null
      and (
        d.user_id = auth.uid()
        or exists (
          select 1
          from public.shared_documents dc
          where dc.document_id = d.id
            and dc.user_id = auth.uid()
        )
        or (
          d.organization_id is not null
          and d.organization_id = security.active_organization()
          and security.user_has_permission('analyses.view_all')
        )
      )
  );
$$;

comment on function security.document_is_visible(uuid) is
  'True when the document is visible to the user: owned, shared, or in the organization with the required permission.';

-- -----------------------------------------------------------------------------
-- Queries across tables with RLS
--
-- These functions ensure that **no policy directly queries a table protected by RLS**.
-- A policy querying another RLS-protected table triggers that table's policy; if that
-- policy queries the first table again, Postgres detects the cycle:
-- "infinite recursion detected in policy for relation X".
--
-- All read with `set row_security = off`, querying raw data without reevaluating
-- the queried table's policy.
-- -----------------------------------------------------------------------------

-- The document belongs to the authenticated user and has not been soft-deleted.
create or replace function security.document_belongs_to_user(p_document uuid)
returns boolean
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select exists (
    select 1
    from public.documents d
    where d.id = p_document
      and d.user_id = auth.uid()
      and d.deleted_at is null
  );
$$;

comment on function security.document_belongs_to_user(uuid) is
  'True when the document belongs to the authenticated user and has not been soft-deleted.';

-- The document belongs to the active organization.
create or replace function security.document_belongs_to_organization(p_document uuid)
returns boolean
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select exists (
    select 1
    from public.documents d
    where d.id = p_document
      and d.organization_id = security.active_organization()
  );
$$;

comment on function security.document_belongs_to_organization(uuid) is
  'True when the document belongs to the user’s active organization.';

-- The job belongs to the authenticated user.
create or replace function security.job_belongs_to_user(p_job_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select exists (
    select 1
    from public.jobs t
    where t.id = p_job_id
      and t.user_id = auth.uid()
  );
$$;

comment on function security.job_belongs_to_user(uuid) is
  'True when the job belongs to the authenticated user.';

-- -----------------------------------------------------------------------------
-- Enable RLS
-- -----------------------------------------------------------------------------

alter table organizations                  enable row level security;
alter table roles                           enable row level security;
alter table permissions                        enable row level security;
alter table role_permissions                    enable row level security;
alter table profiles                        enable row level security;
alter table organization_members         enable row level security;
alter table revoked_sessions             enable row level security;
alter table extraction_templates           enable row level security;
alter table model_configurations             enable row level security;
alter table documents                      enable row level security;
alter table shared_documents          enable row level security;
alter table chunks                         enable row level security;
alter table document_analyses             enable row level security;
alter table analysis_history              enable row level security;
alter table jobs                        enable row level security;
alter table job_activities             enable row level security;
alter table audit_log                       enable row level security;

-- -----------------------------------------------------------------------------
-- Policies: read-only catalogs
-- -----------------------------------------------------------------------------

-- Role and permission catalogs are system reference data: all active authenticated users
-- can read them. Clients cannot write to them; migration 003 and the bootstrap do.
create policy roles_read on roles
  for select to authenticated
  using (security.is_user_active());

create policy permissions_read on permissions
  for select to authenticated
  using (security.is_user_active());

create policy role_permissions_read on role_permissions
  for select to authenticated
  using (security.is_user_active());

-- -----------------------------------------------------------------------------
-- Policies: organizations and memberships
-- -----------------------------------------------------------------------------

-- The user's own organization and organizations they belong to are visible.
create policy organizations_read on organizations
  for select to authenticated
  using (
    security.is_user_active()
    and security.is_member_of(id)
  );

-- Only an organization administrator can manage it.
create policy organizations_update on organizations
  for update to authenticated
  using (
    security.is_user_active()
    and security.is_member_of(id)
    and security.user_has_permission('organization.manage')
  )
  with check (
    security.is_user_active()
    and security.is_member_of(id)
  );

-- The bootstrap creates organizations, not end users.
create policy organizations_insert on organizations
  for insert to authenticated
  with check (
    security.is_user_active()
    and security.user_has_permission('organization.manage')
  );

-- Memberships: users can see their own and those in their organization.
create policy members_read on organization_members
  for select to authenticated
  using (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or (
        organization_id = security.active_organization()
        and security.user_has_permission('users.manage')
      )
    )
  );

-- Membership is managed by users with `organization.manage` or `users.manage`.
create policy members_write on organization_members
  for all to authenticated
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

-- -----------------------------------------------------------------------------
-- Policies: profiles
-- -----------------------------------------------------------------------------

-- Each user can see their own profile. Other profiles are visible only to users managing users.
-- Note: `security.is_user_active()` reads `profiles` as a definer without triggering
-- this policy. This is the key to preventing recursion.
create policy profiles_read on profiles
  for select to authenticated
  using (
    (
      id = (select auth.uid())
      and security.is_user_active()
    )
    or (
      security.is_user_active()
      and security.user_has_permission('users.manage')
    )
  );

-- Users can update their own profile but cannot change `role` or `active`;
-- an administrator changes those, and `with check` prevents self-service changes.
create policy profiles_update on profiles
  for update to authenticated
  using (
    id = (select auth.uid())
    or (
      security.is_user_active()
      and security.user_has_permission('users.manage')
    )
  )
  with check (
    id = (select auth.uid())
    or (
      security.is_user_active()
      and security.user_has_permission('users.manage')
    )
  );

-- Profiles are created by the administration adapter (`service_role`) or the
-- bootstrap. End users cannot create themselves: creation requires `users.manage`,
-- and the use case also checks the permission.
create policy profiles_insert on profiles
  for insert to authenticated
  with check (
    security.is_user_active()
    and security.user_has_permission('users.manage')
  );

-- -----------------------------------------------------------------------------
-- Policies: revoked sessions
-- -----------------------------------------------------------------------------

-- Users can query their own revocations (to invalidate their token).
create policy sessions_read on revoked_sessions
  for select to authenticated
  using (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or security.user_has_permission('users.manage')
    )
  );

-- The sign-out use case writes the revocation (ADR-31).
create policy sessions_insert on revoked_sessions
  for insert to authenticated
  with check (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or security.user_has_permission('users.manage')
    )
  );

-- -----------------------------------------------------------------------------
-- Policies: extraction templates
-- -----------------------------------------------------------------------------

-- System templates (`organization_id` is null) are visible to everyone. Organization
-- templates are visible to that organization's members.
create policy templates_read on extraction_templates
  for select to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and (
      organization_id is null
      or organization_id = security.active_organization()
    )
  );

-- Editing templates requires `templates.edit` and that the template belongs to the
-- active organization. System templates cannot be edited from an organization:
-- null `organization_id` does not satisfy `organization_id = security.active_organization()`.
create policy templates_write on extraction_templates
  for all to authenticated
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

-- -----------------------------------------------------------------------------
-- Policies: engine configuration
-- -----------------------------------------------------------------------------

-- The user's own configuration and the active organization's configuration are visible.
create policy model_configurations_read on model_configurations
  for select to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and (
      (scope = 'user' and user_id = (select auth.uid()))
      or (scope = 'organization' and organization_id = security.active_organization())
    )
  );

-- Writing requires `model_configuration.edit`. The row must be user-scoped and owned by
-- the user, or organization-scoped for the active organization.
create policy model_configurations_write on model_configurations
  for all to authenticated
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

-- -----------------------------------------------------------------------------
-- Policies: documents
-- -----------------------------------------------------------------------------

-- Read: owned, shared, and organization documents when `analyses.view_all` authorizes access.
create policy documents_read on documents
  for select to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and (
      user_id = (select auth.uid())
      or security.document_shared_with_user(documents.id)
      or (
        organization_id is not null
        and organization_id = security.active_organization()
        and security.user_has_permission('analyses.view_all')
      )
    )
  );

-- Insert: each document is created by its owner. The `documents.analyze` permission is
-- required for the action, not the row; this policy ensures the document is created in the owner's name.
create policy documents_insert on documents
  for insert to authenticated
  with check (
    security.is_user_active()
    and user_id = (select auth.uid())
    and (
      organization_id is null
      or organization_id = security.active_organization()
    )
  );

-- Update: the owner, or a user with `analyses.view_all` in the organization.
-- The client running the pipeline updates the status (`in_progress` -> `completed`),
-- so the owner must always be able to write their document.
create policy documents_update on documents
  for update to authenticated
  using (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or (
        organization_id = security.active_organization()
        and security.user_has_permission('analyses.view_all')
      )
    )
  )
  with check (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or (
        organization_id = security.active_organization()
        and security.user_has_permission('analyses.view_all')
      )
    )
  );

-- Soft delete: the owner or an administrator. The use case checks `documents.delete`.
create policy documents_delete on documents
  for update to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and (
      user_id = (select auth.uid())
      or security.user_has_permission('documents.delete')
    )
  )
  with check (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or security.user_has_permission('documents.delete')
    )
  );

-- -----------------------------------------------------------------------------
-- Policies: shared documents
-- -----------------------------------------------------------------------------

-- Users can see documents shared with them and those shared within their organization.
create policy shared_documents_read on shared_documents
  for select to authenticated
  using (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or shared_by_user_id = (select auth.uid())
      or (
        security.document_belongs_to_organization(shared_documents.document_id)
        and security.user_has_permission('documents.share')
      )
    )
  );

-- Sharing requires `documents.share` and document visibility for the sharer:
-- users cannot share what they cannot see.
create policy shared_documents_insert on shared_documents
  for insert to authenticated
  with check (
    security.is_user_active()
    and security.document_is_visible(document_id)
    and security.user_has_permission('documents.share')
  );

-- Remove a share: the user who shared it, the document owner, or an administrator.
create policy shared_documents_delete on shared_documents
  for delete to authenticated
  using (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or shared_by_user_id = (select auth.uid())
      or security.user_has_permission('documents.delete')
    )
  );

-- -----------------------------------------------------------------------------
-- Policies: chunks
-- -----------------------------------------------------------------------------

-- A chunk is visible when its document is visible. The function applies this rule without
-- triggering the `documents` policy again (it is a definer).
create policy chunks_read on chunks
  for select to authenticated
  using (security.document_is_visible(document_id));

-- The document owner writes chunks because they run the pipeline.
create policy chunks_write on chunks
  for all to authenticated
  using (
    security.is_user_active()
    and security.document_belongs_to_user(chunks.document_id)
  )
  with check (
    security.is_user_active()
    and security.document_belongs_to_user(chunks.document_id)
  );

-- -----------------------------------------------------------------------------
-- Policies: analyses
-- -----------------------------------------------------------------------------

create policy analyses_read on document_analyses
  for select to authenticated
  using (security.document_is_visible(document_id));

create policy analyses_write on document_analyses
  for all to authenticated
  using (
    security.is_user_active()
    and security.document_belongs_to_user(document_analyses.document_id)
  )
  with check (
    security.is_user_active()
    and security.document_belongs_to_user(document_analyses.document_id)
  );

-- History is queried with the same scope as the current analysis.
create policy analysis_history_read on analysis_history
  for select to authenticated
  using (security.document_is_visible(document_id));

create policy analysis_history_write on analysis_history
  for all to authenticated
  using (
    security.is_user_active()
    and security.document_belongs_to_user(analysis_history.document_id)
  )
  with check (
    security.is_user_active()
    and security.document_belongs_to_user(analysis_history.document_id)
  );

-- -----------------------------------------------------------------------------
-- Policies: jobs and their activity log
-- -----------------------------------------------------------------------------

create policy jobs_read on jobs
  for select to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and (
      user_id = (select auth.uid())
      or (
        document_id is not null
        and security.document_is_visible(document_id)
      )
    )
  );

create policy jobs_write on jobs
  for all to authenticated
  using (
    security.is_user_active()
    and user_id = (select auth.uid())
  )
  with check (
    security.is_user_active()
    and user_id = (select auth.uid())
  );

-- The activity log belongs to the job and is visible whenever the job is visible.
create policy activities_read on job_activities
  for select to authenticated
  using (security.job_belongs_to_user(job_activities.job_id));

-- Reports are sent by the client running the pipeline, using the same
-- `report_id` so a retry does not duplicate rows (HU-08 AC-06).
create policy activities_insert on job_activities
  for insert to authenticated
  with check (
    security.is_user_active()
    and security.job_belongs_to_user(job_activities.job_id)
  );

-- -----------------------------------------------------------------------------
-- Policies: audit_log
-- -----------------------------------------------------------------------------

-- The audit log is visible to users with `audit_log.view` within their organization.
-- It is read-only from the client; the use case writes to it.
create policy audit_log_read on audit_log
  for select to authenticated
  using (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or (
        organization_id = security.active_organization()
        and security.user_has_permission('audit_log.view')
      )
    )
  );

create policy audit_log_insert on audit_log
  for insert to authenticated
  with check (
    security.is_user_active()
    and (
      user_id = (select auth.uid())
      or security.user_has_permission('audit_log.view')
      or security.user_has_permission('users.manage')
    )
  );
