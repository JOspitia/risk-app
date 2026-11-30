-- =============================================================================
-- 031 — Gestion del ciclo de vida de los riesgos (HU-13)
--
-- El resultado del analisis sigue siendo la evidencia original. Esta migracion
-- materializa sus hallazgos para asignarles estado, responsable y seguimiento,
-- conservando esos campos humanos al reanalizar un documento.
-- =============================================================================

create table public.riesgos (
  id uuid primary key default gen_random_uuid(),
  documento_id uuid not null references public.documentos(id) on delete cascade,
  analisis_id uuid references public.analisis_documentos(id) on delete set null,
  clave text not null,
  titulo text not null,
  descripcion text,
  confianza text,
  evidencia jsonb,
  datos jsonb not null default '{}'::jsonb,
  detectado_en_analisis boolean not null default true,
  estado text not null default 'abierta'
    check (estado in ('abierta', 'en_remediacion', 'pendiente_retest', 'pendiente_validacion', 'aceptada', 'cerrada')),
  responsable text,
  fecha_objetivo date,
  decision text check (decision is null or decision in ('aceptacion', 'excepcion')),
  decision_fecha date,
  notas text,
  creado_en timestamptz not null default now(),
  actualizado_en timestamptz not null default now(),
  unique (documento_id, clave)
);

create index riesgos_documento_estado_idx on public.riesgos (documento_id, estado);
create index riesgos_estado_fecha_idx on public.riesgos (estado, fecha_objetivo);
create index riesgos_datos_gin on public.riesgos using gin (datos jsonb_path_ops);

create table public.riesgo_historial (
  id uuid primary key default gen_random_uuid(),
  riesgo_id uuid not null references public.riesgos(id) on delete cascade,
  usuario_id uuid references auth.users(id) on delete set null,
  tipo text not null check (tipo in ('seguimiento', 'estado', 'decision', 'nota', 'asignacion')),
  nota text,
  estado_anterior text,
  estado_nuevo text,
  creado_en timestamptz not null default now()
);

create index riesgo_historial_riesgo_fecha_idx
  on public.riesgo_historial (riesgo_id, creado_en desc);

-- Materializa los analisis ya existentes para que el despliegue de HU-13 no
-- deje documentos historicos sin riesgos gestionables.
insert into public.riesgos (
  documento_id, analisis_id, clave, titulo, descripcion, confianza, evidencia, datos
)
select a.documento_id, a.id, r ->> 'clave', r ->> 'titulo', r ->> 'descripcion',
       r ->> 'confianza', r -> 'evidencia', coalesce(r -> 'datos', '{}'::jsonb)
  from public.analisis_documentos a
 cross join lateral jsonb_array_elements(
   case when jsonb_typeof(a.riesgos) = 'array' then a.riesgos else '[]'::jsonb end
 ) as r
 where nullif(btrim(r ->> 'clave'), '') is not null
   and nullif(btrim(r ->> 'titulo'), '') is not null
on conflict (documento_id, clave) do nothing;

alter table public.riesgos enable row level security;
alter table public.riesgos force row level security;
alter table public.riesgo_historial enable row level security;
alter table public.riesgo_historial force row level security;

create policy riesgos_lectura on public.riesgos
  for select to authenticated
  using (security.documento_visible(documento_id));

create policy riesgos_sin_escritura_directa on public.riesgos
  for all to authenticated
  using (false)
  with check (false);

create policy riesgo_historial_lectura on public.riesgo_historial
  for select to authenticated
  using (
    exists (
      select 1 from public.riesgos r
       where r.id = riesgo_id
         and security.documento_visible(r.documento_id)
    )
  );

create policy riesgo_historial_sin_escritura_directa on public.riesgo_historial
  for all to authenticated
  using (false)
  with check (false);

insert into public.permisos (clave, nombre, descripcion)
values ('riesgos.editar', 'Gestionar riesgos', 'Asignar responsables y gestionar el ciclo de vida de los riesgos visibles.')
on conflict (clave) do update
  set nombre = excluded.nombre,
      descripcion = excluded.descripcion;

insert into public.rol_permisos (rol, permiso)
values ('admin', 'riesgos.editar'), ('analista', 'riesgos.editar')
on conflict (rol, permiso) do nothing;

-- La gestion se escribe exclusivamente dentro de esta funcion, bajo el JWT
-- del usuario y con sus permisos efectivos. El historial es append-only.
create or replace function public.actualizar_gestion_riesgo(
  p_riesgo_id uuid,
  p_estado text,
  p_responsable text,
  p_fecha_objetivo date,
  p_decision text,
  p_decision_fecha date,
  p_notas text,
  p_nota_historial text
)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_riesgo public.riesgos%rowtype;
  v_estado_anterior text;
  v_decision_anterior text;
  v_decision_fecha_anterior date;
  v_responsable_anterior text;
  v_fecha_objetivo_anterior date;
