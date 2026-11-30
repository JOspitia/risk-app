-- Keep the actor's display name with each immutable history event. This avoids
-- exposing profile lookup rules to every reader of a shared vulnerability.
alter table public.riesgo_historial
  add column usuario_nombre text;

update public.riesgo_historial h
   set usuario_nombre = coalesce(
     nullif(btrim(p.display_name), ''),
     nullif(btrim(concat_ws(' ', p.nombres, p.apellido_1, p.apellido_2)), '')
   )
  from public.perfiles p
 where p.id = h.usuario_id;

create or replace function public.fijar_nombre_actor_riesgo_historial()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
  if new.usuario_nombre is null and new.usuario_id is not null then
    select coalesce(
      nullif(btrim(p.display_name), ''),
      nullif(btrim(concat_ws(' ', p.nombres, p.apellido_1, p.apellido_2)), '')
    )
      into new.usuario_nombre
      from public.perfiles p
     where p.id = new.usuario_id;
  end if;
  return new;
end;
$$;

revoke all on function public.fijar_nombre_actor_riesgo_historial() from public;
revoke all on function public.fijar_nombre_actor_riesgo_historial() from anon;
revoke all on function public.fijar_nombre_actor_riesgo_historial() from authenticated;

create trigger riesgo_historial_nombre_actor
before insert on public.riesgo_historial
for each row execute function public.fijar_nombre_actor_riesgo_historial();
