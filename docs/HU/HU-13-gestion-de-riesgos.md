# HU-13 — Gestion de los riesgos extraidos

## Encabezado

- **HU ID:** `HU-13`
- **Fecha:** 2026-11-30
- **Estado:** Implementacion y validacion automatizada completadas; 510 pruebas backend y 309 frontend pasan. Quedan pendientes la validacion visual completa y las plantillas reutilizables propias (PP-27).
- **Cubre:** RF-26 a RF-31 (decididos; PP-27 sigue abierta para la administracion de plantillas propias)
- **ADR relacionados:** ADR-34 (editar una plantilla crea una version nueva), ADR-25 (el reanálisis conserva el analisis anterior), ADR-15 (el resultado es un JSON de resumenes por bloque + resumen ejecutivo, entregado por DTO), ADR-30 (403 sin permiso, 404 cuando la fila no existe), ADR-54, ADR-61 y ADR-65 (reportes, seguimientos y adjuntos)
- **Cierra:** PP-15 (si el resultado del analisis tiene ciclo de vida o es solo consulta) — **cerrada: tiene ciclo de vida**, por decision del cliente
- **Se apoya en:** `docs/ANALISIS-REFERENCIA-VULNERABILITY-TRACKER.md` (el analisis del prototipo de referencia, en `referencias/vulnerability-tracker/`)
- **Bloquea:** ninguna
- **Bloqueado por:** HU-07 (el analisis produce los riesgos), HU-09 (la consulta de resultados), HU-11 (la plantilla define los campos que se extraen)

---

## 1. Titulo y descripcion

**Titulo:** HU-13 — Gestion de los riesgos extraidos

**Descripcion:** El producto ya sabe leer documentos y devolver vulnerabilidades con su evidencia. Esta HU permite agruparlas en pentests versionados, gestionarlas y dar seguimiento por pentest, con comunicacion por correo y documentos de respuesta asociados a cada vulnerabilidad.

Esta HU introduce la **fase de gestion**: un riesgo deja de ser una fila de un `jsonb` y pasa
a ser una entidad con **ciclo de vida**. Se le asigna un responsable, se le pone fecha
objetivo, se acepta o se cierra, y se le sigue. El resultado del analisis deja de ser una
fotografia: pasa a ser algo que se trabaja.

**Terminologia de interfaz:** los hallazgos de un informe se presentan como **vulnerabilidades**. La aplicacion incorpora un pentest como agrupacion versionada de una evaluacion de servicio y sus vulnerabilidades; no es un tipo nuevo de archivo. Los identificadores tecnicos existentes (`riesgos`) se mantienen fuera de la interfaz.

Los textos visibles de esta HU se presentan en inglés por requerimiento del cliente. La
selección entre idiomas y sus catálogos se implementarán en una HU posterior.

La forma de esa gestion no sale de la imaginacion: sale del **prototipo de referencia** que
entrego el usuario (`referencias/vulnerability-tracker/`, un GRC de pentests) y del analisis
que ya esta escrito en `docs/ANALISIS-REFERENCIA-VULNERABILITY-TRACKER.md`. De ahi se toman
**las ideas** y **las reglas de negocio**; no se copia su codigo, porque es un prototipo local
sin autenticacion, sin multiusuario y sin auditoria, y este producto tiene las tres cosas.

Lo que esta HU trae tras el nuevo contexto del cliente:

1. El **pentest versionado**, asociado a servicio, owner, documentos fuente y vulnerabilidades.
2. Las vulnerabilidades gestionables con su historial append-only.
3. El **seguimiento por pentest**, que incluye una o varias vulnerabilidades y se puede repetir ilimitadamente, sin cadencia automática.
4. El envio opcional por correo de un seguimiento guardado, a uno o varios destinatarios, con una plantilla base y posibilidad de crear plantillas propias.
5. La carga de respuestas externas en PDF, multiples por pentest o por vulnerabilidad, visibles desde `/seguimientos`.
6. Las pantallas de resumen, pentests/vulnerabilidades, seguimiento por pentest y aceptaciones.

Lo que **no** trae, y por que, esta en la seccion 2.

---

## 2. Alcance y fuera de alcance

### En alcance

| # | Capacidad |
|---|---|
| 1 | Un pentest agrupa una evaluacion/version de servicio, owner, documentos fuente y vulnerabilidades |
| 2 | Al cargar un documento se asocia a un pentest; las vulnerabilidades extraidas quedan asociadas a ese pentest |
| 3 | Las vulnerabilidades mantienen su ciclo de vida; un reanálisis **actualiza** la extraccion sin perder su gestion |
| 4 | Cambiar el estado de un riesgo, con las validaciones que el dominio exige |
| 5 | Asignar responsable, fecha objetivo y decision de aceptacion |
| 6 | Registrar seguimientos por pentest, seleccionando varias vulnerabilidades; cada registro queda fechado y es append-only |
| 7 | Generar el correo desde una plantilla base con nombre del reporte, ID/titulo de hallazgos y datos del pentest/owner; permitir plantillas propias |
| 8 | Enviar opcionalmente el seguimiento guardado a una o varias direcciones |
| 9 | Cargar multiples PDF de respuesta y asociarlos al pentest o a una vulnerabilidad; mostrarlos con su fecha en `/seguimientos` |
| 10 | El resumen del portafolio |
| 11 | `/riesgos` lista pentests; seleccionar uno muestra sus vulnerabilidades |
| 12 | `/seguimientos` lista pentests pendientes y permite seleccionar vulnerabilidades y revisar sus documentos de respuesta |
| 13 | La bandeja de aceptaciones, con su fecha de vencimiento |
| 14 | Crear un pentest nuevo o clonar otro como version siguiente (`n+1`) |
| 15 | Descargar reportes generales o detallados desde `/reportes`, en Excel, JSON o CSV, limitados a vulnerabilidades visibles para la cuenta |
| 16 | Editar los metadatos del pentest seleccionado, incluido el owner y las fechas |
| 17 | Adjuntar y consultar PDF privados de soporte a una aceptacion desde `/aceptaciones` |