begin
  if auth.uid() is null or not security.usuario_tiene_permiso('riesgos.editar') then
    raise exception 'sin_permiso_riesgos' using errcode = 'P0905';
  end if;

  select r.* into v_riesgo
    from public.riesgos r
    join public.documentos d on d.id = r.documento_id
   where r.id = p_riesgo_id
     and d.eliminado_en is null
     and security.documento_visible(d.id);
  if not found then
    raise exception 'riesgo_no_encontrado' using errcode = 'P0002';
  end if;

  if p_estado not in ('abierta', 'en_remediacion', 'pendiente_retest', 'pendiente_validacion', 'aceptada', 'cerrada') then
    raise exception 'estado_riesgo_invalido' using errcode = 'P0900';
  end if;
  if p_estado = 'cerrada'
     and nullif(btrim(coalesce(p_nota_historial, p_notas)), '') is null then
    raise exception 'cierre_sin_validacion' using errcode = 'P0901';
  end if;
  if p_estado = 'aceptada'
     and (p_decision is null or p_decision not in ('aceptacion', 'excepcion') or p_decision_fecha is null) then
    raise exception 'aceptacion_incompleta' using errcode = 'P0902';
  end if;
  v_estado_anterior := v_riesgo.estado;
  v_decision_anterior := v_riesgo.decision;
  v_decision_fecha_anterior := v_riesgo.decision_fecha;
  v_responsable_anterior := v_riesgo.responsable;
  v_fecha_objetivo_anterior := v_riesgo.fecha_objetivo;
  update public.riesgos
     set estado = p_estado,
         responsable = nullif(btrim(p_responsable), ''),
         fecha_objetivo = p_fecha_objetivo,
         decision = p_decision,
         decision_fecha = p_decision_fecha,
         notas = p_notas,
         actualizado_en = now()
   where id = p_riesgo_id
   returning * into v_riesgo;

  if v_estado_anterior is distinct from p_estado then
    insert into public.riesgo_historial (
      riesgo_id, usuario_id, tipo, nota, estado_anterior, estado_nuevo
    ) values (
      p_riesgo_id, auth.uid(), 'estado', coalesce(p_nota_historial, p_notas),
      v_estado_anterior, p_estado
    );
  end if;
  if v_decision_anterior is distinct from p_decision
     or v_decision_fecha_anterior is distinct from p_decision_fecha then
    insert into public.riesgo_historial (riesgo_id, usuario_id, tipo, nota)
    values (p_riesgo_id, auth.uid(), 'decision', p_nota_historial);
  end if;
  if v_responsable_anterior is distinct from nullif(btrim(p_responsable), '')
     or v_fecha_objetivo_anterior is distinct from p_fecha_objetivo then
    insert into public.riesgo_historial (riesgo_id, usuario_id, tipo, nota)
    values (p_riesgo_id, auth.uid(), 'asignacion', p_nota_historial);
  end if;
  if v_estado_anterior is not distinct from p_estado
     and v_decision_anterior is not distinct from p_decision
     and v_decision_fecha_anterior is not distinct from p_decision_fecha
     and v_responsable_anterior is not distinct from nullif(btrim(p_responsable), '')
     and v_fecha_objetivo_anterior is not distinct from p_fecha_objetivo then
    insert into public.riesgo_historial (riesgo_id, usuario_id, tipo, nota)
    values (p_riesgo_id, auth.uid(), 'nota', p_nota_historial);
  end if;

  return to_jsonb(v_riesgo);
end;
$$;

revoke execute on function public.actualizar_gestion_riesgo(uuid, text, text, date, text, date, text, text) from public;
revoke execute on function public.actualizar_gestion_riesgo(uuid, text, text, date, text, date, text, text) from anon;
grant execute on function public.actualizar_gestion_riesgo(uuid, text, text, date, text, date, text, text) to authenticated;

create or replace function public.registrar_riesgo_seguimiento(p_riesgo_id uuid, p_nota text)
returns jsonb
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_historial public.riesgo_historial%rowtype;
begin
  if auth.uid() is null or not security.usuario_tiene_permiso('riesgos.editar') then
    raise exception 'sin_permiso_riesgos' using errcode = 'P0905';
  end if;
  if nullif(btrim(p_nota), '') is null then
    raise exception 'seguimiento_sin_nota' using errcode = 'P0904';
  end if;
  if not exists (
    select 1 from public.riesgos r
    join public.documentos d on d.id = r.documento_id
    where r.id = p_riesgo_id and d.eliminado_en is null
      and security.documento_visible(d.id)
  ) then
    raise exception 'riesgo_no_encontrado' using errcode = 'P0002';
  end if;
  insert into public.riesgo_historial (riesgo_id, usuario_id, tipo, nota)
  values (p_riesgo_id, auth.uid(), 'seguimiento', btrim(p_nota))
  returning * into v_historial;
  return to_jsonb(v_historial);
end;
$$;

revoke execute on function public.registrar_riesgo_seguimiento(uuid, text) from public;
revoke execute on function public.registrar_riesgo_seguimiento(uuid, text) from anon;
grant execute on function public.registrar_riesgo_seguimiento(uuid, text) to authenticated;

