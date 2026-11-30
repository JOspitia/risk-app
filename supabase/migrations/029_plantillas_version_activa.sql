-- =============================================================================
-- 029 — La plantilla versionada: una version activa y la edicion atomica
--
-- HU-11 (T1 y T4). Editar una plantilla de extraccion **no la modifica**:
-- crea una version nueva y deja la anterior intacta (ADR-34, ADR-50). Eso
-- son dos escrituras que dependen entre si —desactivar la version activa e
-- insertar la nueva—, y si la insercion falla, la plantilla se queda sin
-- ninguna version activa: el analisis empieza a fallar con 422 y nadie sabe
-- por que.
--
-- El backend no abre transacciones TCP (`SKILL.md` 6.1), asi que la
-- atomicidad va en la funcion: las dos RPC de este archivo son las que
-- hacen las dos cosas **juntas**.
--
-- Y la unicidad de la version activa tampoco puede quedar en el codigo: dos
-- administradores que editan a la vez dejarian dos versiones activas
-- (SP-10). La garantiza el indice unico parcial de abajo.
--
-- El numero es **029** y no 028 a proposito: la rama de HU-10 ya usa el
-- 027, y el CLI de Supabase lleva el control por el prefijo numerico, asi
-- que dos migraciones con el mismo numero hacen que la segunda se salte en
-- silencio.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Una sola version activa por plantilla
--
-- La identidad de una plantilla es **(organizacion, nombre)**: la version es
-- una columna de la misma tabla, asi que no hay columna que agrupe las
-- versiones y el nombre es lo que las agrupa (ADR-50).
--
-- El `coalesce` del `organizacion_id` no es cosmetico: en Postgres `NULL` no
-- es igual a `NULL`, asi que sin el, dos plantillas **del sistema** con el
-- mismo nombre podrian coexistir activas. Y el del `nombre` cubre el caso de
-- un nombre nulo.
--
-- El indice es parcial (`where activa and eliminado_en is null`): las
-- versiones viejas siguen en la tabla, con `activa = false`, y no estorban.
-- -----------------------------------------------------------------------------
create unique index if not exists plantillas_version_activa_unico
  on plantillas_extraccion (
    coalesce(organizacion_id, '00000000-0000-0000-0000-000000000000'::uuid),
    coalesce(nombre, '')
  )
  where activa
    and eliminado_en is null;

-- -----------------------------------------------------------------------------
-- 2. Editar una plantilla: desactiva la version activa e inserta la nueva
--
-- Es `security definer` porque escribe en `plantillas_extraccion`, que el
-- usuario no escribe directamente. Por eso **el permiso se comprueba aqui**,
-- no solo en el router (ADR-30, `SKILL.md` 6.1).
--
-- La version nueva es `max(version) + 1` de la plantilla: las versiones no
-- tienen que ser consecutivas (EC-01), asi que el numero se toma del maximo
-- y no de la version activa.
--
-- El `for update` bloquea la fila de la plantilla mientras dura la
-- operacion: dos administradores que editan a la vez se serializan, y el
-- segundo crea su version sobre el estado que quedo (SP-10).
-- -----------------------------------------------------------------------------
create or replace function public.editar_plantilla(
  p_plantilla_id uuid,
  p_esquema       jsonb,
  p_instruccion   text
)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_plantilla     public.plantillas_extraccion%rowtype;
  v_nueva         public.plantillas_extraccion%rowtype;
  v_organizacion  uuid;
  v_version       integer;
begin
  -- El permiso se comprueba dentro de la funcion (ADR-30).
  if auth.uid() is null or not security.usuario_tiene_permiso('plantillas.editar') then
    raise exception 'sin_permiso_editar_plantilla' using errcode = '42501';
  end if;

  v_organizacion := security.organizacion_activa();

  select * into v_plantilla
    from public.plantillas_extraccion
   where id = p_plantilla_id
     and eliminado_en is null
   for update;
  if not found then
    raise exception 'plantilla_no_encontrada' using errcode = 'P0002';
  end if;

  -- Las plantillas del sistema no se editan desde la interfaz (SP-07).
  if v_plantilla.organizacion_id is null then
    raise exception 'plantilla_del_sistema' using errcode = '42501';
  end if;

  -- La plantilla tiene que ser de la organizacion del actor (SP-06).
  if v_plantilla.organizacion_id <> v_organizacion then
    raise exception 'plantilla_no_encontrada' using errcode = 'P0002';
  end if;

  -- La version nueva es la siguiente del maximo, no la de la activa: las
  -- versiones no tienen que ser consecutivas (EC-01).
  select coalesce(max(version), 0) + 1 into v_version
    from public.plantillas_extraccion
   where organizacion_id = v_plantilla.organizacion_id
     and nombre = v_plantilla.nombre
     and eliminado_en is null;

  -- La version que estaba activa deja de estarlo. La fila **no se borra**:
  -- los analisis que la usaron siguen apuntando a ella (CA-07).
  update public.plantillas_extraccion
     set activa = false
   where organizacion_id = v_plantilla.organizacion_id
     and nombre = v_plantilla.nombre
     and activa
     and eliminado_en is null;

  insert into public.plantillas_extraccion(
    organizacion_id, nombre, version, esquema, instruccion, activa
  )
  values (
    v_plantilla.organizacion_id, v_plantilla.nombre, v_version,
    p_esquema, p_instruccion, true
  )
  returning * into v_nueva;

  return to_jsonb(v_nueva);