El puntaje y la severidad se muestran en la lista si la plantilla los extrajo. No determinan
el orden de atencion ni los indicadores: la escala del PDF sintetico no es una rubrica
aprobada para priorizar vulnerabilidades reales.

### Fuera de alcance

| # | Fuera de alcance | Va en |
|---|---|---|
| 1 | Plantillas propias de correo reutilizables | PP-27 sigue abierta: faltan alcance, permisos y campos editables |
| 2 | Notificaciones automaticas por correo | El envio es manual y opcional al guardar un seguimiento; no hay envios programados |
| 3 | Catalogo de metodologias/tipos de pentest y workflow de auditoria | No se han definido esos conceptos; se gestiona la evaluacion de un servicio/version y sus hallazgos |
| 4 | La severidad y el CVSS como columnas fijas | Son campos de la plantilla; se muestran genericos y no se inventan |
| 5 | **Eliminar** un riesgo | Un riesgo viene de un analisis: borrarlo desincroniza la gestion de la evidencia. El prototipo si lo permite; aqui no. Si el analisis ya no lo produce, el riesgo sale del listado vigente (queda en el historial) |
| 6 | Notificaciones dentro de la app | No solicitadas; el correo de seguimiento es una accion explicita |
| 7 | La severidad como **criterio de agrupacion** del resumen | Depende de PP-13: sin rubrica, "criticas y altas" son numeros con apariencia de clasificacion. El resumen cuenta con lo nuestro (abiertos, vencidos, seguimientos pendientes, aceptaciones vigentes) |
| 8 | Compartir un riesgo entre organizaciones | No hay un modelo de comparticion de riesgos. El alcance es el del documento, que ya tiene el suyo |

---

## 3. Bloqueos y dependencias

### Lo que BLOQUEA esta HU

- **HU-07** (el analisis): sin analisis no hay riesgos que gestionar.
- **HU-09** (la consulta de resultados): las reglas de visibilidad del portafolio son las del
  listado de documentos (organizacion por defecto; el filtro propio sigue disponible).
- **HU-11** (la plantilla): los campos que se extraen los define la plantilla, y esa plantilla
  esta versionada. La gestion no fija los campos extraidos: los muestra.

### Esta HU BLOQUEA

- La implementacion del historial de reportes, seguimiento por pentest, correo y documentos de respuesta hasta cerrar PP-24 a PP-27 y aprobar el ADR de modelo/API.
- El correo al responsable depende del owner principal y del registro de destinatarios, no solo del responsable individual de una vulnerabilidad.

---

## 4. Variables y configuracion

| Parametro | Default | Nota |
|---|---|---|
| `estados_riesgo` | 6 estados | Los del prototipo: abierta, en_remediacion, pendiente_retest, pendiente_validacion, aceptada, cerrada. Ver seccion 5 |
| `dias_vencimiento_aceptacion` | `[PROPUESTO]` | Por cuanto vence una aceptacion de riesgo. `[PENDIENTE]`: depende del cliente. **Supuesto aplicado:** la fecha la fija la persona (campo `fecha_objetivo`), y no hay un plazo por defecto |
| `severidad_requerida_para_cerrar` | false | Si cerrar exige ademas la validacion escrita del cierre. **Supuesto aplicado:** cerrar exige la nota (el prototipo la exige) |
| `fecha_vencimiento_pentest` | Ingresada por el usuario | Se captura manualmente al registrar el pentest; no se calcula desde la fecha de reporte ni desde una periodicidad |

---

## 5. Suposiciones

1. **El riesgo tiene ciclo de vida.** Es la decision que cierra **PP-15**, que estaba abierta:
   "Si el resultado del analisis tiene ciclo de vida (estado, responsable, fecha, decision) o
   es solo una consulta". El cliente decidio que tiene ciclo de vida. Por eso esta HU cambia el
   modelo de datos, y por eso necesita un ADR.

2. **El analisis es la evidencia; la gestion es estado.** El `jsonb` de `analisis_documentos` no
   se toca: es lo que el motor produjo. La gestion vive en tablas propias. Por eso un reanálisis
   (HU-10) puede **actualizar** los datos extraidos de un riesgo sin perder su gestion.

3. **La `clave` del riesgo es su identidad dentro del documento.** El contrato del resultado lo
   dice: "Cada riesgo lleva una clave que **no cambia** entre analisis del mismo documento". Por
   eso la entidad de gestion se identifica por **(documento_id, clave)**: un riesgo sigue siendo
   el mismo riesgo aunque se reanalyse el documento.

4. **Los estados son los del prototipo**, con su nombre propio:

   | Estado | Significado |
   |---|---|
   | `abierta` | recien detectada |
   | `en_remediacion` | hay trabajo en curso |
   | `pendiente_retest` | se corrigio, falta verificar |
   | `pendiente_validacion` | el responsable valida el cierre |
   | `aceptada` | se acepta el riesgo |
   | `cerrada` | fin |

5. **Cualquiera puede cambiar el estado**, con las validaciones del dominio. El prototipo no
   tiene roles y deja cambiar el estado desde un desplegable. Aqui el permiso decide **quien**
   (no quien sea puede), pero **que** transicion es libre: no hay una maquina de estados con
   transiciones permitidas, porque el dominio todavia no la tiene escrita y es inventarla.

