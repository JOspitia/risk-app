-- Grant the analyst read access to the portfolio of their organization.
-- RLS still limits the rows to the active organization; the permission does not
-- enable reads across organizations nor does it modify write permissions.
insert into public.role_permissions (role, permission)
select 'analyst', p.key
from public.permissions p
where p.key in ('analyses.view_all', 'files.download')
on conflict (role, permission) do nothing;
