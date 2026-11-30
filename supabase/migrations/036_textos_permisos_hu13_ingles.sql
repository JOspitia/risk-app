-- Role and permission names are displayed in the application.
-- Keep machine-readable keys stable; translate only display text.
update public.roles as role
   set nombre = translated.nombre,
       descripcion = translated.descripcion
  from (
    values
      ('admin', 'Administrator', 'Full control of the organization: users, permissions, templates, and documents.'),
      ('analista', 'Analyst', 'Analyzes owned and shared documents. This is the default role.'),
      ('auditor', 'Auditor', 'Read-only access to documents, analyses, and the audit log.')
  ) as translated(clave, nombre, descripcion)
 where role.clave = translated.clave
   and role.is_system;

update public.permisos as permission
   set nombre = translated.nombre,
       descripcion = translated.descripcion
  from (
    values
      ('documentos.ver', 'View documents and results', 'View visible documents and their details.'),
      ('documentos.analizar', 'Analyze documents', 'Start a document analysis and save its results.'),
      ('documentos.borrar', 'Delete documents', 'Soft-delete a document and remove its stored file.'),
      ('documentos.compartir', 'Share documents', 'Share a document with another organization member.'),
      ('archivos.descargar', 'Download original files', 'Get a short-lived signed URL for an archived PDF.'),
      ('archivos.eliminar', 'Delete stored files', 'Remove an object from private storage.'),
      ('analisis.ver_todos', 'View other users’ analyses', 'View documents and analyses belonging to other organization members.'),
      ('plantillas.ver', 'View extraction templates', 'View available extraction templates.'),
      ('plantillas.editar', 'Manage extraction templates', 'Create, version, and activate extraction templates.'),
      ('configuracion.ver', 'View engine settings', 'View the AI engine configuration.'),
      ('configuracion.editar', 'Edit engine settings', 'Change the model, chunking, and temperature settings.'),
      ('usuarios.gestionar', 'Manage users', 'Create accounts, deactivate users, and change user roles.'),
      ('organizacion.gestionar', 'Manage organization', 'Change team roles and memberships.'),
      ('auditoria.ver', 'View the audit log', 'View the record of system operations.'),
      ('riesgos.editar', 'Manage vulnerabilities', 'Assign owners and manage the lifecycle of visible vulnerabilities.')
  ) as translated(clave, nombre, descripcion)
 where permission.clave = translated.clave;