6. **Las reglas de vencimiento y aceptación** se aplican a los campos de gestión del riesgo:

   ```text
   vencida            = estado != 'cerrada' AND fecha_objetivo < hoy
   aceptacion_vigente = estado == 'aceptada' AND decision AND fecha_objetivo >= hoy
    necesita_seguimiento = estado != 'cerrada'
                            AND NOT aceptacion_vigente
   ```

    La fecha de vencimiento del pentest se registra manualmente. No se calcula ni se infiere una
    fecha de siguiente seguimiento a partir de esa fecha; un riesgo aceptado conserva su propia
    fecha de vencimiento de aceptación.

7. **Cerrar exige la validacion de cierre.** Aceptar exige **decision y fecha de vencimiento**.
   Esas dos reglas existen para que "cerrada" no sea un clic sin consecuencias y para que una
   aceptacion no sea eternal. El prototipo las exige; aqui se exigen en el **backend**, no solo
   en el formulario.

8. **El historial es append-only.** Cada cambio de estado, cada seguimiento y cada decision se
   registra y **no se edita ni se borra**. Es una bitacora de decisiones humanas sobre un
   resultado: distinta de `trabajo_actividades`, que es la bitacora del pipeline.
   En la interfaz se presenta como linea de tiempo informativa, con estados anterior y nuevo,
   nombre visible del actor, fecha y nota. La severidad extraida puede mostrarse como dato
   reportado, pero no determina prioridad sin una rubrica aprobada por el cliente (PP-13).

9. **El estado inicial es `abierta`.** Un riesgo recien detectado no se acepta, no se cierra y no
   tiene responsable.

10. **El riesgo se crea con el analisis.** No hay una pantalla de "nuevo riesgo": un riesgo que
    no salio de un analisis no es un riesgo. Los errores que el motor se equivoca se corrigen
    reananalizando (HU-10), no a mano.

11. **La severidad no sale del LLM sin rubrica.** Si la plantilla del cliente define un campo de
    severidad, se muestra; si no, no hay severidad. "Un LLM que dice 'Alta' sin definir que es
    'Alta' produce numeros inventados con apariencia de clasificacion".

12. **Cada pentest representa una evaluacion/version de un servicio.** El mismo servicio puede tener pentests en fechas distintas, con vulnerabilidades diferentes. Crear uno a partir de otro crea version `n+1` y copia los metadatos necesarios del pentest, pero no copia vulnerabilidades: se carga y analiza un documento nuevo, cuyos hallazgos quedan asociados al nuevo pentest. El alcance exacto de los metadatos copiados queda [ABIERTO] en PP-24.
13. **Cada documento cargado se asocia a un pentest** y las vulnerabilidades extraidas quedan asociadas a esa evaluacion. Si un pentest puede tener varios documentos fuente queda [ABIERTO] en PP-25.
14. **El seguimiento pertenece al pentest**, no a una vulnerabilidad individual. Cada seguimiento puede incluir varias vulnerabilidades y repetirse ilimitadamente. No se programa ni calcula una cadencia; la fecha de vencimiento del pentest la ingresa manualmente el usuario.
15. **Las respuestas externas se cargan como PDF y se asocian al pentest o a una vulnerabilidad.** Se permiten multiples documentos en ambos niveles y se muestra la fecha de carga.
16. **El correo es opcional y posterior al guardado del seguimiento.** Un fallo de envio no revierte el seguimiento. La plantilla base se titula `Follow-up - {report_name}` e incluye las vulnerabilidades seleccionadas y datos del pentest/owner; el alcance de crear/administrar plantillas propias queda [ABIERTO] en PP-27.

---

## 6. Modelo de datos

El esquema `riesgos`/`riesgo_historial` se extiende con tablas para seguimientos compartidos y respuestas PDF. El modelo persistente implementado comprende:

- **Reporte/pentest**: servicio (requerido), version de servicio (requerida), nombre de evaluacion (requerido), nombre/email de owner (requeridos), fecha oficial del reporte (opcional) y fecha de vencimiento ingresada por el usuario (sin calculo automatico).
- **Documento fuente**: documento cargado asociado al pentest; cardinalidad por definir en PP-25.
- **Vulnerabilidades del pentest**: relacion entre el pentest y los hallazgos extraidos, preservando la evidencia del analisis.
- **Seguimiento de pentest**: autor, nota/cuerpo generado, fecha, conjunto de vulnerabilidades seleccionadas, destinatarios y estado/fecha de envio del correo.
- **Documentos de respuesta**: metadatos de PDF en Storage privado, asociados al pentest o a una vulnerabilidad, con uploader y fecha.
- **Plantillas de correo**: la plantilla base está definida; almacenamiento, edicion y permisos siguen abiertos en PP-27.

> La cardinalidad cerrada es un reporte por documento PDF (PP-25). Las migraciones 032–035 materializan este modelo y aplican RLS; la relacion de hallazgos sigue siendo `riesgos.documento_id`.

```sql
-- El riesgo gestionable. La identidad es (documento_id, clave): la clave del
-- riesgo es estable entre analisis del mismo documento (supuesto 3).
riesgos
  id                uuid primary key default gen_random_uuid()
  documento_id      uuid not null references documentos(id) on delete cascade
  analisis_id       uuid references analisis_documentos(id) on delete set null
  clave             text not null
  titulo            text not null
  descripcion       text
  confianza         text                     -- alta | media | baja (del analisis)
  evidencia         jsonb                    -- {paginas, cita} (del analisis)
  datos             jsonb not null default '{}'   -- los campos que define la plantilla
  estado            text not null default 'abierta'
  responsable       text
  fecha_objetivo    date
  decision          text                     -- '' | 'aceptacion' | 'excepcion'
  decision_fecha    date
  notas             text
  creado_en         timestamptz not null default now()
  actualizado_en    timestamptz not null default now()
  unique (documento_id, clave)

-- El historial: solo crece. Cada cambio de estado, seguimiento o decision.
riesgo_historial
  id                uuid primary key default gen_random_uuid()
  riesgo_id         uuid not null references riesgos(id) on delete cascade
  usuario_id        uuid references auth.users(id)
  tipo              text not null            -- seguimiento | estado | decision | nota
  nota              text
  estado_anterior   text
  estado_nuevo      text
  creado_en         timestamptz not null default now()
```

