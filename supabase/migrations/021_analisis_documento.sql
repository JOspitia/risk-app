-- =============================================================================
-- 021 — La plantilla generica por organizacion y el cierre del trabajo
--
-- HU-07 (T1). Dos cosas:
--
-- 1. `plantillas_extraccion` no tenia forma de leerse: el navegador necesita
--    la plantilla activa **antes** de analizar, porque su `instruccion` arma el
--    prompt y su `esquema` arma el JSON Schema. Aqui se siembran las
--    plantillas genericas.
--
-- 2. `guardar_analisis` dejaba el documento en `completado` pero **no
--    cerraba el trabajo** de `trabajos`. La seccion 7.0 de `ARQUITECTURA.md` y
--    el ADR-29 exigen que el paso 6 cierre tambien el trabajo.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Las plantillas genericas
--
-- PP-13 sigue abierto: los campos de riesgo concretos los define el cliente.
-- La plantilla generica es la que describe la HU: extrae el envoltorio del
-- riesgo y deja los campos de la organizacion para cuando el cliente los
-- defina.
--
-- **El contenido es el de `supabase/seed.sql`** ("Generica v1"), que ya es
-- la `[DECIDIDO]` del proyecto: una plantilla del sistema, visible para
-- todos, con el esquema en JSON Schema (el subconjunto que valida
-- `app.domain.services.validacion_analisis`).
--
-- Se siembran **dos** clases de fila:
--
-- - La del sistema (`organizacion_id` nulo): la que ya crea `seed.sql`. Esta
--   migracion la crea solo si no existe, porque `db push` **no** aplica las
--   semillas: sin ella, un proyecto desplegado con migraciones se queda sin
--   plantilla.
-- - Una por organizacion: la copia de la del sistema. Cada organizacion
--   tiene asi su propia plantilla generica, que puede versionar y editar
--   cuando el cliente defina sus campos (PP-13). Las organizaciones que se
--   creen despues de esta migracion usan la del sistema.
--
-- La regla de resolucion vive en el caso de uso
-- (`app.application.use_cases.plantillas`): gana la de la organizacion y,
-- si no hay, la del sistema.
--
-- El indice unico de la plantilla del sistema evita que la fila se duplique:
-- `seed.sql` la crea con `on conflict do nothing`, que solo funciona si hay
-- algo con que chocar.
-- -----------------------------------------------------------------------------

insert into plantillas_extraccion (
  organizacion_id, nombre, version, esquema, instruccion, activa
)
select
  null,
  'Generica v1',
  1,
  '{
    "type": "object",
    "properties": {
      "campo_1": {
        "type": ["string", "null"],
        "description": "Primer campo de riesgo"
      },
      "campo_2": {
        "type": ["string", "null"],
        "description": "Segundo campo de riesgo"
      }
    },
    "required": [],
    "additionalProperties": false
  }'::jsonb,
  'Extrae los campos de riesgo del documento. Si un campo no aparece, dejalo en null. No inventes valores.',
  true
where not exists (
  select 1 from plantillas_extraccion
  where organizacion_id is null
    and eliminado_en is null
);

insert into plantillas_extraccion (
  organizacion_id, nombre, version, esquema, instruccion, activa
)
select
  o.id,
  p.nombre,
  p.version,
  p.esquema,
  p.instruccion,
  true
from organizaciones o
join lateral (
  select nombre, version, esquema, instruccion
    from plantillas_extraccion
   where organizacion_id is null
     and eliminado_en is null
   order by version desc, creado_en desc
   limit 1
) p on true
where not exists (
  select 1 from plantillas_extraccion q
  where q.organizacion_id = o.id
    and q.eliminado_en is null
);

create unique index if not exists plantillas_sistema_unica
  on plantillas_extraccion (nombre)
  where organizacion_id is null
    and eliminado_en is null;

-- -----------------------------------------------------------------------------
-- 2. `guardar_analisis` cierra tambien el trabajo
--
-- El cuerpo es el de la migracion 010, con un paso mas al final: el trabajo
-- del documento pasa a `completado`, con su duracion calculada por el
-- servidor (ADR-29, seccion 7.0).
--
-- El trabajo **puede no existir**: lo abre HU-08 al iniciar el analisis
-- (ADR-47), y esta migracion no depende de que lo haya. Si no hay trabajo,
-- el `update` no toca filas y el analisis se persiste igual.
--
-- La duracion se calcula con el mismo reloj que `actualizar_trabajo`: la
-- del servidor, no la del cliente.
-- -----------------------------------------------------------------------------

create or replace function public.guardar_analisis(
  p_documento_id      uuid,
  p_plantilla_id      uuid,
  p_plantilla_version integer,
  p_modelo            text,
  p_total_bloques     integer,
  p_resumen_ejecutivo text,
  p_riesgos           jsonb,
  p_resumenes         jsonb,
  p_bloques           jsonb
)
returns uuid
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_usuario_id  uuid;
  v_analisis_id uuid;
  v_analisis_anterior uuid;
