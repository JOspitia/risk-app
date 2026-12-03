-- =============================================================================
-- 003 — Roles, permissions, and matrix
--
-- The matrix lives in DATA, not code (ARCHITECTURE.md section 5.5). Adding a
-- permission is an `insert`, not a deployment.
--
-- Permission catalog: `[PROPUESTO]` (ARCHITECTURE.md section 5.5).
-- Role matrix: `[DECIDIDO]` (ARCHITECTURE.md section 5.5, HU-02 section 3).
--
-- This file is idempotent: it can be reapplied without duplicating rows.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Roles
-- -----------------------------------------------------------------------------

insert into roles (key, name, description, is_system)
values
  ('admin',    'Administrator', 'Full control of the organization: users, permissions, templates, and documents.', true),
  ('analyst', 'Analyst',      'Analyzes owned and shared documents. This is the default role.', true),
  ('auditor',  'Auditor',       'Read-only access to documents, analyses, and the audit log.', true)
on conflict (key) do update
  set name      = excluded.name,
      description = excluded.description,
      is_system   = excluded.is_system;

-- -----------------------------------------------------------------------------
-- Permission catalog
-- -----------------------------------------------------------------------------

insert into permissions (key, name, description)
values
  ('documents.view',       'View documents and results',   'View visible documents and their details.'),
  ('documents.analyze',  'Analyze documents',                    'Start a document analysis and save its results.'),
  ('documents.delete',    'Delete documents',                'Soft-delete a document and remove its stored file.'),
  ('documents.share', 'Share documents',               'Share a document with another organization member.'),
  ('files.download',   'Download original files',      'Get a short-lived signed URL for an archived PDF.'),
  ('files.delete',    'Delete stored files', 'Remove an object from private storage.'),
  ('analyses.view_all',   'View other users’ analyses',      'View documents and analyses belonging to other organization members.'),
  ('templates.view',       'View extraction templates',        'View available extraction templates.'),
  ('templates.edit',    'Manage extraction templates',    'Create, version, and activate extraction templates.'),
  ('model_configuration.view',    'View engine settings',      'View the AI engine configuration.'),
  ('model_configuration.edit', 'Edit engine settings',   'Change the model, chunking, and temperature settings.'),
  ('users.manage',   'Manage users',                  'Create accounts, deactivate users, and change user roles.'),
  ('organization.manage','Manage organization',          'Change team roles and memberships.'),
  ('audit_log.view',        'View the audit log',        'View the record of system operations.')
on conflict (key) do update
  set name      = excluded.name,
      description = excluded.description;

-- -----------------------------------------------------------------------------
-- Role -> permissions matrix
--
-- The general rule is "users see what the permission authorizes" (ARCHITECTURE.md 5.5).
-- The `analyst` DOES receive `analyses.view_all` and `files.download`: migration
-- `039_analyst_organization_read_permission.sql` grants them, so an analyst can view and
-- download the whole portfolio of its organization. RLS still limits the rows to that
-- organization. The grants below keep this file the base matrix; the analyst's
-- organization-wide read access comes from migration 039.
-- -----------------------------------------------------------------------------

insert into role_permissions (role, permission)
select 'admin', key
from permissions
on conflict (role, permission) do nothing;

insert into role_permissions (role, permission)
values
  ('analyst', 'documents.view'),
  ('analyst', 'documents.analyze'),
  ('analyst', 'documents.delete'),
  ('analyst', 'documents.share'),
  ('analyst', 'files.download'),
  ('analyst', 'files.delete'),
  ('analyst', 'templates.view'),
  ('analyst', 'model_configuration.view'),
  ('analyst', 'model_configuration.edit')
on conflict (role, permission) do nothing;

insert into role_permissions (role, permission)
values
  ('auditor', 'documents.view'),
  ('auditor', 'files.download'),
  ('auditor', 'analyses.view_all'),
  ('auditor', 'templates.view'),
  ('auditor', 'model_configuration.view'),
  ('auditor', 'audit_log.view')
on conflict (role, permission) do nothing;