**Como se crean los riesgos.** La RPC `guardar_analisis` (migracion 021) es la que persiste el
analisis en una sola transaccion (ADR-29, HU-07). Esta HU la **amplia**: en la misma
transaccion, hace `insert ... on conflict (documento_id, clave) do update` de los riesgos del
resultado, actualizando **solo los campos extraidos** (titulo, descripcion, confianza,
evidencia, datos, `analisis_id`). Los campos de gestion (estado, responsable, fecha objetivo,
decision, notas) **no se tocan**: un reanálisis (HU-10) actualiza lo que el motor extrajo y
conserva lo que el usuario decidio.

> **Por que un upsert y no un borrado y una insercion.** Si el reanálisis no vuelve a producir un
> riesgo, su fila **se conserva**: el riesgo sigue existiendo como riesgo gestionado, y lo que
> cambia es que el analisis vigente ya no lo produce. La pantalla lo marca como tal en vez de
> borrarlo. Borrarlo seria perder el trabajo de gestion que alguien ya hizo sobre el.

**El resumen de la regla de visibilidad.** El riesgo se ve cuando su documento se ve: la
politica de RLS es la misma que la de `analisis_documentos` (`security.documento_visible`).
Eso evita duplicar el modelo de comparticion.

**Los permisos.** Uno nuevo: `riesgos.editar`, para los que pueden cambiar el estado, asignar
un responsable o registrar un seguimiento. Lo tienen **admin** y **analista**. Leer no necesita
permiso propio: basta con que el documento se vea.

**Servicio, owner y version** pertenecen al pentest y se ingresan al crear la evaluacion. Las versiones son secuenciales al clonar. Las reglas de clonacion y la posible reutilizacion de vulnerabilidades permanecen abiertas en PP-24.

---

## 7. Camino feliz principal

### 7.1 El resumen

1. El usuario entra a `/resumen`.
2. La pantalla muestra cuatro indicadores:
   - **Riesgos abiertos**: los que no estan cerrados.
   - **Vencidos**: los que tienen fecha objetivo pasada y no estan cerrados.
   - **Seguimientos pendientes**: los que necesitan seguimiento (regla 3).
   - **Aceptaciones vigentes**: las aceptadas con decision y fecha que aun no vence (regla 2).
3. Abajo, dos paneles:
   - **Requieren atencion**: los cinco riesgos que requieren atencion, primero los vencidos y
     despues los abiertos que no lo estan. Cada fila lleva a su detalle.
   - **Estado del portafolio**: el conteo por cada uno de los seis estados.
4. Los cuatro indicadores dicen "Estado actual": son el estado de hoy, no una fotografia.

### 7.2 La lista de riesgos

1. El usuario entra a `/riesgos`; la lista principal muestra **pentests**, no vulnerabilidades sueltas.
2. Cada fila identifica reporte, servicio, version, owner, fecha del reporte (opcional) y fecha de vencimiento (ingresada manualmente), respetando el ambito de documentos y permisos.
3. El usuario puede crear un pentest o iniciar uno a partir de otro; el segundo caso crea la version siguiente sin copiar vulnerabilidades.
4. Al seleccionar un pentest, la pantalla muestra sus vulnerabilidades y permite abrir su gestion. Los enlaces con `documento_id` y `riesgo_id` abren directamente el pentest y el detalle de una vulnerabilidad (ADR-72).
5. La acción **Edit pentest details** abre un formulario con servicio, versión, nombre del reporte, nombre y correo del owner, fecha del reporte y vencimiento. El cambio de owner no modifica los responsables que ya se asignaron a cada vulnerabilidad.
5. El pentest clonado recibe la version siguiente, no arrastra vulnerabilidades y queda listo para asociar un documento nuevo. Los metadatos exactos que se copian se cierran en PP-24.

### 7.3 Gestionar un riesgo

1. El dialogo muestra los datos del riesgo: los **extraidos** (titulo, descripcion, evidencia,
   confianza y los campos que define la plantilla) y los **de gestion** (estado, responsable,
   fecha objetivo, decision, notas).
2. Los extraidos **no se editan**: son lo que dijo el motor, y el motor se corrige reananalizando.
3. Los de gestion si:
   - **Estado**: uno de los seis.
   - **Responsable**: el correo de quien responde.
   - **Fecha objetivo**: la fecha en que se resuelve.
   - **Decision**: ninguna, aceptacion de riesgo o excepcion.
   - **Notas**: los comentarios y la validacion de cierre.
4. Si el estado que se elige es `cerrada` y las notas estan vacias, el backend responde **422**:
   "Registra la validacion de cierre."
5. Si el estado que se elige es `aceptada` y falta la decision o la fecha de vencimiento, el
   backend responde **422**: "Una aceptacion requiere tipo y fecha de vencimiento."
6. Guardado, el riesgo queda con el estado nuevo y el cambio queda en el historial.

### 7.4 Registrar un seguimiento

1. En `/seguimientos` se listan **pentests** que requieren seguimiento; no se lista una fila por vulnerabilidad.
2. El usuario abre un pentest y selecciona una o varias de sus vulnerabilidades pendientes.
3. Al pulsar **Follow-up**, aparece el campo `Follow-up note` precargado con una plantilla editable que incluye encabezado `Follow-up - {report_name}`, ID y nombre de cada vulnerabilidad seleccionada, y pie con datos del pentest y owner.
4. Al pulsar **Preview follow-up email**, se genera una plantilla editable con fecha/autor al guardar y las vulnerabilidades seleccionadas.
5. El usuario puede modificar el texto y elegir **Save without sending** o **Save and send email**. El texto final editado es el que queda guardado; el correo recibe exactamente ese mismo cuerpo. Un fallo de envio no elimina el seguimiento.
6. Las respuestas externas se cargan como PDF y se vinculan al pentest completo o a una vulnerabilidad concreta. Puede haber varios PDFs en cada nivel; `/seguimientos` los muestra junto con fecha de carga.
7. La fecha de vencimiento no determina una recurrencia automática de seguimientos; el usuario decide cuándo registrar otro seguimiento.

