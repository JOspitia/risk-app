-- La persistencia del resultado y su actividad quedan en la misma transacción.
-- Las escrituras del cliente pasan por RPC, nunca por PostgREST directo.
drop policy trabajos_insertar on public.trabajos;
drop policy trabajos_actualizar on public.trabajos;
drop policy trabajos_borrar on public.trabajos;
drop policy actividades_alta on public.trabajo_actividades;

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
    values (new.id, 'persistencia:' || new.id::text, 'persistencia', 'Resultado guardado.')
    on conflict (trabajo_id, id_reporte) do nothing;
  end if;
  return new;
end;
$$;

create trigger trabajos_registra_actividad_cierre
after update of estado on public.trabajos
for each row execute function public.registrar_actividad_cierre_trabajo();
