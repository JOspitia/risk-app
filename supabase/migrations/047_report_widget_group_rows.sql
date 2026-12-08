-- 047 - The rows behind one group of a widget (ADR-93)
--
-- The drill-down of the report template opens the rows behind the mark the
-- user clicked. Until now the rows of a widget were the rows of the whole
-- widget: pressing one group of a chart listed every finding the widget
-- counts, and pressing a second group of the same widget closed the list.
--
-- `public.risk_metric_rows` therefore takes the **dimension** of the widget
-- and the **group** the user pressed, and keeps only the rows whose group is
-- that one. The group is computed with the same expression `public.risk_metrics`
-- uses to build its buckets, so a row belongs to the group the chart shows.
-- Both parameters are values of the query: the function never builds a
-- fragment of SQL from them.
--
-- The signature changes, so the previous function is dropped first:
-- PostgreSQL would otherwise keep both and PostgREST would not know which one
-- to call.
-- =============================================================================

drop function if exists public.risk_metric_rows(text, text, integer, integer, text, jsonb, integer);

create function public.risk_metric_rows(
  p_metric          text,
  p_scope           text default 'organization',
  p_period_days     integer default 0,
  p_threshold_days  integer default 0,
  p_service         text default null,
  p_filters         jsonb default '{}'::jsonb,
  p_limit           integer default 50,
  p_dimension       text default 'none',
  p_bucket          text default null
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

  if p_dimension not in (
    'none', 'status', 'service', 'service_version', 'assignee', 'age'
  ) then
    raise exception 'unknown_dimension' using errcode = 'P22023';
  end if;

  -- A group only exists when the widget is grouped.
  if p_bucket is not null and p_dimension = 'none' then
    raise exception 'unknown_dimension' using errcode = 'P22023';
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
   where p_bucket is null
      or (
           case
             when p_dimension = 'status' then
               c.status
             when p_dimension = 'service' then
               coalesce(nullif(btrim(c.service), ''), 'without service')
             when p_dimension = 'service_version' then
               coalesce(nullif(btrim(c.service_version), ''), 'without version')
             when p_dimension = 'assignee' then
               coalesce(nullif(btrim(c.assignee), ''), 'without owner')
             when p_dimension = 'age' then
               case
                 when c.created_at >= now() - interval '7 days' then '0-7 days'
                 when c.created_at >= now() - interval '30 days' then '8-30 days'
                 when c.created_at >= now() - interval '90 days' then '31-90 days'
                 else 'more than 90 days'
               end
             else
               'total'
           end
         ) = p_bucket
   order by c.target_date nulls last, c.key
   limit least(greatest(p_limit, 1), 100);
end;
$$;

revoke execute on function public.risk_metric_rows(text, text, integer, integer, text, jsonb, integer, text, text)
  from public;
revoke execute on function public.risk_metric_rows(text, text, integer, integer, text, jsonb, integer, text, text)
  from anon;
grant execute on function public.risk_metric_rows(text, text, integer, integer, text, jsonb, integer, text, text)
  to authenticated;

comment on function public.risk_metric_rows(text, text, integer, integer, text, jsonb, integer, text, text) is
  'The rows behind a metric, with the filters of the widget and, when it is given, only the rows of one group of its dimension, bounded to one hundred rows (ADR-90, ADR-93).';