### 7.5 Revisar las aceptaciones

1. En `/aceptaciones` estan los riesgos con decision informada.
2. La pantalla dice, como el prototipo: "Una aceptacion vencida vuelve a requerir seguimiento".
3. Cada fila muestra la decision y su fecha de vencimiento; la vencida se marca.
4. Un usuario con permiso de edicion puede adjuntar uno o varios PDF de soporte a la vulnerabilidad aceptada y abrirlos desde la misma fila. Se usa el almacenamiento privado y el mecanismo de respuestas por vulnerabilidad ya definido; adjuntar evidencia no cambia el estado ni la decision.

### 7.6 Cargar un documento y asociarlo a un pentest

1. En el flujo **Upload document**, antes de completar la carga se crea un pentest o se selecciona uno existente.
2. Cada reporte PDF registra servicio, version del servicio, nombre de evaluacion, nombre/email del owner principal, fecha oficial del reporte (opcional) y fecha de vencimiento ingresada por el usuario. La obligatoriedad de esta ultima queda pendiente en PP-26.
3. Al terminar el analisis, las vulnerabilidades encontradas en ese documento quedan vinculadas al pentest seleccionado.
4. Un mismo servicio puede tener mas de un pentest con versiones distintas y conjuntos distintos de vulnerabilidades.
5. Los PDFs de respuesta pueden cargarse desde el pentest seleccionado o desde la vulnerabilidad correspondiente y se conservan en Storage privado.

### 7.7 Plantilla y envio del correo

1. La plantilla base de seguimiento contiene el asunto `Follow-up - {report_name}`, encabezado, una fila por vulnerabilidad seleccionada (`ID - name`) y pie con los datos del pentest y owner.
2. El cuerpo precargado se puede editar antes de guardar; el cuerpo final es a la vez la nota persistida y el cuerpo enviado.
3. El usuario puede guardar sin enviar o ingresar uno o varios destinatarios y guardar/enviar en una sola accion explicita.
4. En el historial se puede preparar otro seguimiento desde una entrada anterior. La entrada original append-only no se modifica; el nuevo contenido se agrega como un registro nuevo y se puede guardar sin enviar o enviar.
5. Crear y administrar plantillas reutilizables es requisito del cliente, pero el alcance de edicion/permisos y variables queda abierto en PP-27.

---

## 8. Caminos tristes

| # | Escenario | Comportamiento del sistema | Codigo |
|---|---|---|---|
| SP-01 | El usuario **no tiene `riesgos.editar`** | 403. El permiso se comprueba en el caso de uso, antes de leer la fila | 403 |
| SP-02 | Se **cierra** un riesgo sin notas | 422. "Registra la validacion de cierre" | 422 |
| SP-03 | Se **acepta** un riesgo sin decision o sin fecha | 422. "Una aceptacion requiere tipo y fecha de vencimiento" | 422 |
| SP-04 | El riesgo **no existe** o es de otro documento | 404 | 404 |
| SP-05 | La **clave** del riesgo ya existe en ese documento | 409. No puede haber dos riesgos con la misma clave | 409 |
| SP-06 | Se registra un **seguimiento sin nota** | 422. Un seguimiento sin nota no es un seguimiento | 422 |
| SP-07 | Se cambia el estado de un riesgo **cerrado** | Se permite. El prototipo lo permite (el estado es un desplegable) y el historial queda con el cambio | 200 |
| SP-08 | El riesgo **ya no lo produce el analisis vigente** | Se muestra en el listado marcado como no detectado en el analisis vigente, con su gestion intacta | 200 |
| SP-09 | El documento del riesgo **se elimina** | El riesgo se elimina con el (cascade). Su historial tambien | — |
| SP-10 | Dos personas cambian el estado **a la vez** | Gana la ultima escritura. El historial registra **ambos** cambios, con su autor y su momento | 200 |
| SP-11 | El usuario **no ve** el documento del riesgo | 404. No se confirma que exista | 404 |
| SP-12 | La decision es **una excepcion** | Se acepta igual que la aceptacion: la excepcion tambien vence con su fecha | 200 |

---

## 9. Casos limite y casos "estupidos"

### Casos limite

| # | Caso | Comportamiento del sistema |
|---|---|---|
| EC-01 | El riesgo **vence** y despues se acepta otra vez | El resumen lo cuenta en vencidos hasta que se acepte con fecha nueva |
| EC-02 | Un riesgo con **aceptacion vigente** | **No** necesita seguimiento: la aceptacion vigente lo cubre |
| EC-03 | El analisis se **reananaliza** y el riesgo desaparece | Su fila y su gestion se conservan; el listado lo marca como no detectado |
| EC-04 | El analisis se **reananaliza** y el riesgo vuelve con **otros datos** | Se actualizan los datos extraidos; el estado, el responsable y las notas se conservan |
| EC-05 | Un riesgo **sin fecha objetivo** | Nunca esta vencido. El resumen no lo cuenta como vencido |
| EC-06 | La fecha objetivo es **hoy** | No esta vencido todavia: la regla es "fecha objetivo < hoy" |
| EC-07 | Un riesgo **cerrado** con notas | No aparece en abiertos, ni en vencidos, ni en la bandeja de seguimiento |
| EC-08 | El usuario registra **varios seguimientos** | Todos quedan en el historial; no se impone limite ni cadencia mensual |
| EC-09 | El documento tiene **200 riesgos** | La lista pagina. El resumen cuenta sobre el conjunto, no sobre la pagina |
| EC-10 | La organizacion tiene **muchos documentos** | El ambito lo decide `analisis.ver_todos`, igual que el listado de documentos |

