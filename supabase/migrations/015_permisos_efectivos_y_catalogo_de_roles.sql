-- =============================================================================
-- 015 — Permisos efectivos y gestion del catalogo de roles
--
-- QUE RESUELVE
--
-- 1. La funcion que devuelve el **conjunto** de permisos del usuario.
-- 2. Las funciones que escriben el **catalogo de roles**.
-- 3. El aislamiento por organizacion de `perfiles`.
--
-- -----------------------------------------------------------------------------
-- POR QUE 015 Y NO 014
--
-- El numero de esta migracion es 015 porque **014 ya existe**: `014_protege_las
-- _columnas_de_poder.sql` (el trigger que impide que un usuario se cambie el
-- rol, el estado o la organizacion) esta en el repositorio y ya esta aplicada
-- en la base. Dos archivos con el mismo numero de version no se pueden
-- aplicar: el CLI de Supabase los trata como la misma version.
--
-- -----------------------------------------------------------------------------
-- 1. LOS PERMISOS EFECTIVOS: `public.mis_permisos()`
--
-- La funcion **ya existe** (migracion 010, `010_funciones_rpc_en_public.sql`)
-- y devuelve exactamente lo que hace falta: el conjunto de permisos del
-- usuario, no un si/no. Se **reutiliza**, no se reescribe.
--
--     select coalesce(array_agg(distinct rp.permiso), '{}')
--       from organizaciones_miembros m
--       join rol_permisos rp on rp.rol = m.rol
--       join perfiles p on p.id = m.usuario_id
--      where m.usuario_id = auth.uid()
--        and m.organizacion_id = security.organizacion_activa()
--        and p.activo
--        and p.eliminado_en is null;
--
-- Los tres filtros son los mismos que usa `security.usuario_tiene_permiso()`:
-- la membresia en la organizacion activa, el usuario activo y no eliminado.
-- Por eso el conjunto vacio y el permiso denegado son la misma respuesta:
-- **deny by default** (CA-02).
--
-- `auth.uid()` es el del token de la peticion: el rol sale siempre de
-- `organizaciones_miembros` y nunca del cuerpo de la peticion ni de un header
-- (CA-06).
--
-- -----------------------------------------------------------------------------
-- 2. LA GESTION DEL CATALOGO
--
-- `roles` y `rol_permisos` **no tienen politica de escritura**: la unica via
-- de escritura son estas tres funciones, que son `security definer` con
-- `set row_security = off` y por eso **comprueban el permiso en su propio
-- cuerpo**. La proteccion real no es el ACL: es el cuerpo de la funcion.
--
-- Son funciones y no tres peticiones porque el rol y su matriz se escriben
-- **juntos o no se escriben**: una operacion, una transaccion (ADR-04,
-- `SKILL.md` 6.1).
--
-- Los roles del sistema (`is_system = true`) son intocables: ni la funcion ni
-- el caso de uso los tocan (CA-09, SP-05, SP-06). Se cambian con una
-- migracion, no con un click.
--
-- Los codigos de error son los que el backend traduce a su respuesta:
--
--     P0400  el rol ya existe                    -> 409
--     P0401  el rol es del sistema               -> 422
--     P0402  la matriz referencia un permiso     -> 400
--            que no existe
--     P0403  el actor no tiene permiso           -> 403
--     P0404  el rol no existe                   -> 404
--     P0405  el rol esta en uso                  -> 409
--
-- -----------------------------------------------------------------------------
-- 3. EL AISLAMIENTO DE `perfiles`
--
-- `perfiles_lectura` (migracion 002) daba acceso al perfil de **cualquier**
-- usuario a quien tuviera `usuarios.gestionar`: la segunda rama de la politica
-- no miraba la organizacion. Un administrador de la organizacion A podia
-- leer (y escribir) el perfil de un usuario de la organizacion B.
--
-- El aislamiento se resuelve desde `organizaciones_miembros`, no desde
-- `perfiles.organizacion_id` (ADR-33): por eso la correccion no mira la
-- columna del perfil, sino **la membresia** del usuario que se lee.
--
-- La funcion de apoyo vive en `security` y lee con `row_security = off`, como
-- las demas: si la politica consultara `organizaciones_miembros` directamente,
-- su propia politica se dispararia (ADR-35).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- La funcion de apoyo: el perfil pertenece a la organizacion activa del actor
-- -----------------------------------------------------------------------------

