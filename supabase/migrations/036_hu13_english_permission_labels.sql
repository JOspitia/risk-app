-- Role and permission names are displayed in the application.
-- Keep machine-readable keys stable; translate only display text.
update public.roles as role
   set name = translated.name,
       description = translated.description
  from (
    values
      ('admin', 'Administrator', 'Full control of the organization: users, permissions, templates, and documents.'),
      ('analyst', 'Analyst', 'Analyzes owned and shared documents. This is the default role.'),
      ('auditor', 'Auditor', 'Read-only access to documents, analyses, and the audit log.')
  ) as translated(key, name, description)
 where role.key = translated.key
   and role.is_system;

update public.permissions as permission
   set name = translated.name,
       description = translated.description
  from (
    values
      ('documents.view', 'View documents and results', 'View visible documents and their details.'),
      ('documents.analyze', 'Analyze documents', 'Start a document analysis and save its results.'),
      ('documents.delete', 'Delete documents', 'Soft-delete a document and remove its stored file.'),
      ('documents.share', 'Share documents', 'Share a document with another organization member.'),
      ('files.download', 'Download original files', 'Get a short-lived signed URL for an archived PDF.'),
      ('files.delete', 'Delete stored files', 'Remove an object from private storage.'),
      ('analyses.view_all', 'View other users’ analyses', 'View documents and analyses belonging to other organization members.'),
      ('templates.view', 'View extraction templates', 'View available extraction templates.'),
      ('templates.edit', 'Manage extraction templates', 'Create, version, and activate extraction templates.'),
      ('model_configuration.view', 'View engine settings', 'View the AI engine configuration.'),
      ('model_configuration.edit', 'Edit engine settings', 'Change the model, chunking, and temperature settings.'),
      ('users.manage', 'Manage users', 'Create accounts, deactivate users, and change user roles.'),
      ('organization.manage', 'Manage organization', 'Change team roles and memberships.'),
      ('audit_log.view', 'View the audit log', 'View the record of system operations.'),
      ('risks.manage', 'Manage vulnerabilities', 'Assign owners and manage the lifecycle of visible vulnerabilities.')
  ) as translated(key, name, description)
 where permission.key = translated.key;
