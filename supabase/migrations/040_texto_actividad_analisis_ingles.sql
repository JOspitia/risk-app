-- La actividad es texto visible en la interfaz, que el proyecto presenta en ingles.
update public.trabajo_actividades
set mensaje = 'Analysis result saved.'
where mensaje = 'Resultado guardado.';

create or replace function public.registrar_actividad_cierre_trabajo()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
  if new.estado = 'completado' and old.estado <> 'completado' then
    insert into public.trabajo_actividades(trabajo_id, id_reporte, tipo, mensaje)
    values (new.id, 'persistencia:' || new.id::text, 'persistencia', 'Analysis result saved.')
    on conflict (trabajo_id, id_reporte) do nothing;
  end if;
  return new;
end;
$$;
