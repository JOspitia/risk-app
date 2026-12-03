-- =============================================================================
-- 016 — AI engine configuration
--
-- WHAT THIS SOLVES
--
-- 1. **Partial unique indexes** by scope: one configuration per user and one per
--    organization (HU-04, section 6).
-- 2. **Write policies** for `model_configurations`. Migration 007 required
--    `model_configuration.edit` for both, while the insert policy required **nothing**
--    for organization scope: anyone could insert team policy. The permission now governs
--    **team policy**, while personal preferences belong to each user (SP-01, HU-04 assumption 7).
-- 3. The two RPC functions that write configuration: inserting and updating the same
--    row must be **one atomic operation**, because the unique index guarantees no user has
--    duplicate personal configurations (`SKILL.md` 6.1).
-- 4. Value constraints already required by the domain: the database rejects values the
--    backend would not store.
--
-- -----------------------------------------------------------------------------
-- WHY 016 AND NOT 015
--
-- 015 is already applied to the database. This migration is **additive** and does not
-- edit any earlier migration (`SKILL.md` 12.2).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. PARTIAL UNIQUE INDEXES
-- -----------------------------------------------------------------------------
--
-- One partial unique index per scope. The organization row has a null `user_id`, and
-- the personal row has a null `organization_id`; an index over both columns would not
-- distinguish the scopes.
--
-- `deleted_at` is **not** part of the predicate: personal configuration is hard-deleted
-- by `delete_model_configuration`, and a soft-deleted row would occupy the unique index
-- and prevent the user from saving again.

create unique index if not exists model_configurations_user_unique
  on public.model_configurations (user_id)
  where scope = 'user';

create unique index if not exists model_configurations_organization_unique
  on public.model_configurations (organization_id)
  where scope = 'organization';

-- -----------------------------------------------------------------------------
-- 2. WRITE POLICIES
-- -----------------------------------------------------------------------------
--
-- Rule: **personal scope belongs to each user, and organization scope requires
-- `model_configuration.edit`**. The permission determines the scope, not the request body (CE-04).

drop policy if exists model_configurations_insert on model_configurations;

create policy model_configurations_insert on model_configurations
  for insert to authenticated
  with check (
    security.is_user_active()
    and (
      (scope = 'user' and user_id = (select auth.uid()))
      or (
        scope = 'organization'
        and organization_id = security.active_organization()
        and security.user_has_permission('model_configuration.edit')
      )
    )
  );

drop policy if exists model_configurations_update on model_configurations;

create policy model_configurations_update on model_configurations
  for update to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and (
      (scope = 'user' and user_id = (select auth.uid()))
      or (
        scope = 'organization'
        and organization_id = security.active_organization()
        and security.user_has_permission('model_configuration.edit')
      )
    )
  )
  with check (
    security.is_user_active()
    and (
      (scope = 'user' and user_id = (select auth.uid()))
      or (
        scope = 'organization'
        and organization_id = security.active_organization()
        and security.user_has_permission('model_configuration.edit')
      )
    )
  );

drop policy if exists model_configurations_delete on model_configurations;

create policy model_configurations_delete on model_configurations
  for delete to authenticated
  using (
    security.is_user_active()
    and deleted_at is null
    and (
      (scope = 'user' and user_id = (select auth.uid()))
      or (
        scope = 'organization'
        and organization_id = security.active_organization()
        and security.user_has_permission('model_configuration.edit')
      )
    )
  );

-- -----------------------------------------------------------------------------
-- 3. FUNCTIONS THAT WRITE CONFIGURATION
-- -----------------------------------------------------------------------------
--
-- They are `security definer` with `set row_security = off`, so **RLS does not apply**:
-- they check the permission and scope in their own bodies. The use-case check remains
-- (`SKILL.md` 9.1); this check prevents direct callers from bypassing it.
--
-- Error codes:
--
--     P0500  scope or row does not match -> 422
--     P0501  missing permission or not owned by actor -> 403
--
-- `on conflict` targets the **partial unique index**, so a second write **updates**
-- the first instead of creating a new row.