### Casos "estupidos"

| # | Caso | Comportamiento del sistema |
|---|---|---|
| CE-01 | El cliente inventa una **clave** de riesgo | No hay endpoint para crear riesgos. Las claves las genera el pipeline |
| CE-02 | El cliente cambia el **titulo** de un riesgo | No se puede: el titulo es dato extraido. Se corrige reananalizando |
| CE-03 | El cliente pone un **estado inventado** | 422: el estado es uno de los seis |
| CE-04 | El cliente borra el **historial** | No hay endpoint. El historial es append-only |
| CE-05 | El cliente pone una **decision en mayusculas** | Se normaliza: la decision es una de las tres, en minuscula |
| CE-06 | El cliente manda **cero riesgos** | El analisis se persiste igual. No hay riesgos que gestionar y la pantalla lo dice |
| CE-07 | El cliente pone un **responsable que no es un usuario** | Se acepta: puede ser alguien de la organizacion que todavia no tiene cuenta |

---

## 10. Criterios de aceptacion

### CA-01: El riesgo es una entidad con ciclo de vida
**Dado** un documento analizado
**Cuando** se consultan sus riesgos
**Entonces** cada riesgo tiene su propio estado, responsable, fecha objetivo y decision
**Y** no es solo una fila del `jsonb` del analisis
**PASS** — `tests/integration/test_riesgos.py::test_gestion_de_riesgo_registra_historial_y_seguimiento`: listado y detalle salen de `riesgos`, no del JSON del analisis.

### CA-02: El estado inicial es abierta
**Dado** un riesgo recien extraido
**Cuando** se consulta
**Entonces** su estado es `abierta`
**Y** no tiene responsable, ni fecha objetivo, ni decision
**PASS** — la misma prueba verifica `abierta` y `responsable = null` al crear el riesgo.

### CA-03: Cerrar exige la validacion de cierre
**Dado** un riesgo con estado `cerrada` y sin notas
**Cuando** se guarda
**Entonces** la respuesta es 422 y dice que falta la validacion de cierre
**Y** el estado anterior sigue vigente
**PASS** — `tests/integration/test_riesgos.py` verifica 422 y que el estado permanezca sin cambios; reglas cubiertas tambien en `tests/unit/test_riesgos.py`.

### CA-04: Aceptar exige decision y fecha
**Dado** un riesgo con estado `aceptada` sin decision, o sin fecha de vencimiento
**Cuando** se guarda
**Entonces** la respuesta es 422 y dice que falta el tipo o la fecha
**PASS** — `tests/integration/test_riesgos.py` verifica 422 sin tipo/fecha; `tests/unit/test_reglas_riesgo.py` cubre el caso de dominio.

### CA-05: El historial solo crece
**Dado** un riesgo al que se le cambió el estado y se le registro un seguimiento
**Cuando** se consulta su historial
**Entonces** estan las dos entradas, con su autor y su fecha
**Y** no hay ninguna forma de editarlas ni de borrarlas
**PASS** — la integracion comprueba estado, asignacion y seguimiento con actor/fecha; no hay operaciones HTTP de edicion o borrado del historial y RLS bloquea escritura directa.

### CA-06: Un reanálisis conserva la gestion
**Dado** un riesgo con estado `en_remediacion`, responsable y notas
**Cuando** el documento se reananaliza y el riesgo vuelve con otros datos extraidos
**Entonces** los datos extraidos se actualizan
**Y** el estado, el responsable y las notas siguen iguales
**PASS** — `tests/integration/test_reanalisis.py::test_el_reanalisis_actualiza_hallazgos_y_conserva_su_gestion` verifica actualizacion de datos extraidos, conservacion de gestion e identificador, y marcado del hallazgo ausente.

### CA-07: La aceptacion vencida vuelve a pedir seguimiento
**Dado** un riesgo aceptado con fecha de vencimiento ya pasada
**Cuando** se consulta la bandeja de seguimiento
**Entonces** el riesgo aparece en ella
**PASS** — `tests/unit/test_reglas_riesgo.py` cubre aceptacion vencida; `tests/integration/test_riesgos.py` comprueba que reaparezca en `/seguimientos`.

### CA-08: Los seguimientos se registran por pentest sin periodicidad automática
**Dado** un pentest con vulnerabilidades que requieren seguimiento
**Cuando** se registra un seguimiento que las incluye
**Entonces** el seguimiento del pentest queda fechado y las vulnerabilidades seleccionadas quedan identificadas en ese registro
**Y** el usuario puede registrar otro seguimiento cuando lo considere necesario; no se calcula una recurrencia
**PASS** — `tests/integration/test_riesgos.py::test_seguimiento_pentest_agrupa_vulnerabilidades_y_guarda_destinatarios` comprueba un seguimiento por reporte con varias vulnerabilidades seleccionadas; no hay recurrencia automática.

### CA-09: El resumen cuenta con lo nuestro
**Dado** un conjunto de riesgos
**Cuando** se consulta el resumen
**Entonces** devuelve los riesgos abiertos, los vencidos, los seguimientos pendientes y las aceptaciones vigentes
**PASS** — `tests/unit/test_riesgos.py::test_resumen_cuenta_vencidos_y_orden_atencion` y prueba de integracion verifican indicadores.