end;
$$;

revoke execute on function public.editar_plantilla(uuid, jsonb, text) from public;
revoke execute on function public.editar_plantilla(uuid, jsonb, text) from anon;
grant execute on function public.editar_plantilla(uuid, jsonb, text) to authenticated;

comment on function public.editar_plantilla(uuid, jsonb, text) is
  'Crea la version nueva de una plantilla y desactiva la que estaba activa, en una sola transaccion (HU-11, ADR-51). La version anterior queda intacta.';

-- -----------------------------------------------------------------------------
-- 3. Activar o desactivar una version concreta
--
-- Activar es desactivar la que estaba activa y activar la elegida. Desactivar
-- es cambiar el `activa` de esa version y nada mas.
--
-- **Desactivar la version activa deja la plantilla sin ninguna version
-- activa**, y eso esta permitido (EC-06): el analisis falla despues con un
-- 422 explicito ("su plantilla no tiene version activa"), no con un error
-- generico. Los analisis que ya existen no se tocan: siguen consultables y
-- muestran la version que usaron (CA-07).
-- -----------------------------------------------------------------------------
create or replace function public.cambiar_version_activa(
  p_plantilla_id uuid,
  p_version      integer,
  p_activar      boolean
)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_plantilla public.plantillas_extraccion%rowtype;
  v_version   public.plantillas_extraccion%rowtype;
begin
  -- El permiso se comprueba dentro de la funcion (ADR-30).
  if auth.uid() is null or not security.usuario_tiene_permiso('plantillas.editar') then
    raise exception 'sin_permiso_editar_plantilla' using errcode = '42501';
  end if;

  select * into v_plantilla
    from public.plantillas_extraccion
   where id = p_plantilla_id
     and eliminado_en is null
   for update;
  if not found then
    raise exception 'plantilla_no_encontrada' using errcode = 'P0002';
  end if;

  -- Las plantillas del sistema no se editan desde la interfaz (SP-07).
  if v_plantilla.organizacion_id is null then
    raise exception 'plantilla_del_sistema' using errcode = '42501';
  end if;

  -- La plantilla tiene que ser de la organizacion del actor (SP-06).
  if v_plantilla.organizacion_id <> security.organizacion_activa() then
    raise exception 'plantilla_no_encontrada' using errcode = 'P0002';
  end if;

  select * into v_version
    from public.plantillas_extraccion
   where organizacion_id = v_plantilla.organizacion_id
     and nombre = v_plantilla.nombre
     and version = p_version
     and eliminado_en is null
   for update;
  if not found then
    raise exception 'version_no_encontrada' using errcode = 'P0002';
  end if;

  if p_activar then
    -- Solo una version activa por plantilla: se desactiva la que estaba y se
    -- activa la elegida, en la misma transaccion (SP-10).
    update public.plantillas_extraccion
       set activa = false
     where organizacion_id = v_plantilla.organizacion_id
       and nombre = v_plantilla.nombre
       and activa
       and eliminado_en is null;

    update public.plantillas_extraccion
       set activa = true
     where id = v_version.id
     returning * into v_version;
  else
    update public.plantillas_extraccion
       set activa = false
     where id = v_version.id
     returning * into v_version;
  end if;

  return to_jsonb(v_version);
end;
$$;

revoke execute on function public.cambiar_version_activa(uuid, integer, boolean) from public;
revoke execute on function public.cambiar_version_activa(uuid, integer, boolean) from anon;
grant execute on function public.cambiar_version_activa(uuid, integer, boolean) to authenticated;

comment on function public.cambiar_version_activa(uuid, integer, boolean) is
  'Activa o desactiva una version de una plantilla, en una sola transaccion (HU-11, ADR-51). Desactivar la version activa deja la plantilla sin version activa: el analisis falla con 422 hasta que se active una.';