create or replace function public.save_model_configuration(
  p_user_id             uuid,
  p_organization_id        uuid,
  p_scope                 text,
  p_model                 text,
  p_execution_mode         text,
  p_chunk_size_pages   int,
  p_overlap_pages        int,
  p_context_window       int,
  p_temperature            numeric
)
returns void
language plpgsql
security definer
set search_path = 'public'
set row_security = 'off'
as $$
begin
  if p_scope = 'user' then
    -- 1. Personal configuration belongs to **the actor**. The client does not choose
    --    the `user_id` in the request body (CE-05).
    if p_user_id is distinct from (select auth.uid()) then
      raise exception 'Personal configuration belongs to the actor'
        using errcode = 'P0501';
    end if;
    if p_organization_id is not null then
      raise exception 'Personal configuration does not belong to the organization'
        using errcode = 'P0500';
    end if;

    insert into public.model_configurations (
      user_id, organization_id, scope, model, execution_mode,
      chunk_size_pages, overlap_pages, context_window, temperature
    ) values (
      p_user_id, null, 'user', p_model, p_execution_mode,
      p_chunk_size_pages, p_overlap_pages, p_context_window, p_temperature
    )
    on conflict (user_id) where scope = 'user'
    do update set
      model = excluded.model,
      execution_mode = excluded.execution_mode,
      chunk_size_pages = excluded.chunk_size_pages,
      overlap_pages = excluded.overlap_pages,
      context_window = excluded.context_window,
      temperature = excluded.temperature,
      updated_at = now(),
      deleted_at = null;
    return;
  end if;

  if p_scope = 'organization' then
    -- 2. Team policy requires the permission and must target the actor's **active**
    --    organization; other organizations cannot be changed (SP-01, SP-09).
    if not security.user_has_permission('model_configuration.edit') then
      raise exception 'Permission to edit organization configuration is required'
        using errcode = 'P0501';
    end if;
    if p_organization_id is distinct from security.active_organization() then
      raise exception 'Organization is not the actor active organization'
        using errcode = 'P0501';
    end if;
    if p_user_id is not null then
      raise exception 'Organization configuration must not belong to a user'
        using errcode = 'P0500';
    end if;

    insert into public.model_configurations (
      user_id, organization_id, scope, model, execution_mode,
      chunk_size_pages, overlap_pages, context_window, temperature
    ) values (
      null, p_organization_id, 'organization', p_model, p_execution_mode,
      p_chunk_size_pages, p_overlap_pages, p_context_window, p_temperature
    )
    on conflict (organization_id) where scope = 'organization'
    do update set
      model = excluded.model,
      execution_mode = excluded.execution_mode,
      chunk_size_pages = excluded.chunk_size_pages,
      overlap_pages = excluded.overlap_pages,
      context_window = excluded.context_window,
      temperature = excluded.temperature,
      updated_at = now(),
      deleted_at = null;
    return;
  end if;

  raise exception 'Invalid configuration scope'
    using errcode = 'P0500';
end;
$$;

comment on function public.save_model_configuration(
  uuid, uuid, text, text, text, int, int, int, numeric
) is
  'Saves engine configuration for a scope. One row per scope: subsequent writes update the existing row.';

-- Personal configuration is **hard-deleted**: deletion is explicit (EC-06), and the
-- unique index must be available for the next write.

create or replace function public.delete_model_configuration()
returns void
language plpgsql
security definer
set search_path = 'public'
set row_security = 'off'
as $$
begin
  delete from public.model_configurations
  where user_id = (select auth.uid())
    and scope = 'user';
end;
$$;

comment on function public.delete_model_configuration() is
  'Deletes the actor’s personal configuration. The organization configuration applies again.';

-- ACL for both functions: `anon` cannot execute them, but `authenticated` can. Order
-- matters: revoke from `public` (inherited by all roles) before granting to `authenticated`.

revoke execute on function public.save_model_configuration(
  uuid, uuid, text, text, text, int, int, int, numeric
) from public;
revoke execute on function public.save_model_configuration(
  uuid, uuid, text, text, text, int, int, int, numeric
) from anon;
grant execute on function public.save_model_configuration(
  uuid, uuid, text, text, text, int, int, int, numeric
) to authenticated;

revoke execute on function public.delete_model_configuration() from public;
revoke execute on function public.delete_model_configuration() from anon;
grant execute on function public.delete_model_configuration() to authenticated;

-- -----------------------------------------------------------------------------
-- 4. VALUE CONSTRAINTS
-- -----------------------------------------------------------------------------
--
-- The database rejects values the backend would not store. The model-dependent rule
-- (the context window cannot exceed the model's limit) cannot be checked in SQL: the
-- catalog lives in code, where the domain validates it (SP-06).

alter table public.model_configurations
  drop constraint if exists model_configurations_temperature_range;

alter table public.model_configurations
  add constraint model_configurations_temperature_range
  check (temperature >= 0 and temperature <= 1);

alter table public.model_configurations
  drop constraint if exists model_configurations_overlap_range;

alter table public.model_configurations
  add constraint model_configurations_overlap_range
  check (overlap_pages >= 0 and overlap_pages < chunk_size_pages);

alter table public.model_configurations
  drop constraint if exists model_configurations_chunk_range;

alter table public.model_configurations
  add constraint model_configurations_chunk_range
  check (chunk_size_pages >= 1);

alter table public.model_configurations
  drop constraint if exists model_configurations_context_window_range;

alter table public.model_configurations
  add constraint model_configurations_context_window_range
  check (context_window >= 2048);