create or replace function security.perfil_es_de_mi_organizacion(p_usuario uuid)
returns boolean
language sql
stable
security definer
set search_path = public, security
set row_security = off
as $$
  select exists (
    select 1
    from public.organizaciones_miembros m
    where m.usuario_id = p_usuario
      and m.organizacion_id = security.organizacion_activa()
  );
$$;

comment on function security.perfil_es_de_mi_organizacion(uuid) is
  'True si el usuario indicado es miembro de la organizacion activa del actor.';

revoke execute on function security.perfil_es_de_mi_organizacion(uuid) from public;
revoke execute on function security.perfil_es_de_mi_organizacion(uuid) from anon;
grant execute on function security.perfil_es_de_mi_organizacion(uuid) to authenticated;

-- -----------------------------------------------------------------------------
-- La politica de lectura de `perfiles`, con el aislamiento por organizacion
-- -----------------------------------------------------------------------------
--
-- Postgres **no tiene** `create or replace policy`: la politica se elimina y
-- se vuelve a crear. Por eso el `drop policy if exists` va antes.
--
-- **Solo cambia la lectura.** La politica de escritura (`perfiles_actualizacion`)
-- la deja como estaba: cambiar de organizacion a un usuario es negocio de
-- HU-03 (asignar roles y membresias), y la HU-01 ya tiene pruebas que
-- dependen de ese comportamiento. El hueco que queda —un administrador puede
-- escribir el perfil de un usuario de otra organizacion— queda reportado
-- para que lo decida HU-03, no escondido.

drop policy if exists perfiles_lectura on perfiles;

create policy perfiles_lectura on perfiles
  for select to authenticated
  using (
    (
      id = (select auth.uid())
      and security.es_usuario_activo()
    )
    or (
      security.es_usuario_activo()
      and security.usuario_tiene_permiso('usuarios.gestionar')
      and security.perfil_es_de_mi_organizacion(id)
    )
  );

-- -----------------------------------------------------------------------------
-- La gestion del catalogo de roles
-- -----------------------------------------------------------------------------

