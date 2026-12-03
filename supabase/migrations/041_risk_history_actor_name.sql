-- Keep the actor's display name with each immutable history event. This avoids
-- exposing profile lookup rules to every reader of a shared vulnerability.
alter table public.risk_history
  add column user_name text;

update public.risk_history h
   set user_name = coalesce(
     nullif(btrim(p.display_name), ''),
     nullif(btrim(concat_ws(' ', p.first_name, p.last_name, p.second_last_name)), '')
   )
  from public.profiles p
 where p.id = h.user_id;

create or replace function public.set_risk_history_actor_name()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
  if new.user_name is null and new.user_id is not null then
    select coalesce(
      nullif(btrim(p.display_name), ''),
      nullif(btrim(concat_ws(' ', p.first_name, p.last_name, p.second_last_name)), '')
    )
      into new.user_name
      from public.profiles p
     where p.id = new.user_id;
  end if;
  return new;
end;
$$;

revoke all on function public.set_risk_history_actor_name() from public;
revoke all on function public.set_risk_history_actor_name() from anon;
revoke all on function public.set_risk_history_actor_name() from authenticated;

create trigger risk_history_actor_name
before insert on public.risk_history
for each row execute function public.set_risk_history_actor_name();
