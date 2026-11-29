-- =============================================================================
-- 027 — El reanálisis con la plantilla vigente
--
-- HU-10 (T1). La RPC `abrir_trabajo` (migracion 022, ajustada en 026) no
-- puede abrir un reanálisis:
--
-- 1. rechaza los documentos en `completado`, que son justamente los que ya
--    se analizaron y se pueden reanalizar,
-- 2. crea el trabajo con `tipo = 'analisis'` fijo, y el reanálisis es un
--    trabajo con su propio tipo (CA-03),
-- 3. no mira si la plantilla vigente **cambio** desde el analisis original:
--    sin ese cambio no hay nada que reanalizar (SP-02).
--
-- Esta migracion agrega `abrir_reanalisis`, que si puede:
--
-- - Exige que el documento este **archivado** (`ruta_archivo` no nula): sin el
--   archivo en el bucket privado no hay reanálisis, hay que volver a subirlo
--   (SP-01).
-- - Exige que el documento este en `completado` —o en `error`, para poder
--   reintentar un reanálisis que fallo a mitad (SP-08)— y que **no** tenga
--   otro trabajo vivo: no se reananaliza un documento que ya se esta
--   analizando (SP-03).
-- - Comprueba que la plantilla que recibe siga **activa** y sea la de la
--   organizacion (CE-01), y que su version sea **distinta** de la del
--   analisis original (SP-02).
-- - Crea el trabajo con `tipo = 'reanalisis'` (CA-03) y deja el documento en
--   `en_proceso` (suposicion 9 de la HU).
--
-- La plantilla que se usa es la **vigente**: la que resuelve el caso de uso
-- con la misma regla que el analisis (`elegir_plantilla_activa`). Aqui se
-- comprueba que esa plantilla siga activa, para que un reanálisis no se
-- arranque contra una version que el cliente ya retiro.
--
-- **La persistencia del resultado no cambia.** La RPC `guardar_analisis`
-- (migracion 021) ya mueve el analisis anterior a `analisis_historial` y
-- actualiza el vigente en la misma transaccion (CA-02, CA-11), y ya cierra el
-- trabajo del documento. El reanálisis usa esa misma RPC: por eso el trabajo
-- anterior no se toca (CA-03) y el analisis anterior sigue vigente si algo
-- falla (CA-06).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- La funcion que abre el trabajo de reanálisis
--
-- Es `security definer` porque el trabajo se inserta en `trabajos`, que el
-- usuario no escribe directamente. Por eso **el permiso se comprueba aqui**,
-- no solo en el router (ADR-30, `SKILL.md` 6.1).
--
-- Los rechazos usan codigos de error que el adaptador traduce a la semantica
-- HTTP del caso de uso: 404 si el documento no es del actor, 409 si el
-- documento no se puede reanalizar y 422 si la plantilla no es la vigente.
-- -----------------------------------------------------------------------------
create or replace function public.abrir_reanalisis(
  p_documento_id      uuid,
  p_plantilla_id      uuid,
  p_plantilla_version integer
)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_documento public.documentos%rowtype;
  v_plantilla public.plantillas_extraccion%rowtype;
  v_analisis  public.analisis_documentos%rowtype;
  v_trabajo   public.trabajos%rowtype;
begin
  -- El permiso se comprueba dentro de la funcion (ADR-30).
  if auth.uid() is null or not security.usuario_tiene_permiso('documentos.analizar') then
    raise exception 'sin_permiso' using errcode = '42501';
  end if;

  -- El documento tiene que ser del usuario autenticado: el permiso de fila se
  -- comprueba aqui y no solo en la politica.
  select * into v_documento
    from public.documentos
   where id = p_documento_id
     and eliminado_en is null;
  if not found or v_documento.usuario_id <> auth.uid() then
    raise exception 'documento_no_encontrado' using errcode = 'P0002';
  end if;

  -- Sin el archivo archivado no hay reanálisis (SP-01).
  if v_documento.ruta_archivo is null then
    raise exception 'documento_no_archivado' using errcode = '23505';
  end if;

  -- Solo se reananaliza un documento que ya termino. `error` tambien se
  -- acepta: un reanálisis que fallo a mitad deja el documento en `error` y se
  -- puede reintentar (SP-08).
  if v_documento.estado not in ('completado', 'error') then
    raise exception 'documento_no_completado' using errcode = '23505';
  end if;

  -- Un documento, un trabajo vivo.
  if exists (
    select 1
      from public.trabajos
     where documento_id = p_documento_id
       and eliminado_en is null
       and estado in ('en_cola', 'en_proceso')
  ) then
    raise exception 'trabajo_activo' using errcode = '23505';
  end if;

  -- La plantilla tiene que ser la vigente: activa, con esa version, y de la
  -- organizacion del documento o del sistema (CE-01).
  select * into v_plantilla
    from public.plantillas_extraccion
   where id = p_plantilla_id
     and eliminado_en is null
     and activa
     and version = p_plantilla_version
     and (organizacion_id is null or organizacion_id = v_documento.organizacion_id);
  if not found then
    raise exception 'plantilla_no_activa' using errcode = 'P0802';
  end if;

  -- Sin analisis anterior no hay reanálisis: no hay contra que comparar
  -- (CA-12) ni version de plantilla que haya cambiado.
  select * into v_analisis
    from public.analisis_documentos
   where documento_id = p_documento_id;
  if not found then
    raise exception 'documento_sin_analisis' using errcode = '23505';
  end if;

  -- Si la plantilla no cambio, no hay nada que actualizar (SP-02).
  if v_analisis.plantilla_id = p_plantilla_id
     and v_analisis.plantilla_version = p_plantilla_version then
    raise exception 'plantilla_no_cambio' using errcode = '23505';
  end if;

  -- El trabajo del reanálisis: su propio tipo, su propio progreso y su propia
  -- bitacora (CA-03). El trabajo del analisis anterior no se toca.
  insert into public.trabajos(
    documento_id, usuario_id, tipo, estado, progreso, modo, ultimo_latido_en
  )
  values (
    p_documento_id, auth.uid(), 'reanalisis', 'en_cola', 0, 'navegador_local', now()
  )
  returning * into v_trabajo;

  -- El documento pasa a `en_proceso` durante el reanálisis y vuelve a
  -- `completado` cuando `guardar_analisis` lo persiste (suposicion 9).
  update public.documentos
     set estado = 'en_proceso',
         error_mensaje = null,
         actualizado_en = now()
   where id = p_documento_id;

  return to_jsonb(v_trabajo);
end;
$$;

revoke execute on function public.abrir_reanalisis(uuid, uuid, integer) from public;
revoke execute on function public.abrir_reanalisis(uuid, uuid, integer) from anon;
grant execute on function public.abrir_reanalisis(uuid, uuid, integer) to authenticated;

comment on function public.abrir_reanalisis(uuid, uuid, integer) is
  'Abre el trabajo de reanálisis de un documento archivado con la plantilla vigente (HU-10). Exige documento archivado, sin trabajo vivo, con analisis anterior y con la plantilla vigente distinta de la del analisis original. Crea el trabajo con tipo = ''reanalisis''.';
