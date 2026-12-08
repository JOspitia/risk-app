-- Personal risk filter preferences (ADR-95). No finding or document payloads.
create table public.saved_risk_views (
  id              uuid primary key,
  user_id         uuid not null references public.profiles(id) on delete cascade,
  organization_id uuid not null references public.organizations(id) on delete cascade,
  name            text not null check (char_length(name) between 1 and 120 and name ~ '[^[:space:]]'),
  report_search   text not null check (char_length(report_search) <= 256),
  finding_search  text not null check (char_length(finding_search) <= 256),
  finding_status  text check (finding_status in (
    'open', 'in_remediation', 'pending_retest', 'pending_validation', 'accepted', 'closed'
  ))
);

comment on table public.saved_risk_views is
  'Named filter criteria on /risks, private to an owner in the active organization.';

create index saved_risk_views_scope_idx
  on public.saved_risk_views (user_id, organization_id, name, id);

alter table public.saved_risk_views enable row level security;

revoke all on public.saved_risk_views from public, anon, authenticated;
grant select, insert on public.saved_risk_views to authenticated;
grant update (name, report_search, finding_search, finding_status)
  on public.saved_risk_views to authenticated;

-- The same checks apply to visibility and write targets, with no admin bypass.
create policy saved_risk_views_own_scope on public.saved_risk_views
  for all to authenticated
  using (
    user_id = (select auth.uid())
    and organization_id = (select security.active_organization())
    and (select security.user_has_permission('documents.view'))
  )
  with check (
    user_id = (select auth.uid())
    and organization_id = (select security.active_organization())
    and (select security.user_has_permission('documents.view'))
  );
