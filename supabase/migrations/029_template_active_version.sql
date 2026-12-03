-- 029 - Versioned templates: one active version and atomic editing
-- 029 - Versioned templates: one active version and atomic editing
--
-- HU-11 (T1 and T4). Editing an extraction template does **not modify it**:
-- it creates a new version and leaves the previous one intact (ADR-34, ADR-50).
-- These are two dependent writes—deactivate the active version and insert the
-- new one—and if insertion fails, the template has no active version and
-- analysis starts failing with 422.
--
-- The backend does not open TCP transactions (`SKILL.md` 6.1), so atomicity
-- lives in the function: the two RPCs in this file perform both writes **together**.
--
-- The uniqueness of the active version cannot be left to application code:
-- two administrators editing simultaneously could leave two active versions
-- (SP-10). The partial unique index below guarantees this.
--
-- The number is intentionally **029**, not 028: the HU-10 branch already uses
-- 027, and the Supabase CLI tracks migrations by numeric prefix, so a second
-- migration with the same number would be silently skipped.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. One active version per template
--
-- A template is identified by **(organization, name)**: version is a column
-- in the same table, so `name` groups the versions (ADR-50).
--
-- `coalesce` on `organization_id` is not cosmetic: in Postgres `NULL` is not
-- equal to `NULL`, so without it two **system** templates with the same name
-- could be active at once. The `name` expression covers a null name.
--
-- The index is partial (`where active and deleted_at is null`): old versions
-- remain in the table with `active = false` and do not interfere.
-- -----------------------------------------------------------------------------
create unique index if not exists extraction_templates_active_version_unique
  on extraction_templates (
    coalesce(organization_id, '00000000-0000-0000-0000-000000000000'::uuid),
    coalesce(name, '')
  )
  where active
    and deleted_at is null;

-- -----------------------------------------------------------------------------
-- 2. Edit a template: deactivate the active version and insert the new one
--
-- It is `security definer` because it writes to `extraction_templates`, which
-- the user cannot write directly. Therefore **the permission is checked here**,
-- not only in the router (ADR-30, `SKILL.md` 6.1).
--
-- The new version is `max(version) + 1` for the template: versions need not be
-- consecutive (EC-01), so the number comes from the maximum, not the active version.
--
-- `for update` locks the template row for the duration of the operation:
-- concurrent edits by two administrators are serialized, and the second
-- creates its version from the resulting state (SP-10).
-- -----------------------------------------------------------------------------
create or replace function public.edit_template(
  p_template_id uuid,
  p_schema       jsonb,
  p_instruction   text
)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_template     public.extraction_templates%rowtype;
  v_new_template         public.extraction_templates%rowtype;
  v_organization  uuid;
  v_version       integer;
begin
  -- Check the permission inside the function (ADR-30).
  if auth.uid() is null or not security.user_has_permission('templates.edit') then
    raise exception 'template_edit_permission_required' using errcode = '42501';
  end if;

  v_organization := security.active_organization();

  select * into v_template
    from public.extraction_templates
   where id = p_template_id
     and deleted_at is null
   for update;
  if not found then
    raise exception 'template_not_found' using errcode = 'P0002';
  end if;

  -- System templates cannot be edited through the interface (SP-07).
  if v_template.organization_id is null then
    raise exception 'system_template_not_editable' using errcode = '42501';
  end if;

  -- The template must belong to the actor's organization (SP-06).
  if v_template.organization_id <> v_organization then
    raise exception 'template_not_found' using errcode = 'P0002';
  end if;

  -- The new version follows the maximum, not the active one: versions need
  -- not be consecutive (EC-01).
  select coalesce(max(version), 0) + 1 into v_version
    from public.extraction_templates
   where organization_id = v_template.organization_id
     and name = v_template.name
     and deleted_at is null;

  -- The previously active version is deactivated. The row is **not deleted**:
  -- analyses that used it still reference it (CA-07).
  update public.extraction_templates
     set active = false
   where organization_id = v_template.organization_id
     and name = v_template.name
     and active
     and deleted_at is null;

  insert into public.extraction_templates(
    organization_id, name, version, schema, instruction, active
  )
  values (
    v_template.organization_id, v_template.name, v_version,
    p_schema, p_instruction, true
  )
  returning * into v_new_template;

  return to_jsonb(v_new_template);
end;
$$;

revoke execute on function public.edit_template(uuid, jsonb, text) from public;
revoke execute on function public.edit_template(uuid, jsonb, text) from anon;
grant execute on function public.edit_template(uuid, jsonb, text) to authenticated;

comment on function public.edit_template(uuid, jsonb, text) is
  'Creates a new template version and deactivates the previously active one in a single transaction (HU-11, ADR-51). The previous version remains intact.';

-- -----------------------------------------------------------------------------
-- 3. Activate or deactivate a specific version
--
-- Activating deactivates the currently active version and activates the selected one.
-- Deactivating only changes the `active` value of that version.
--
-- **Deactivating the active version leaves the template with no active version**,
-- which is allowed (EC-06): analysis later fails with an explicit 422, not a
-- generic error. Existing analyses are untouched: they remain queryable and
-- show the version they used (CA-07).
-- -----------------------------------------------------------------------------
create or replace function public.activate_template_version(
  p_template_id uuid,
  p_version      integer,
  p_activate      boolean
)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_template public.extraction_templates%rowtype;
  v_version   public.extraction_templates%rowtype;
begin
  -- Check the permission inside the function (ADR-30).
  if auth.uid() is null or not security.user_has_permission('templates.edit') then
    raise exception 'template_edit_permission_required' using errcode = '42501';
  end if;

  select * into v_template
    from public.extraction_templates
   where id = p_template_id
     and deleted_at is null
   for update;
  if not found then
    raise exception 'template_not_found' using errcode = 'P0002';
  end if;

  -- System templates cannot be edited through the interface (SP-07).
  if v_template.organization_id is null then
    raise exception 'system_template_not_editable' using errcode = '42501';
  end if;

  -- The template must belong to the actor's organization (SP-06).
  if v_template.organization_id <> security.active_organization() then
    raise exception 'template_not_found' using errcode = 'P0002';
  end if;

  select * into v_version
    from public.extraction_templates
   where organization_id = v_template.organization_id
     and name = v_template.name
     and version = p_version
     and deleted_at is null
   for update;
  if not found then
    raise exception 'version_not_found' using errcode = 'P0002';
  end if;

  if p_activate then
    -- One active version per template: deactivate the current one and activate
    -- the selected version in the same transaction (SP-10).
    update public.extraction_templates
       set active = false
     where organization_id = v_template.organization_id
       and name = v_template.name
       and active
       and deleted_at is null;

    update public.extraction_templates
       set active = true
     where id = v_version.id
     returning * into v_version;
  else
    update public.extraction_templates
       set active = false
     where id = v_version.id
     returning * into v_version;
  end if;

  return to_jsonb(v_version);
end;
$$;

revoke execute on function public.activate_template_version(uuid, integer, boolean) from public;
revoke execute on function public.activate_template_version(uuid, integer, boolean) from anon;
grant execute on function public.activate_template_version(uuid, integer, boolean) to authenticated;

comment on function public.activate_template_version(uuid, integer, boolean) is
  'Activates or deactivates a template version in one transaction (HU-11, ADR-51). Deactivating the active version leaves the template without an active version: analysis fails with 422 until one is activated.';
