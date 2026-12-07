-- 046 - Filters and underlying data for the report widgets (ADR-90)
--
-- The report template lets the user filter a widget: the scope of the count
-- and the groups it breaks down by are not enough, a widget also has to
-- answer "of these, only the ones that are open" or "only the ones of this
-- service".
--
-- Two changes:
--
-- 1. `public.risk_metrics` takes the filters of the widget. The filters are
--    a JSON object with a **fixed enumeration of fields** (status, owner,
--    service, version), and every value is applied as a parameter: the
--    function compares the column with the elements of the array, it never
--    builds a fragment of SQL. A filter of an unknown field is ignored by
--    the function and rejected by the API before it arrives.
--
-- 2. `public.risk_metric_rows` returns the rows behind a number: the same
--    metric and the same filters, bounded to one hundred rows. It is what
--    the "underlying data" table of the widget shows.
--
-- The function `public.risk_metrics` changes its signature, so the previous
-- one is dropped first: PostgreSQL would otherwise keep both and PostgREST
-- would not know which one to call.
-- =============================================================================

drop function if exists public.risk_metrics(text, text, text, integer, integer, text);

create function public.risk_metrics(
  p_metric          text,
  p_dimension       text default 'none',
  p_scope           text default 'organization',
  p_period_days     integer default 0,
  p_threshold_days  integer default 0,
  p_service         text default null,
  p_filters         jsonb default '{}'::jsonb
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
       -- The filters of the widget. Each value is a parameter of the query.
       and (
         not (p_filters ? 'status')
         or r.status = any (
              select value from jsonb_array_elements_text(p_filters -> 'status')
            )
       )
       and (
         not (p_filters ? 'assignee')
         or r.assignee = any (
              select value from jsonb_array_elements_text(p_filters -> 'assignee')
            )
       )
       and (
         not (p_filters ? 'service')
         or d.service = any (
              select value from jsonb_array_elements_text(p_filters -> 'service')
            )
       )
       and (
         not (p_filters ? 'service_version')
         or d.service_version = any (
              select value from jsonb_array_elements_text(p_filters -> 'service_version')
            )
       )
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

revoke execute on function public.risk_metrics(text, text, text, integer, integer, text, jsonb)
  from public;
revoke execute on function public.risk_metrics(text, text, text, integer, integer, text, jsonb)
  from anon;
grant execute on function public.risk_metrics(text, text, text, integer, integer, text, jsonb)
  to authenticated;

comment on function public.risk_metrics(text, text, text, integer, integer, text, jsonb) is
  'Counts the findings of the caller organization by metric, dimension and filters, bounded to twenty buckets (interactive metrics workspace, ADR-90).';

-- -----------------------------------------------------------------------------
-- The rows behind a number
-- -----------------------------------------------------------------------------

create function public.risk_metric_rows(
  p_metric          text,
  p_scope           text default 'organization',
  p_period_days     integer default 0,
  p_threshold_days  integer default 0,
  p_service         text default null,
  p_filters         jsonb default '{}'::jsonb,
  p_limit           integer default 50
)
returns table (
  id              uuid,
  finding_key     text,
  title           text,
  status          text,
  assignee        text,
  target_date     date,
  service         text,
  service_version text,
  severity        text,
  score           numeric
)
language plpgsql
stable
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_actor jsonb;
begin
  if auth.uid() is null or not security.user_has_permission('documents.view') then
    raise exception 'risk_view_permission_required' using errcode = 'P0601';
  end if;

  if p_metric not in (
    'open', 'overdue', 'pending_follow_up', 'acceptance', 'closed', 'unassigned'
  ) then
    raise exception 'unknown_metric' using errcode = 'P22023';
  end if;

  if p_scope not in ('organization', 'mine') then
    raise exception 'unknown_scope' using errcode = 'P22023';
  end if;

  select jsonb_build_object(
           'name', btrim(concat_ws(' ', p.first_name, p.last_name)),
           'email', p.email
         )
    into v_actor
    from public.profiles p
   where p.id = auth.uid();

  return query
  with visible as (
    select r.id,
           r.key,
           r.title,
           r.status,
           r.assignee,
           r.target_date,
           r.created_at,
           r.decision,
           r.decision_at,
           r.data,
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
         not (p_filters ? 'status')
         or r.status = any (
              select value from jsonb_array_elements_text(p_filters -> 'status')
            )
       )
       and (
         not (p_filters ? 'assignee')
         or r.assignee = any (
              select value from jsonb_array_elements_text(p_filters -> 'assignee')
            )
       )
       and (
         not (p_filters ? 'service')
         or d.service = any (
              select value from jsonb_array_elements_text(p_filters -> 'service')
            )
       )
       and (
         not (p_filters ? 'service_version')
         or d.service_version = any (
              select value from jsonb_array_elements_text(p_filters -> 'service_version')
            )
       )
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
  )
  select c.id,
         c.key,
         c.title,
         c.status,
         c.assignee,
         c.target_date,
         c.service,
         c.service_version,
         c.data ->> 'severity',
         case
           when c.data ->> 'score' ~ '^[0-9]+(\.[0-9]+)?$'
             then (c.data ->> 'score')::numeric
           else null
         end
    from counted c
   order by c.target_date nulls last, c.key
   limit least(greatest(p_limit, 1), 100);
end;
$$;

revoke execute on function public.risk_metric_rows(text, text, integer, integer, text, jsonb, integer)
  from public;
revoke execute on function public.risk_metric_rows(text, text, integer, integer, text, jsonb, integer)
  from anon;
grant execute on function public.risk_metric_rows(text, text, integer, integer, text, jsonb, integer)
  to authenticated;

comment on function public.risk_metric_rows(text, text, integer, integer, text, jsonb, integer) is
  'The rows behind a metric, with the filters of the widget, bounded to one hundred rows (ADR-90).';
