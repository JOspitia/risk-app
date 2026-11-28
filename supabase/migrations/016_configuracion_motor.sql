-- =============================================================================
-- 016 — Configuracion del motor IA
--
-- QUE RESUELVE
--
-- 1. Los **indices unicos parciales** por ambito: una configuracion por
--    persona y una por organizacion (HU-04, seccion 6).
-- 2. Las **politicas de escritura** de `configuracion_motor`. La migracion
--    007 exigia `configuracion.editar` para las dos, y ademas la politica de
--    insercion no exigia **nada** para el ambito de organizacion: cualquiera
--    podia insertar la politica del equipo. Ahora el permiso es el de la
--    **politica del equipo**, y la preferencia personal es de cada persona
--    (SP-01, suposicion 7 de la HU-04).
-- 3. Las dos funciones RPC que escriben la configuracion: el alta y la
--    actualizacion de la misma fila tienen que ser **una sola operacion
--    atomica**, porque el indice unico es lo que garantiza que nadie tenga
--    dos configuraciones personales (`SKILL.md` 6.1).
-- 4. Las restricciones de valores que el dominio ya exige: la base no
--    acepta lo que el backend no va a guardar.
--
-- -----------------------------------------------------------------------------
-- POR QUE 016 Y NO 015
--
-- 015 ya esta aplicada en la base. Esta migracion es **aditiva**: no edita
-- ninguna migracion anterior (`SKILL.md` 12.2).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. LOS INDICES UNICOS PARCIALES
-- -----------------------------------------------------------------------------
--
-- Un indice unico parcial por ambito. El parcial es lo que hace falta: la
-- fila de la organizacion tiene `usuario_id` nulo y la de la persona tiene
-- `organizacion_id` nulo, asi que un indice sobre las dos columnas a la vez
-- no distinguiria los ambitos.
--
-- `eliminado_en` **no** entra en el predicado: la configuracion personal se
-- borra de verdad (la funcion `eliminar_configuracion_motor`), y una fila
-- borrada logicamente ocuparia el indice unico y dejaria al usuario sin
-- poder guardar otra vez.

create unique index if not exists configuracion_motor_usuario_unico
  on public.configuracion_motor (usuario_id)
  where ambito = 'usuario';

create unique index if not exists configuracion_motor_organizacion_unico
  on public.configuracion_motor (organizacion_id)
  where ambito = 'organizacion';

-- -----------------------------------------------------------------------------
-- 2. LAS POLITICAS DE ESCRITURA
-- -----------------------------------------------------------------------------
--
-- La regla: **el ambito personal es de cada persona y el ambito de la
-- organizacion exige `configuracion.editar`**. El permiso decide el ambito,
-- no el cuerpo de la peticion (CE-04).

drop policy if exists configuracion_insertar on configuracion_motor;

create policy configuracion_insertar on configuracion_motor
  for insert to authenticated
  with check (
    security.es_usuario_activo()
    and (
      (ambito = 'usuario' and usuario_id = (select auth.uid()))
      or (
        ambito = 'organizacion'
        and organizacion_id = security.organizacion_activa()
        and security.usuario_tiene_permiso('configuracion.editar')
      )
    )
  );

drop policy if exists configuracion_actualizar on configuracion_motor;

create policy configuracion_actualizar on configuracion_motor
  for update to authenticated
  using (
    security.es_usuario_activo()
    and eliminado_en is null
    and (
      (ambito = 'usuario' and usuario_id = (select auth.uid()))
      or (
        ambito = 'organizacion'
        and organizacion_id = security.organizacion_activa()
        and security.usuario_tiene_permiso('configuracion.editar')
      )
    )
  )
  with check (
    security.es_usuario_activo()
    and (
      (ambito = 'usuario' and usuario_id = (select auth.uid()))
      or (
        ambito = 'organizacion'
        and organizacion_id = security.organizacion_activa()
        and security.usuario_tiene_permiso('configuracion.editar')
      )
    )
  );

drop policy if exists configuracion_borrar on configuracion_motor;

