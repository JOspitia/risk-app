do $$
declare
  policy_using text;
  policy_check text;
begin
  select qual, with_check into strict policy_using, policy_check
    from pg_policies
    where schemaname = 'public' and tablename = 'profiles'
      and policyname = 'profiles_update' and cmd = 'UPDATE'
      and roles = array['authenticated']::name[];

  if policy_using is null or policy_check is null
    or position('security.profile_belongs_to_organization(id)' in policy_using) = 0
    or position('security.profile_belongs_to_organization(id)' in policy_check) = 0 then
    raise exception 'Administrative profile writes must require organization membership in USING and WITH CHECK';
  end if;
end;
$$;
