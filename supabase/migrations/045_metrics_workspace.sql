-- 045 - Interactive metrics workspace
--
-- The home of the platform is the attention inbox (ADR-79): four indicators
-- and the list of the items that need a decision. The indicators are the same
-- for everybody, so a lead with twelve services has to leave the home and
-- filter by hand to answer a question about their own scope.
--
-- The proposal in `docs/INTERACTIVE-METRICS-WORKSPACE.md` turns the indicator
-- block into a workspace: widgets with a metric, a dimension, a scope, a
-- period and a threshold, arranged by the user and kept per user. The default
-- layout is today's four indicators, and the attention list is never replaced.
--
-- Two things are needed:
--
-- 1. `public.risk_metrics` counts the findings of the caller's organization
--    over the requested metric, dimension, scope and period. The count
--    happens **in the database**: the API never receives the rows it counts,
--    and the answer is bounded to twenty buckets with the total and the flag
--    of a truncated answer. The rules of the metrics are the rules of
--    `app/domain/services/risk_rules.py`, translated: a finding is overdue
--    when its target date passed, an acceptance is current while it is not
--    expired, and a follow-up of the current month covers the month.
--
-- 2. `public.dashboard_layouts` keeps the layout of each user. The rows are
--    isolated by the row level security: a user reads and writes their own
--    layout, and an administrator reads the layouts of the organization. The
--    payload is validated by the API before it is persisted.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. The aggregate of the findings
-- -----------------------------------------------------------------------------

create or replace function public.risk_metrics(
  p_metric          text,
  p_dimension       text default 'none',
  p_scope           text default 'organization',
  p_period_days     integer default 0,
  p_threshold_days  integer default 0,
  p_service         text default null
)
returns jsonb
language plpgsql
stable
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_actor  jsonb;
  v_result jsonb;
begin
  if auth.uid() is null or not security.user_has_permission('documents.view') then
    raise exception 'risk_view_permission_required' using errcode = 'P0601';
  end if;

  if p_metric not in (
    'open', 'overdue', 'pending_follow_up', 'acceptance', 'closed', 'unassigned'
  ) then
    raise exception 'unknown_metric' using errcode = 'P22023';
  end if;

  if p_dimension not in (
    'none', 'status', 'service', 'service_version', 'assignee', 'age'
  ) then
    raise exception 'unknown_dimension' using errcode = 'P22023';
  end if;

  if p_scope not in ('organization', 'mine') then
    raise exception 'unknown_scope' using errcode = 'P22023';
  end if;

  -- The actor, for the scope "mine": the documents they own, and the
  -- findings assigned to them by name or by email.
  select jsonb_build_object(
           'name', btrim(concat_ws(' ', p.first_name, p.last_name)),
           'email', p.email
         )
    into v_actor
    from public.profiles p
   where p.id = auth.uid();

  with visible as (
    select r.id,
           r.status,
           r.assignee,
           r.target_date,
           r.decision,
           r.decision_at,
           r.created_at,
           d.service,
           d.service_version
      from public.risks r
      join public.documents d on d.id = r.document_id
     where d.organization_id = security.active_organization()
       and d.deleted_at is null
       and (
         p_period_days <= 0
         or r.created_at >= now() - make_interval(days => p_period_days)
       )
       and (p_service is null or d.service = p_service)
       and (
         p_scope <> 'mine'
         or d.user_id = auth.uid()
         or (v_actor ->> 'email') is not null and r.assignee = v_actor ->> 'email'
         or (v_actor ->> 'name') is not null and r.assignee = v_actor ->> 'name'
       )
  ), counted as (
    select v.*
      from visible v
     where case p_metric
             when 'open' then
               v.status <> 'closed'
             when 'closed' then
               v.status = 'closed'
             when 'acceptance' then
               v.status = 'accepted'
               and v.decision in ('acceptance', 'remediation')
               and coalesce(v.decision_at, v.target_date) >= current_date
             when 'overdue' then
               v.status <> 'closed'
               and v.target_date is not null
               and v.target_date < current_date - p_threshold_days
             when 'unassigned' then
               v.status <> 'closed'
               and nullif(btrim(v.assignee), '') is null
             when 'pending_follow_up' then
               v.status <> 'closed'
               and not (
                 v.status = 'accepted'
                 and v.decision in ('acceptance', 'remediation')
                 and coalesce(v.decision_at, v.target_date) >= current_date
               )
               and not exists (
                 select 1
                   from public.risk_history h
                  where h.risk_id = v.id
                    and h.type = 'followup'
                    and date_trunc('month', h.created_at)
                        = date_trunc('month', current_date)
               )
             else false
           end
  ), grouped as (
    select case
             when p_dimension = 'status' then
               v.status
             when p_dimension = 'service' then
               coalesce(nullif(btrim(v.service), ''), 'without service')
             when p_dimension = 'service_version' then
               coalesce(nullif(btrim(v.service_version), ''), 'without version')
             when p_dimension = 'assignee' then
               coalesce(nullif(btrim(v.assignee), ''), 'without owner')
             when p_dimension = 'age' then
               case
                 when v.created_at >= now() - interval '7 days' then '0-7 days'
                 when v.created_at >= now() - interval '30 days' then '8-30 days'
                 when v.created_at >= now() - interval '90 days' then '31-90 days'
                 else 'more than 90 days'
               end
             else
               'total'
           end as bucket,
           count(*) as amount
      from counted v
     group by 1
  ), limited as (
    select bucket, amount
      from grouped
     order by amount desc, bucket asc
     limit 20
  )
  select jsonb_build_object(
           'total', coalesce((select sum(amount) from grouped), 0),
           'truncated', (select count(*) from grouped) > 20,
           'buckets', coalesce(
             (
               select jsonb_agg(
                        jsonb_build_object('bucket', bucket, 'count', amount)
                        order by amount desc, bucket asc
                      )
                 from limited
             ),
             '[]'::jsonb
           )
         )
    into v_result;

  return v_result;