create policy configuracion_borrar on configuracion_motor
  for delete to authenticated
  using (
    security.es_usuario_activo()
    and eliminado_en is null
    and (
      (ambito = 'usuario' and usuario_id = (select auth.uid()))
      or (
        ambito = 'organizacion'
        and organizacion_id = security.organizacion_activa()
        and security.usuario_tiene_permiso('configuracion.editar')
      )
    )
  );

-- -----------------------------------------------------------------------------
-- 3. LAS FUNCIONES QUE ESCRIBEN LA CONFIGURACION
-- -----------------------------------------------------------------------------
--
-- Son `security definer` con `set row_security = off`, asi que **RLS no les
-- aplica**: por eso comprueban ellas mismas el permiso y el ambito, en su
-- propio cuerpo. La comprobacion del caso de uso sigue ahi —el permiso se
-- comprueba en el caso de uso (`SKILL.md` 9.1)—; la de aqui es la defensa
-- que no deja pasar a quien llame la funcion directamente.
--
-- Los codigos de error:
--
--     P0500  el ambito o la fila no corresponde   -> 422
--     P0501  sin permiso, o no es del actor        -> 403
--
-- El `on conflict` usa el **indice unico parcial** como objetivo del
-- conflicto: es lo que hace que la segunda escritura **actualice** la
-- primera y no cree una fila nueva.

create or replace function public.guardar_configuracion_motor(
  p_usuario_id             uuid,
  p_organizacion_id        uuid,
  p_ambito                 text,
  p_modelo                 text,
  p_modo_ejecucion         text,
  p_tamano_chunk_paginas   int,
  p_overlap_paginas        int,
  p_ventana_contexto       int,
  p_temperatura            numeric
)
returns void
language plpgsql
security definer
set search_path = 'public'
set row_security = 'off'
as $$
begin
  if p_ambito = 'usuario' then
    -- 1. La configuracion personal es **del actor**. El `usuario_id` del
    --    cuerpo no lo decide el cliente (CE-05).
    if p_usuario_id is distinct from (select auth.uid()) then
      raise exception 'la configuracion personal es del actor'
        using errcode = 'P0501';
    end if;
    if p_organizacion_id is not null then
      raise exception 'la configuracion personal no es de la organizacion'
        using errcode = 'P0500';
    end if;

    insert into public.configuracion_motor (
      usuario_id, organizacion_id, ambito, modelo, modo_ejecucion,
      tamano_chunk_paginas, overlap_paginas, ventana_contexto, temperatura
    ) values (
      p_usuario_id, null, 'usuario', p_modelo, p_modo_ejecucion,
      p_tamano_chunk_paginas, p_overlap_paginas, p_ventana_contexto, p_temperatura
    )
    on conflict (usuario_id) where ambito = 'usuario'
    do update set
      modelo = excluded.modelo,
      modo_ejecucion = excluded.modo_ejecucion,
      tamano_chunk_paginas = excluded.tamano_chunk_paginas,
      overlap_paginas = excluded.overlap_paginas,
      ventana_contexto = excluded.ventana_contexto,
      temperatura = excluded.temperatura,
      actualizado_en = now(),
      eliminado_en = null;
    return;
  end if;

  if p_ambito = 'organizacion' then
    -- 2. La politica del equipo exige el permiso, y es la organizacion
    --    **activa** del actor: la de otra organizacion no se toca (SP-01,
    --    SP-09).
    if not security.usuario_tiene_permiso('configuracion.editar') then
      raise exception 'sin permiso para editar la configuracion de la organizacion'
        using errcode = 'P0501';
    end if;
    if p_organizacion_id is distinct from security.organizacion_activa() then
      raise exception 'la organizacion no es la activa del actor'
        using errcode = 'P0501';
    end if;
    if p_usuario_id is not null then
      raise exception 'la configuracion de la organizacion no es de una persona'
        using errcode = 'P0500';
    end if;

    insert into public.configuracion_motor (
      usuario_id, organizacion_id, ambito, modelo, modo_ejecucion,
      tamano_chunk_paginas, overlap_paginas, ventana_contexto, temperatura
    ) values (
      null, p_organizacion_id, 'organizacion', p_modelo, p_modo_ejecucion,
      p_tamano_chunk_paginas, p_overlap_paginas, p_ventana_contexto, p_temperatura
    )
    on conflict (organizacion_id) where ambito = 'organizacion'
    do update set
      modelo = excluded.modelo,
      modo_ejecucion = excluded.modo_ejecucion,
      tamano_chunk_paginas = excluded.tamano_chunk_paginas,
      overlap_paginas = excluded.overlap_paginas,
      ventana_contexto = excluded.ventana_contexto,
      temperatura = excluded.temperatura,
      actualizado_en = now(),
      eliminado_en = null;
    return;
  end if;

  raise exception 'el ambito de la configuracion no es valido'
    using errcode = 'P0500';
