-- Saving the follow-up and sending the email are separate operations: an SMTP
-- failure does not revert the append-only record.
create or replace function public.actualizar_estado_correo_seguimiento(
  p_seguimiento_id uuid,
  p_estado text
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  if auth.uid() is null or not security.usuario_tiene_permiso('riesgos.editar') then
    raise exception 'permiso insuficiente' using errcode = '42501';
  end if;
  if p_estado not in ('enviado', 'error') then
    raise exception 'estado de correo invalido' using errcode = '22023';
  end if;
  update public.seguimientos_pentest
     set correo_estado = p_estado,
         correo_error = case when p_estado = 'error' then 'Delivery failed' else null end
   where id = p_seguimiento_id
     and usuario_id = auth.uid()
     and correo_estado = 'pendiente';
  if not found then
    raise exception 'seguimiento no encontrado o no editable' using errcode = 'P0002';
  end if;
end;
$$;

revoke all on function public.actualizar_estado_correo_seguimiento(uuid, text) from public, anon;
grant execute on function public.actualizar_estado_correo_seguimiento(uuid, text) to authenticated;