begin
  -- El documento tiene que ser del usuario autenticado: el permiso de fila se
  -- comprueba aqui y no solo en la politica.
  select d.usuario_id, d.organizacion_id
    into v_usuario_id
    from documentos d
   where d.id = p_documento_id
     and d.eliminado_en is null
     and d.usuario_id = auth.uid();

  if v_usuario_id is null then
    raise exception 'documento no encontrado o no pertenece al usuario'
      using errcode = 'P0002';
  end if;

  if not security.usuario_tiene_permiso('documentos.analizar') then
    raise exception 'sin permiso para analizar'
      using errcode = '42501';
  end if;

  -- El analisis vigente anterior pasa al historial (ADR-25). Es append-only: no se
  -- borra nada, lo anterior queda referenciado.
  select id into v_analisis_anterior
    from analisis_documentos
   where documento_id = p_documento_id;

  if v_analisis_anterior is not null then
    insert into analisis_historial (
      documento_id, usuario_id, plantilla_id, plantilla_version, modelo,
      resumen_ejecutivo, riesgos, resumenes, creado_en
    )
    select
      documento_id, usuario_id, plantilla_id, plantilla_version, modelo,
      resumen_ejecutivo, riesgos, resumenes, now()
    from analisis_documentos
    where id = v_analisis_anterior;
  end if;

  -- Los bloques se reescriben: un analisis nuevo sobre el mismo documento tiene
  -- bloques nuevos. Se borran los anteriores porque cuelgan del analisis, no del
  -- historial (el historial guarda el resultado, no los bloques crudos).
  delete from bloques where documento_id = p_documento_id;

  insert into bloques (
    documento_id, usuario_id, indice, pagina_inicio, pagina_fin,
    resumen, datos_estructurados
  )
  select
    p_documento_id,
    v_usuario_id,
    (b ->> 'indice')::int,
    (b ->> 'pagina_inicio')::int,
    (b ->> 'pagina_fin')::int,
    b ->> 'resumen',
    coalesce(b -> 'datos_estructurados', '[]'::jsonb)
  from jsonb_array_elements(p_bloques) as b;

  -- El analisis vigente: se actualiza si ya habia uno, se inserta si no.
  insert into analisis_documentos (
    documento_id, usuario_id, plantilla_id, plantilla_version, modelo,
    total_bloques, resumen_ejecutivo, riesgos, resumenes
  )
  values (
    p_documento_id, v_usuario_id, p_plantilla_id, p_plantilla_version, p_modelo,
    p_total_bloques, p_resumen_ejecutivo, p_riesgos, p_resumenes
  )
  on conflict (documento_id) do update
    set plantilla_id      = excluded.plantilla_id,
        plantilla_version = excluded.plantilla_version,
        modelo            = excluded.modelo,
        total_bloques     = excluded.total_bloques,
        resumen_ejecutivo = excluded.resumen_ejecutivo,
        riesgos           = excluded.riesgos,
        resumenes         = excluded.resumenes,
        creado_en         = now()
  returning id into v_analisis_id;

  -- El historial apunta al analisis que lo sustituyo.
  if v_analisis_anterior is not null then
    update analisis_historial
       set reemplazado_por = v_analisis_id
     where documento_id = p_documento_id
       and reemplazado_por is null;
  end if;

  -- El documento pasa a `completado`: el pipeline finished.
  update documentos
     set estado = 'completado',
         error_mensaje = null,
         actualizado_en = now()
   where id = p_documento_id;

  -- El trabajo se cierra tambien (ADR-29, seccion 7.0). Lo abre HU-08 al
  -- iniciar el analisis (ADR-47): si todavia no existe, este `update` no toca
  -- filas y el analisis queda persistido igual.
  update trabajos
     set estado           = 'completado',
         progreso         = 100,
         paso_actual      = 'persistido',
         error_mensaje    = null,
         finalizado_en    = now(),
         duracion_ms      = case
                              when iniciado_en is not null
                                then extract(epoch from (now() - iniciado_en)) * 1000
                              else duracion_ms
                            end,
         ultimo_latido_en = now()
   where documento_id = p_documento_id
     and usuario_id = auth.uid()
     and eliminado_en is null
     and estado in ('en_cola', 'en_proceso');

  return v_analisis_id;
end;
$$;

revoke execute on function public.guardar_analisis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) from public;
revoke execute on function public.guardar_analisis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) from anon;
grant execute on function public.guardar_analisis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) to authenticated;

comment on function public.guardar_analisis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) is
  'Persiste el resultado del analisis en una sola transaccion: documento, bloques, analisis e historial. Cierra tambien el trabajo del documento si existe (ADR-29, ADR-47).';