end;
$$;

comment on function public.guardar_configuracion_motor(
  uuid, uuid, text, text, text, int, int, int, numeric
) is
  'Guarda la configuracion del motor en un ambito. Una fila por ambito: la '
  'segunda escritura actualiza la primera.';

-- La configuracion personal se borra **de verdad**: el borrado es explicito
-- (EC-06) y el indice unico tiene que quedar libre para la siguiente
-- escritura.

create or replace function public.eliminar_configuracion_motor()
returns void
language plpgsql
security definer
set search_path = 'public'
set row_security = 'off'
as $$
begin
  delete from public.configuracion_motor
  where usuario_id = (select auth.uid())
    and ambito = 'usuario';
end;
$$;

comment on function public.eliminar_configuracion_motor() is
  'Borra la configuracion personal del actor. Vuelve a aplicar la de la organizacion.';

-- El ACL de las dos funciones: `anon` no puede ejecutarlas y `authenticated`
-- si. El orden importa: primero se revoca al rol `public` (del que todos
-- heredan) y despues se concede a `authenticated`.

revoke execute on function public.guardar_configuracion_motor(
  uuid, uuid, text, text, text, int, int, int, numeric
) from public;
revoke execute on function public.guardar_configuracion_motor(
  uuid, uuid, text, text, text, int, int, int, numeric
) from anon;
grant execute on function public.guardar_configuracion_motor(
  uuid, uuid, text, text, text, int, int, int, numeric
) to authenticated;

revoke execute on function public.eliminar_configuracion_motor() from public;
revoke execute on function public.eliminar_configuracion_motor() from anon;
grant execute on function public.eliminar_configuracion_motor() to authenticated;

-- -----------------------------------------------------------------------------
-- 4. LAS RESTRICCIONES DE VALORES
-- -----------------------------------------------------------------------------
--
-- La base no acepta lo que el backend no va a guardar. La parte que depende
-- del modelo (la ventana no puede ser mayor que la del modelo) no se puede
-- comprobar en SQL: el catalogo vive en el codigo, y ahi la comprueba el
-- dominio (SP-06).

alter table public.configuracion_motor
  drop constraint if exists configuracion_motor_temperatura_rango;

alter table public.configuracion_motor
  add constraint configuracion_motor_temperatura_rango
  check (temperatura >= 0 and temperatura <= 1);

alter table public.configuracion_motor
  drop constraint if exists configuracion_motor_overlap_rango;

alter table public.configuracion_motor
  add constraint configuracion_motor_overlap_rango
  check (overlap_paginas >= 0 and overlap_paginas < tamano_chunk_paginas);

alter table public.configuracion_motor
  drop constraint if exists configuracion_motor_chunk_rango;

alter table public.configuracion_motor
  add constraint configuracion_motor_chunk_rango
  check (tamano_chunk_paginas >= 1);

alter table public.configuracion_motor
  drop constraint if exists configuracion_motor_ventana_rango;

alter table public.configuracion_motor
  add constraint configuracion_motor_ventana_rango
  check (ventana_contexto >= 2048);