-- Extiende la persistencia atomica vigente. El cuerpo conserva el contrato de
-- 021 y agrega el upsert de hallazgos; al conflicto solo se actualizan datos
-- extraidos, nunca los campos humanos de gestion.
create or replace function public.guardar_analisis(
  p_documento_id uuid,
  p_plantilla_id uuid,
  p_plantilla_version integer,
  p_modelo text,
  p_total_bloques integer,
  p_resumen_ejecutivo text,
  p_riesgos jsonb,
  p_resumenes jsonb,
  p_bloques jsonb
)
returns uuid
language plpgsql
security definer
set search_path to 'public', 'security'
set row_security to 'off'
as $$
declare
  v_usuario_id uuid;
  v_analisis_id uuid;
  v_analisis_anterior uuid;
begin
  select d.usuario_id into v_usuario_id
    from public.documentos d
   where d.id = p_documento_id
     and d.eliminado_en is null
     and d.usuario_id = auth.uid();
  if v_usuario_id is null then
    raise exception 'documento no encontrado o no pertenece al usuario' using errcode = 'P0002';
  end if;
  if not security.usuario_tiene_permiso('documentos.analizar') then
    raise exception 'sin permiso para analizar' using errcode = '42501';
  end if;

  select id into v_analisis_anterior
    from public.analisis_documentos
   where documento_id = p_documento_id;
  if v_analisis_anterior is not null then
    insert into public.analisis_historial (
      documento_id, usuario_id, plantilla_id, plantilla_version, modelo,
      resumen_ejecutivo, riesgos, resumenes, creado_en
    )
    select documento_id, usuario_id, plantilla_id, plantilla_version, modelo,
           resumen_ejecutivo, riesgos, resumenes, now()
      from public.analisis_documentos
     where id = v_analisis_anterior;
  end if;

  delete from public.bloques where documento_id = p_documento_id;
  insert into public.bloques (
    documento_id, usuario_id, indice, pagina_inicio, pagina_fin, resumen, datos_estructurados
  )
  select p_documento_id, v_usuario_id, (b ->> 'indice')::int,
         (b ->> 'pagina_inicio')::int, (b ->> 'pagina_fin')::int,
         b ->> 'resumen', coalesce(b -> 'datos_estructurados', '[]'::jsonb)
    from jsonb_array_elements(p_bloques) as b;

  insert into public.analisis_documentos (
    documento_id, usuario_id, plantilla_id, plantilla_version, modelo,
    total_bloques, resumen_ejecutivo, riesgos, resumenes
  ) values (
    p_documento_id, v_usuario_id, p_plantilla_id, p_plantilla_version, p_modelo,
    p_total_bloques, p_resumen_ejecutivo, p_riesgos, p_resumenes
  )
  on conflict (documento_id) do update
    set plantilla_id = excluded.plantilla_id,
        plantilla_version = excluded.plantilla_version,
        modelo = excluded.modelo,
        total_bloques = excluded.total_bloques,
        resumen_ejecutivo = excluded.resumen_ejecutivo,
        riesgos = excluded.riesgos,
        resumenes = excluded.resumenes,
        creado_en = now()
  returning id into v_analisis_id;

  if v_analisis_anterior is not null then
    update public.analisis_historial
       set reemplazado_por = v_analisis_id
     where documento_id = p_documento_id
       and reemplazado_por is null;
  end if;

  insert into public.riesgos (
    documento_id, analisis_id, clave, titulo, descripcion, confianza, evidencia, datos,
    detectado_en_analisis
  )
  select p_documento_id, v_analisis_id, r ->> 'clave', r ->> 'titulo',
         r ->> 'descripcion', r ->> 'confianza', r -> 'evidencia',
         coalesce(r -> 'datos', '{}'::jsonb), true
    from jsonb_array_elements(p_riesgos) as r
  on conflict (documento_id, clave) do update
    set analisis_id = excluded.analisis_id,
        titulo = excluded.titulo,
        descripcion = excluded.descripcion,
        confianza = excluded.confianza,
        evidencia = excluded.evidencia,
        datos = excluded.datos,
        detectado_en_analisis = true,
        actualizado_en = now();

  update public.riesgos
     set detectado_en_analisis = false,
         actualizado_en = now()
   where documento_id = p_documento_id
     and not (clave = any(array(
       select r ->> 'clave' from jsonb_array_elements(p_riesgos) as r
     )));

  update public.documentos
     set estado = 'completado', error_mensaje = null, actualizado_en = now()
   where id = p_documento_id;
  update public.trabajos
     set estado = 'completado', progreso = 100, paso_actual = 'persistido',
         error_mensaje = null, finalizado_en = now(),
         duracion_ms = case when iniciado_en is not null
           then extract(epoch from (now() - iniciado_en)) * 1000 else duracion_ms end,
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

comment on table public.riesgos is 'Hallazgos gestionables materializados desde el analisis vigente (HU-13).';
comment on table public.riesgo_historial is 'Bitacora append-only de gestion humana de cada riesgo (HU-13).';
comment on function public.guardar_analisis(uuid, uuid, integer, text, integer, text, jsonb, jsonb, jsonb) is
  'Persiste el analisis y sincroniza los riesgos sin sobrescribir sus campos de gestion (HU-13).';
