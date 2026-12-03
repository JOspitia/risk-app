-- 014 - Users cannot change their role, status, or organization
-- 014 - A user cannot change their role, status, or organization
--
-- PROBLEM
--
-- The `profiles_update` policy (002_row_level_security.sql) checks **who** is writing,
-- not **what** they are writing:
--
--   with check (
--     id = (select auth.uid())
--     or (security.is_user_active() and security.user_has_permission('users.manage'))
--   );
--
-- The first branch says "it is their own row," not "they can change anything in
-- their own row." Under that policy, an authenticated user could:
--
--   update profiles set role = 'admin' where id = auth.uid();
--
-- and because permissions are resolved from `profiles.role` (the `roles` and
-- `role_permissions`), this was a **trivial privilege escalation**: anyone could
-- promote themselves to administrator. The same applied to `active` and
-- `organization_id`.
--
-- The comment in migration 002 claimed that the policy already prevented changing
-- the role and status; it did not, because nothing enforced it. RLS policy
-- `WITH CHECK` validates the **new** row, not the
-- columns that changed.
--
-- WHAT THIS SOLVES
--
-- A BEFORE UPDATE trigger compares the old and new rows and rejects changes to
-- privilege-granting columns, **except** for users with the
-- `users.manage` permission: user administration (HU-03) needs to
-- change another user's role or status.
--
-- The trigger runs as `SECURITY DEFINER` with a fixed `search_path` so it can
-- read the actor's permissions without triggering RLS recursion.
--
-- Without an authenticated user there is no user to protect: this is the service key (used by
-- bootstrap and the administration adapter) or postgres itself. Both
-- start with all permissions.

create or replace function public.protect_privileged_columns()
returns trigger
language plpgsql
security definer
set search_path = public, security
as $$
declare
  puede_gestionar boolean;
begin
  if (select auth.uid()) is null then
    return new;
  end if;

  if new.role is distinct from old.role
     or new.active is distinct from old.active
     or new.organization_id is distinct from old.organization_id
     or new.id is distinct from old.id then

    puede_gestionar := security.is_user_active()
      and security.user_has_permission('users.manage');

    if not coalesce(puede_gestionar, false) then
      raise exception 'A user cannot change their role, status, or organization'
        using errcode = '42501';
    end if;
  end if;

  return new;
end;
$$;

-- The trigger runs with the writer's role, so it must be able to
-- execute it as the writer, and no one else.
revoke all on function public.protect_privileged_columns() from public;
grant execute on function public.protect_privileged_columns() to authenticated, service_role;

drop trigger if exists profiles_cannot_change_role on public.profiles;

create trigger profiles_cannot_change_role
before update on public.profiles
for each row
execute function public.protect_privileged_columns();
