-- =============================================================================
-- 015 — Effective permissions and role catalog management
--
-- WHAT THIS SOLVES
--
-- 1. The function that returns the user's **set** of permissions.
-- 2. The functions that write to the **role catalog**.
-- 3. Organization-level isolation for `profiles`.
--
-- -----------------------------------------------------------------------------
-- WHY 015 AND NOT 014
--
-- This migration is numbered 015 because **014 already exists**: `014_protege_las
-- _columnas_de_poder.sql` (the trigger preventing users from changing their role, status,
-- or organization) is in the repository and already applied to the database. Two files
-- with the same version number cannot both be applied: the Supabase CLI treats them as one version.
--
-- -----------------------------------------------------------------------------
-- 1. EFFECTIVE PERMISSIONS: `public.my_permissions()`
--
-- The function **already exists** (migration 010, `010_rpc_functions_in_public.sql`)
-- and returns exactly what is needed: the user's set of permissions, not a yes/no result.
-- It is **reused**, not rewritten.
--
--     select coalesce(array_agg(distinct rp.permission), '{}')
--       from organization_members m
--       join role_permissions rp on rp.role = m.role
--       join profiles p on p.id = m.user_id
--      where m.user_id = auth.uid()
--        and m.organization_id = security.active_organization()
--        and p.active
--        and p.deleted_at is null;
--
-- The three filters match those used by `security.user_has_permission()`:
-- membership in the active organization, and a user who is active and not deleted.
-- Therefore, an empty set and a denied permission have the same result:
-- **deny by default** (CA-02).
--
-- `auth.uid()` comes from the request token: the role always comes from
-- `organization_members`, never from the request body or a header
-- (CA-06).
--
-- -----------------------------------------------------------------------------
-- 2. CATALOG MANAGEMENT
--
-- `roles` and `role_permissions` have **no write policy**: the only write path is these
-- three functions. They are `security definer` with `set row_security = off`, so they
-- **check permissions in their own bodies**. The real protection is the function body, not the ACL.
--
-- These are functions rather than three requests because the role and its matrix are
-- written **together or not at all**: one operation, one transaction (ADR-04,
-- `SKILL.md` 6.1).
--
-- System roles (`is_system = true`) cannot be modified: neither these functions nor
-- the use case modify them (CA-09, SP-05, SP-06). Change them through a migration, not a click.
--
-- The backend maps these error codes to responses:
--
--     P0400  role already exists                  -> 409
--     P0401  system role                          -> 422
--     P0402  matrix references a missing permission -> 400
--     P0403  actor lacks permission               -> 403
--     P0404  role not found                       -> 404
--     P0405  role is in use                       -> 409
--
-- -----------------------------------------------------------------------------
-- 3. `profiles` ISOLATION
--
-- `profiles_read` (migration 002) gave anyone with `users.manage` access to the profile
-- of **any** user: the policy's second branch did not check the organization. An
-- administrator in organization A could read (and write) a user's profile in organization B.
--
-- Isolation is resolved through `organization_members`, not `profiles.organization_id`
-- (ADR-33): the fix checks **the membership** of the user being read, not the profile column.
--
-- The helper lives in `security` and reads with `row_security = off`, like the others:
-- directly querying `organization_members` in the policy would trigger its own policy (ADR-35).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Helper function: the profile belongs to the actor's active organization
-- -----------------------------------------------------------------------------

create or replace function security.profile_belongs_to_organization(p_user uuid)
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
    where m.user_id = p_user
      and m.organization_id = security.active_organization()
  );
$$;

comment on function security.profile_belongs_to_organization(uuid) is
  'True when the specified user is a member of the actor’s active organization.';

revoke execute on function security.profile_belongs_to_organization(uuid) from public;
revoke execute on function security.profile_belongs_to_organization(uuid) from anon;
grant execute on function security.profile_belongs_to_organization(uuid) to authenticated;

-- -----------------------------------------------------------------------------
-- The `profiles` read policy with organization-level isolation
-- -----------------------------------------------------------------------------
--
-- Postgres has **no** `create or replace policy`: the policy must be dropped and
-- recreated. Therefore, `drop policy if exists` comes first.
--
-- **Only read access changes.** The write policy (`profiles_update`) remains as is:
-- changing a user's organization is HU-03 behavior (role and membership assignment), and
-- HU-01 tests already depend on it. The remaining gap is that an administrator can write a profile
-- in another organization—is reported for HU-03 to decide, not hidden.

drop policy if exists profiles_read on profiles;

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
      and security.profile_belongs_to_organization(id)
    )
  );

-- -----------------------------------------------------------------------------
-- Role catalog management
-- -----------------------------------------------------------------------------