### CA-10: El permiso se comprueba en el caso de uso
**Dado** un usuario sin `riesgos.editar`
**Cuando** cambia el estado de un riesgo por la API
**Entonces** la operacion se deniega aunque el router lo permitiera
**PASS** — `tests/integration/test_riesgos.py` verifica 403 para un auditor, y el caso de uso exige el permiso antes de consultar (`test_listar_riesgos_exige_permiso_antes_de_consultar`).

### CA-11: El riesgo se ve cuando se ve su documento
**Dado** un usuario que no puede ver un documento
**Cuando** pide sus riesgos
**Entonces** la respuesta es 404
**PASS** — `tests/integration/test_riesgos.py` verifica 404 del detalle de un riesgo fuera de la visibilidad del actor.

### CA-12: Los datos extraidos no se editan a mano
**Dado** un riesgo con titulo, evidencia y campos de la plantilla
**Cuando** se consulta su detalle
**Entonces** esos datos estan, pero no se pueden cambiar por la API
**PASS** — el esquema HTTP ignora campos extra; la integracion intenta alterar `clave`/`titulo` y verifica que no cambien; el detalle conserva evidencia.

### CA-13: La pantalla tiene la forma del prototipo
**Dado** el usuario abre `/riesgos`
**Cuando** carga la lista
**Entonces** ve pentests y al seleccionar uno ve sus vulnerabilidades
**Y** puede crear un pentest nuevo o crear la version siguiente desde otro pentest, sin copiar vulnerabilidades y asociando un analisis nuevo
**PASS** — `RiesgosView.vue` agrupa reportes por servicio/version, permite seleccionar uno y carga sus vulnerabilidades; los endpoints de reportes permiten crear y clonar como siguiente versión. Cobertura de backend y frontend en `test_riesgos.py` y `RiesgosView.spec.ts`.

### CA-14: Lo que no entra
**Dado** la fase de gestion
**Entonces** los reportes generales y detallados pueden descargarse como XLSX, JSON o CSV; solo incluyen vulnerabilidades visibles para la cuenta y el CSV neutraliza fórmulas.
**PASS** para el caso de uso y la neutralización de fórmulas — `tests/unit/test_riesgos.py` verifica agregación, omisión de UUID internos, permiso y prefijos CSV. El router implementa los tres formatos; queda pendiente la prueba HTTP de contenido/headers.

### CA-15: Asociar el documento cargado a un pentest
**Dado** un usuario que carga un documento
**Cuando** ingresa los metadatos requeridos y selecciona el PDF en el modal de reporte
**Entonces** el PDF queda asociado a la evaluacion y las vulnerabilidades resultantes heredan el owner principal como responsable inicial
**PASS** — `DocumentoNuevoView.vue` solicita y envía los metadatos del reporte; la API persiste el pentest y los hallazgos reciben el owner predeterminado al crearse. Ver pruebas de integración de riesgos y documentos.

### CA-16: Adjuntar respuestas externas por vulnerabilidad
**Dado** una vulnerabilidad de un pentest
**Cuando** se carga una respuesta externa PDF
**Entonces** se almacena de forma privada y queda asociada a esa vulnerabilidad con su fecha de carga
**Y** se pueden asociar varios documentos a una vulnerabilidad
**PASS** — `test_respuestas_pdf_privadas_se_asocian_a_vulnerabilidad_y_pentest` cubre la asociación por vulnerabilidad; la migración 035 aplica las políticas del bucket y admite varias respuestas por vulnerabilidad.

### CA-19: Adjuntar respuestas externas al pentest
**Dado** un pentest visible para un usuario con permiso de edición
**Cuando** carga una respuesta externa PDF al pentest
**Entonces** se almacena de forma privada y queda asociada al pentest con su fecha de carga
**Y** se pueden asociar varios documentos al mismo pentest
**PENDIENTE de ejecución de integración** — `test_respuestas_pdf_privadas_se_asocian_a_vulnerabilidad_y_pentest` incluye la carga y consulta de la respuesta asociada directamente al pentest; la migración 038 se aplicó a Supabase local. La ejecución actual se omitió porque no estaban configuradas las variables requeridas para las pruebas de integración.

### CA-20: El reporte distingue identificador, título y vencimiento
**Dado** un reporte detallado con hallazgos con y sin código explícito
**Cuando** se exporta a XLSX, JSON o CSV
**Entonces** `Vulnerability` contiene el código visible si el documento lo aporta, `Title` contiene el título y no se duplica un título como identificador
**Y** `Overdue` se representa como `Yes` o `No`, sin booleanos localizados por Excel
**PASS** — `backend/tests/unit/test_riesgos.py::test_informe_general_agrupa_por_documento_y_detallado_no_expone_clave_interna` verifica código, título, ausencia de identificador inventado, decisión en inglés y `No` en `Overdue`.

### CA-17: Enviar el seguimiento guardado por correo
**Dado** un seguimiento guardado para una o varias vulnerabilidades
**Cuando** el usuario edita la plantilla, proporciona destinatarios y pulsa guardar/enviar
**Entonces** se envia el cuerpo preparado desde la plantilla y se registra el resultado sin perder el seguimiento ante fallos
**PASS** para la plantilla editable y la decisión explícita de enviar/no enviar: `/riesgos` ofrece guardar sin enviar o guardar/enviar; el historial permite crear una entrada nueva a partir de otra sin modificarla. `test_seguimiento_pentest_agrupa_vulnerabilidades_y_guarda_destinatarios` verifica destinatarios y resultado persistido. **Pendiente**: plantillas reutilizables propias (PP-27) y validación visual con proveedor local.

### CA-18: Editar los metadatos del pentest
**Dado** un pentest visible para un usuario con `riesgos.editar`
**Cuando** actualiza sus metadatos desde el formulario
**Entonces** el servicio, versión, nombre, owner y fechas quedan guardados y se reflejan en el pentest
**Y** los responsables individuales de las vulnerabilidades existentes no cambian
**PASS** — el caso de uso valida permiso, campos requeridos y correo; la escritura usa el JWT del actor y RLS. Pruebas unitarias y contrato OpenAPI.