-- Crea un rol y lo deja en la matriz. Todo o nada.
create or replace function public.crear_rol(
  p_clave        text,
  p_nombre       text,
  p_descripcion text,
  p_permisos     text[]
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  -- 1. El permiso se comprueba aqui: la funcion corre con los privilegios de
  --    quien la creo, y RLS no le aplica.
  if not security.usuario_tiene_permiso('usuarios.gestionar') then
    raise exception 'sin permiso para gestionar el catalogo de roles'
      using errcode = 'P0403';
  end if;

  -- 2. La clave es unica.
  if exists (select 1 from public.roles r where r.clave = p_clave) then
    raise exception 'el rol ya existe' using errcode = 'P0400';
  end if;

  -- 3. La matriz solo puede referenciar permisos que existen.
  if exists (
    select 1
    from unnest(coalesce(p_permisos, '{}'::text[])) k
    where not exists (select 1 from public.permisos p where p.clave = k)
  ) then
    raise exception 'la matriz referencia un permiso que no existe'
      using errcode = 'P0402';
  end if;

  -- 4. El rol y su matriz, en la misma operacion.
  insert into public.roles (clave, nombre, descripcion, is_system)
  values (p_clave, p_nombre, p_descripcion, false);

  insert into public.rol_permisos (rol, permiso)
  select p_clave, k
  from unnest(coalesce(p_permisos, '{}'::text[])) k
  on conflict do nothing;
end;
$$;

-- Reemplaza el nombre y la matriz de un rol. Todo o nada.
create or replace function public.actualizar_rol(
  p_clave        text,
  p_nombre       text,
  p_descripcion text,
  p_permisos     text[]
)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  if not security.usuario_tiene_permiso('usuarios.gestionar') then
    raise exception 'sin permiso para gestionar el catalogo de roles'
      using errcode = 'P0403';
  end if;

  if not exists (select 1 from public.roles r where r.clave = p_clave) then
    raise exception 'el rol no existe' using errcode = 'P0404';
  end if;

  -- Un rol del sistema no se toca: se cambia con una migracion.
  if exists (select 1 from public.roles r where r.clave = p_clave and r.is_system) then
    raise exception 'el rol es del sistema y no se puede modificar'
      using errcode = 'P0401';
  end if;

  if p_permisos is not null and exists (
    select 1
    from unnest(p_permisos) k
    where not exists (select 1 from public.permisos p where p.clave = k)
  ) then
    raise exception 'la matriz referencia un permiso que no existe'
      using errcode = 'P0402';
  end if;

  update public.roles
     set nombre = coalesce(p_nombre, nombre),
         descripcion = coalesce(p_descripcion, descripcion)
   where clave = p_clave;

  -- La matriz se reemplaza, no se fusiona. `NULL` significa "dejalo como
  -- esta".
  if p_permisos is not null then
    delete from public.rol_permisos where rol = p_clave;

    insert into public.rol_permisos (rol, permiso)
    select p_clave, k
    from unnest(p_permisos) k
    on conflict do nothing;
  end if;
end;
$$;

-- Elimina un rol y su matriz.
create or replace function public.eliminar_rol(p_clave text)
returns void
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
begin
  if not security.usuario_tiene_permiso('usuarios.gestionar') then
    raise exception 'sin permiso para gestionar el catalogo de roles'
      using errcode = 'P0403';
  end if;

  if not exists (select 1 from public.roles r where r.clave = p_clave) then
    raise exception 'el rol no existe' using errcode = 'P0404';
  end if;

  if exists (select 1 from public.roles r where r.clave = p_clave and r.is_system) then
    raise exception 'el rol es del sistema y no se puede eliminar'
      using errcode = 'P0401';
  end if;

  -- Un rol en uso no se puede eliminar: `perfiles.rol` y
  -- `organizaciones_miembros.rol` lo referencian.
  if exists (select 1 from public.organizaciones_miembros m where m.rol = p_clave)
     or exists (select 1 from public.perfiles p where p.rol = p_clave) then
    raise exception 'el rol esta en uso' using errcode = 'P0405';
  end if;

  -- La cascada borra la matriz.
  delete from public.roles where clave = p_clave;
end;
$$;

-- El ACL de las tres funciones: `anon` no puede ejecutarlas y `authenticated`
-- si. El orden importa: primero se revoca al rol `public` (del que todos
-- heredan) y despues se concede a `authenticated`.

revoke execute on function public.crear_rol(text, text, text, text[]) from public;
revoke execute on function public.crear_rol(text, text, text, text[]) from anon;
grant  execute on function public.crear_rol(text, text, text, text[]) to authenticated;

revoke execute on function public.actualizar_rol(text, text, text, text[]) from public;
revoke execute on function public.actualizar_rol(text, text, text, text[]) from anon;
grant  execute on function public.actualizar_rol(text, text, text, text[]) to authenticated;

revoke execute on function public.eliminar_rol(text) from public;
revoke execute on function public.eliminar_rol(text) from anon;
grant  execute on function public.eliminar_rol(text) to authenticated;

comment on function public.crear_rol(text, text, text, text[]) is
  'Crea un rol del catalogo y su matriz. Exige `usuarios.gestionar`.';

comment on function public.actualizar_rol(text, text, text, text[]) is
  'Reemplaza el nombre y la matriz de un rol. Exige `usuarios.gestionar`.';

comment on function public.eliminar_rol(text) is
  'Elimina un rol del catalogo y su matriz. Exige `usuarios.gestionar`.';