-- Create a role and add it to the matrix. All or nothing.
create or replace function public.create_role(
  p_key        text,
  p_name       text,
  p_description text,
  p_permissions     text[]
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  -- 1. Check the permission here: the function runs with its creator's privileges,
  --    and RLS does not apply to it.
  if not security.user_has_permission('users.manage') then
    raise exception 'Permission to manage the role catalog is required'
      using errcode = 'P0403';
  end if;

  -- 2. The key is unique.
  if exists (select 1 from public.roles r where r.key = p_key) then
    raise exception 'Role already exists' using errcode = 'P0400';
  end if;

  -- 3. The matrix can reference only existing permissions.
  if exists (
    select 1
    from unnest(coalesce(p_permissions, '{}'::text[])) k
    where not exists (select 1 from public.permissions p where p.key = k)
  ) then
    raise exception 'Permission matrix references a missing permission'
      using errcode = 'P0402';
  end if;

  -- 4. Write the role and its matrix in the same operation.
  insert into public.roles (key, name, description, is_system)
  values (p_key, p_name, p_description, false);

  insert into public.role_permissions (role, permission)
  select p_key, k
  from unnest(coalesce(p_permissions, '{}'::text[])) k
  on conflict do nothing;
end;
$$;

-- Replace a role's name and matrix. All or nothing.
create or replace function public.update_role(
  p_key        text,
  p_name       text,
  p_description text,
  p_permissions     text[]
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  if not security.user_has_permission('users.manage') then
    raise exception 'Permission to manage the role catalog is required'
      using errcode = 'P0403';
  end if;

  if not exists (select 1 from public.roles r where r.key = p_key) then
    raise exception 'Role not found' using errcode = 'P0404';
  end if;

  -- System roles cannot be changed here; use a migration.
  if exists (select 1 from public.roles r where r.key = p_key and r.is_system) then
    raise exception 'System role cannot be modified'
      using errcode = 'P0401';
  end if;

  if p_permissions is not null and exists (
    select 1
    from unnest(p_permissions) k
    where not exists (select 1 from public.permissions p where p.key = k)
  ) then
    raise exception 'Permission matrix references a missing permission'
      using errcode = 'P0402';
  end if;

  update public.roles
     set name = coalesce(p_name, name),
         description = coalesce(p_description, description)
   where key = p_key;

  -- Replace the matrix; do not merge it. `NULL` means "leave it unchanged".
  if p_permissions is not null then
    delete from public.role_permissions where role = p_key;

    insert into public.role_permissions (role, permission)
    select p_key, k
    from unnest(p_permissions) k
    on conflict do nothing;
  end if;
end;
$$;

-- Delete a role and its matrix.
create or replace function public.delete_role(p_key text)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  if not security.user_has_permission('users.manage') then
    raise exception 'Permission to manage the role catalog is required'
      using errcode = 'P0403';
  end if;

  if not exists (select 1 from public.roles r where r.key = p_key) then
    raise exception 'Role not found' using errcode = 'P0404';
  end if;

  if exists (select 1 from public.roles r where r.key = p_key and r.is_system) then
    raise exception 'System role cannot be deleted'
      using errcode = 'P0401';
  end if;

  -- A role in use cannot be deleted: `profiles.role` and `organization_members.role`
  -- reference it.
  if exists (select 1 from public.organization_members m where m.role = p_key)
     or exists (select 1 from public.profiles p where p.role = p_key) then
    raise exception 'Role is in use' using errcode = 'P0405';
  end if;

  -- The cascade deletes the matrix.
  delete from public.roles where key = p_key;
end;
$$;

-- ACL for all three functions: `anon` cannot execute them, but `authenticated` can.
-- Order matters: revoke from `public` (inherited by all roles) before granting to `authenticated`.

revoke execute on function public.create_role(text, text, text, text[]) from public;
revoke execute on function public.create_role(text, text, text, text[]) from anon;
grant  execute on function public.create_role(text, text, text, text[]) to authenticated;

revoke execute on function public.update_role(text, text, text, text[]) from public;
revoke execute on function public.update_role(text, text, text, text[]) from anon;
grant  execute on function public.update_role(text, text, text, text[]) to authenticated;

revoke execute on function public.delete_role(text) from public;
revoke execute on function public.delete_role(text) from anon;
grant  execute on function public.delete_role(text) to authenticated;

comment on function public.create_role(text, text, text, text[]) is
  'Creates a catalog role and its permission matrix. Requires `users.manage`.';

comment on function public.update_role(text, text, text, text[]) is
  'Replaces a role name and its permission matrix. Requires `users.manage`.';

comment on function public.delete_role(text) is
  'Deletes a catalog role and its permission matrix. Requires `users.manage`.';