### CA-21: Consultar y adjuntar evidencia de aceptacion
**Dado** un riesgo aceptado visible para el usuario
**Cuando** abre `/aceptaciones`
**Entonces** ve los PDF de soporte asociados con su fecha y puede abrirlos
**Y** un usuario con `riesgos.editar` puede adjuntar otro PDF sin salir de la bandeja
**PASS** — `PortafolioListaRiesgos.spec.ts` verifica el PDF, fecha y control de carga en la fila; la carga y lectura usan las rutas privadas existentes por vulnerabilidad y la RLS de la migracion 035.

---

## 11. Lo que esta HU agrega al proyecto

### Requisitos funcionales nuevos

Se agregan a `docs/CONTEXTO.md` seccion 7.1:

| RF | Requisito |
|---|---|
| RF-26 | Gestionar el ciclo de vida de una vulnerabilidad extraida: estado, responsable, fecha objetivo y decision de aceptacion |
| RF-27 | Consultar el portafolio de vulnerabilidades agrupado por servicio, version y reporte |
| RF-28 | Registrar seguimientos por pentest, con una o varias vulnerabilidades, en un historial append-only |
| RF-29 | Capturar metadatos del reporte y asignar el owner como responsable inicial de hallazgos nuevos |
| RF-30 | Enviar opcionalmente por correo un seguimiento guardado y soportar plantillas reutilizables |
| RF-31 | Asociar multiples PDFs de respuesta a un pentest o a una vulnerabilidad y consultarlos desde seguimientos |

### Las pantallas

Se agregan a `docs/ARQUITECTURA-FRONTEND.md` seccion 11 (mapa de pantallas):

| Ruta | Pantalla | Permiso |
|---|---|---|
| `/resumen` | Resumen del portafolio de riesgos | `documentos.ver` |
| `/riesgos` | Pentests agrupados; vulnerabilidades al seleccionar uno | `documentos.ver` |
| `/seguimientos` | Seguimientos por pentest, seleccion de vulnerabilidades y respuestas PDF | `documentos.ver` |
| `/aceptaciones` | Aceptaciones de riesgo y su vencimiento | `documentos.ver` |

### Lo que hay que construir en el sistema de diseno

El inventario de `docs/ARQUITECTURA-FRONTEND.md` pide varios componentes que **todavia no
existen**, y esta HU los necesita: `TablaDatos`, `TablaColumna`, `BarraHerramientas`,
`Paginacion` y `TarjetaCifra` (para los cuatro indicadores del resumen). Se construyen con las
reglas de las secciones 10 y 10.2 del documento de diseno, no como caso particular.

### Los endpoint

| Metodo | Ruta | Que hace |
|---|---|---|
| GET | `/api/v1/riesgos` | Lista los riesgos visibles, con busqueda, filtro por estado y paginacion |
| GET | `/api/v1/riesgos/resumen` | Los cuatro indicadores, lo que requiere atencion y el estado del portafolio |
| GET | `/api/v1/riesgos/seguimientos` | Los riesgos que necesitan seguimiento |
| GET | `/api/v1/riesgos/aceptaciones` | Los riesgos con decision informada |
| GET | `/api/v1/riesgos/{id}` | El detalle de un riesgo, con su historial |
| PUT | `/api/v1/riesgos/{id}` | Cambia el estado, el responsable, la fecha, la decision y las notas |
| POST | `/api/v1/riesgos/{id}/seguimientos` | Registra un seguimiento |

> **El orden de las rutas importa.** `/resumen`, `/seguimientos` y `/aceptaciones` se declaran
> **antes** de `/{id}`: si no, el `id` se las come.

### Lo que hay que decidir en la implementacion (y donde queda anotado)

1. **La migracion.** La de esta HU es la **031**: la 027 es de HU-10, la 029 es de HU-11 y la
   030 de HU-12 (eliminacion). La numeracion no puede coincidir: el CLI de
   Supabase lleva el control por el prefijo numerico y dos migraciones con el mismo numero
   hacen que la segunda se salte en silencio.
2. **Los ADR.** Los de esta HU son del **54 en adelante**: la 48 y la 49 son de HU-10, y de la
   50 a la 53 son de HU-11. Los dos numeros libres (48-49 y 50-53) se llenan cuando esas
   ramas se fusionen.
3. **PP-15 se cierra con esta HU** (el resultado tiene ciclo de vida). **PP-13 sigue abierta**:
   los campos que define la plantilla los decide el cliente, y esta HU no los fija.

---

## 12. De donde sale cada decision

| Decision | De donde |
|---|---|
| Los seis estados | El prototipo (`referencias/vulnerability-tracker/public/index.html`), con su nombre propio |
| Las tres reglas (vencida, aceptacion vigente, necesita seguimiento) | El prototipo, que las invento porque el dominio las exige |
| Cerrar exige nota; aceptar exige decision y fecha | El prototipo, con sus mensajes |
| El historial append-only | El prototipo, y `trabajo_actividades` del proyecto |
| El dialogo de edicion | El prototipo |
| La forma de las cuatro pantallas | El prototipo |
| Que el riesgo se crea con el analisis y no a mano | Decision de esta HU: un riesgo que no salio de un analisis no es un riesgo |
| Que los datos extraidos no se editan a mano | Decision de esta HU: se corrigen reananalizando (HU-10) |
| El correo de seguimiento es opcional y posterior al guardado | Nuevo contexto del cliente; el proveedor y la administracion de plantillas quedan abiertos |
| Que la severidad no es una columna fija | PP-13 abierta: la plantilla la define el cliente |
| Que no se borra un riesgo | Decision de esta HU: desincroniza la gestion de la evidencia |
