-- PP-17: match administrative profile writes to the existing read scope.
alter policy profiles_update on public.profiles
  using (
    id = (select auth.uid())
    or (
      security.is_user_active()
      and security.user_has_permission('users.manage')
      and security.profile_belongs_to_organization(id)
    )
  )
  with check (
    id = (select auth.uid())
    or (
      security.is_user_active()
      and security.user_has_permission('users.manage')
      and security.profile_belongs_to_organization(id)
    )
  );