end;
$$;

revoke execute on function public.risk_metrics(text, text, text, integer, integer, text)
  from public;
revoke execute on function public.risk_metrics(text, text, text, integer, integer, text)
  from anon;
grant execute on function public.risk_metrics(text, text, text, integer, integer, text)
  to authenticated;

comment on function public.risk_metrics(text, text, text, integer, integer, text) is
  'Counts the findings of the caller organization by metric and dimension, bounded to twenty buckets (interactive metrics workspace).';

-- -----------------------------------------------------------------------------
-- 2. The layout of each user
-- -----------------------------------------------------------------------------

create table public.dashboard_layouts (
  id              uuid primary key default gen_random_uuid(),
  user_id         uuid not null references auth.users(id) on delete cascade,
  organization_id uuid not null references public.organizations(id) on delete cascade,
  name            text not null default 'default',
  layout          jsonb not null default '[]'::jsonb,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  unique (user_id, name)
);

comment on table public.dashboard_layouts is
  'The metrics workspace layout of each user: the ordered list of widgets of the home.';

create index dashboard_layouts_user_idx on public.dashboard_layouts (user_id);

alter table public.dashboard_layouts enable row level security;

create policy dashboard_layouts_visible on public.dashboard_layouts
  for select to authenticated
  using (
    user_id = (select auth.uid())
    or (
      organization_id = security.active_organization()
      and security.user_has_permission('users.manage')
    )
  );

create policy dashboard_layouts_own_insert on public.dashboard_layouts
  for insert to authenticated
  with check (
    user_id = (select auth.uid())
    and organization_id = security.active_organization()
  );

create policy dashboard_layouts_own_update on public.dashboard_layouts
  for update to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

create policy dashboard_layouts_own_delete on public.dashboard_layouts
  for delete to authenticated
  using (user_id = (select auth.uid()));
