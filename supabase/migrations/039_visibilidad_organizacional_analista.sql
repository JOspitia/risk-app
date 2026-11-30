-- Concede al analista lectura del portafolio de su organizacion.
-- RLS sigue limitando filas a la organizacion activa; el permiso no habilita
-- lectura entre organizaciones ni modifica permisos de escritura.
insert into public.rol_permisos (rol, permiso)
select 'analista', p.clave
from public.permisos p
where p.clave in ('analisis.ver_todos', 'archivos.descargar')
on conflict (rol, permiso) do nothing;
