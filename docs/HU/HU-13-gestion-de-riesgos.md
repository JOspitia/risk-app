# HU-13 — Gestion de los riesgos extraidos

## Encabezado

- **HU ID:** `HU-13`
- **Fecha:** 2026-11-29
- **Estado:** Implementada; verificacion programatica aprobada, pendiente del circuito visual con el PDF y el modelo local
- **Cubre:** RF-26, RF-27, RF-28 (nuevos, ver seccion 11 de esta HU)
- **ADR relacionados:** ADR-34 (editar una plantilla crea una version nueva), ADR-25 (el reanálisis conserva el analisis anterior), ADR-15 (el resultado es un JSON de resumenes por bloque + resumen ejecutivo, entregado por DTO), ADR-30 (403 sin permiso, 404 cuando la fila no existe)
- **Cierra:** PP-15 (si el resultado del analisis tiene ciclo de vida o es solo consulta) — **cerrada: tiene ciclo de vida**, por decision del cliente
- **Se apoya en:** `docs/ANALISIS-REFERENCIA-VULNERABILITY-TRACKER.md` (el analisis del prototipo de referencia, en `referencias/vulnerability-tracker/`)
- **Bloquea:** ninguna
- **Bloqueado por:** HU-07 (el analisis produce los riesgos), HU-09 (la consulta de resultados), HU-11 (la plantilla define los campos que se extraen)

---

## 1. Titulo y descripcion

**Titulo:** HU-13 — Gestion de los riesgos extraidos

**Descripcion:** El producto ya sabe leer un PDF y devolver riesgos con su evidencia. Falta
lo que viene despues: que alguien pueda **gestionar** esos riesgos.

Esta HU introduce la **fase de gestion**: un riesgo deja de ser una fila de un `jsonb` y pasa
a ser una entidad con **ciclo de vida**. Se le asigna un responsable, se le pone fecha
objetivo, se acepta o se cierra, y se le sigue. El resultado del analisis deja de ser una
fotografia: pasa a ser algo que se trabaja.

**Terminologia de interfaz:** los elementos C.1-C.6 de un informe se presentan como
**vulnerabilidades** o **hallazgos**, que es lo que la persona reconoce y lo que el PDF llama
"findings". Esta plataforma no gestiona riesgos de negocio de forma general ni agrega una
entidad de pentest: gestiona vulnerabilidades extraidas de documentos. Los identificadores
tecnicos existentes de la HU (`riesgos`) se mantienen fuera de la interfaz; renombrarlos
implicaria una migracion de datos y un cambio del contrato de la API.

Los textos visibles de esta HU se presentan en inglés por requerimiento del cliente. La
selección entre idiomas y sus catálogos se implementarán en una HU posterior.

La forma de esa gestion no sale de la imaginacion: sale del **prototipo de referencia** que
entrego el usuario (`referencias/vulnerability-tracker/`, un GRC de pentests) y del analisis
que ya esta escrito en `docs/ANALISIS-REFERENCIA-VULNERABILITY-TRACKER.md`. De ahi se toman
**las ideas** y **las reglas de negocio**; no se copia su codigo, porque es un prototipo local
sin autenticacion, sin multiusuario y sin auditoria, y este producto tiene las tres cosas.

Lo que esta HU trae:

1. El **riesgo como entidad gestionable**, con estado, responsable, fecha objetivo, decision y
   notas.
2. El **historial append-only** de las decisiones humanas sobre el riesgo.
3. Las **reglas** que el prototipo se invento porque el dominio las exige: una aceptacion de
   riesgo **vence** y vuelve a pedir seguimiento.
4. Las **pantallas** del prototipo, con la misma forma: el resumen, la lista de riesgos, el
   seguimiento pendiente y las aceptaciones.

Lo que **no** trae, y por que, esta en la seccion 2.

---

## 2. Alcance y fuera de alcance

### En alcance

| # | Capacidad |
|---|---|
| 1 | Un riesgo deja de ser un `jsonb` y pasa a ser una entidad con su propio ciclo de vida |
| 2 | Los riesgos se crean con el analisis, en la misma transaccion que lo persiste |
| 3 | Un reanálisis (HU-10) **actualiza** los datos extraidos del riesgo y **conserva** su gestion |
| 4 | Cambiar el estado de un riesgo, con las validaciones que el dominio exige |
| 5 | Asignar responsable, fecha objetivo y decision de aceptacion |
| 6 | Registrar el seguimiento de un riesgo, en un historial que solo crece |
| 7 | El resumen: los indicadores, lo que requiere atencion y el estado del portafolio |
| 8 | La lista de riesgos, con busqueda y filtro por estado |
| 9 | La bandeja de seguimiento pendiente |
| 10 | La bandeja de aceptaciones, con su fecha de vencimiento |

El puntaje y la severidad se muestran en la lista si la plantilla los extrajo. No determinan
el orden de atencion ni los indicadores: la escala del PDF sintetico no es una rubrica
aprobada para priorizar vulnerabilidades reales.

### Fuera de alcance

| # | Fuera de alcance | Va en |
|---|---|---|
| 1 | **Exportar a CSV** y el respaldo JSON | Fase 2. Exportar es una salida de datos del sistema y cruza la frontera de privacidad: necesita su propia HU (que se exporta, quien puede hacerlo y si queda en la bitacora). El analisis ya lo dejo anotado: "Exportar es una operacion de salida de datos del sistema... **No se implementa en la v1 sin esa HU**" |
| 2 | El **borrador de correo** al responsable | Fase 2 (la "fase de correos"). El campo `responsable` si entra: es un dato, y el dato es lo que dispara el correo |
| 3 | La **entidad "pentest"** | No somos un tracker de pentests. El "pentest" del prototipo es un documento, y ese documento ya existe (HU-06 a HU-09). Lo que se copia es la **estructura del hallazgo**, que es un concepto de gestion de riesgo |
| 4 | La **severidad** y el **CVSS** como columnas fijas | Son campos de la plantilla, y la plantilla la define el cliente (PP-13, abierta). Las pantallas los muestran **genericos**, leyendo los campos que la plantilla defina. Si la plantilla no define severidad, no hay severidad en pantalla: no se inventa |
| 5 | **Eliminar** un riesgo | Un riesgo viene de un analisis: borrarlo desincroniza la gestion de la evidencia. El prototipo si lo permite; aqui no. Si el analisis ya no lo produce, el riesgo sale del listado vigente (queda en el historial) |
| 6 | **Notificaciones** dentro de la app | El prototipo no las tiene. El `Notificacion` del sistema de diseno queda para cuando haya algo que notificar |
| 7 | La severidad como **criterio de agrupacion** del resumen | Depende de PP-13: sin rubrica, "criticas y altas" son numeros con apariencia de clasificacion. El resumen cuenta con lo nuestro (abiertos, vencidos, seguimientos pendientes, aceptaciones vigentes) |
| 8 | Compartir un riesgo entre organizaciones | No hay un modelo de comparticion de riesgos. El alcance es el del documento, que ya tiene el suyo |

---

## 3. Bloqueos y dependencias

### Lo que BLOQUEA esta HU

- **HU-07** (el analisis): sin analisis no hay riesgos que gestionar.
- **HU-09** (la consulta de resultados): las reglas de visibilidad del portafolio son las del
  listado de documentos (propio por defecto, organizacion con `analisis.ver_todos`).
- **HU-11** (la plantilla): los campos que se extraen los define la plantilla, y esa plantilla
  esta versionada. La gestion no fija los campos extraidos: los muestra.

### Esta HU BLOQUEA

- La exportacion (fase 2): necesita el modelo de datos que esta HU define.
- El correo al responsable (fase 2): necesita el campo `responsable` que esta HU define.
- La gestion de riesgos **por documento** (un tablero por cliente, un informe por campana):
  eso es fase de gestion de verdad, y sale de la base que esta HU pone.

---

## 4. Variables y configuracion

| Parametro | Default | Nota |
|---|---|---|
| `estados_riesgo` | 6 estados | Los del prototipo: abierta, en_remediacion, pendiente_retest, pendiente_validacion, aceptada, cerrada. Ver seccion 5 |
| `dias_vencimiento_aceptacion` | `[PROPUESTO]` | Por cuanto vence una aceptacion de riesgo. `[PENDIENTE]`: depende del cliente. **Supuesto aplicado:** la fecha la fija la persona (campo `fecha_objetivo`), y no hay un plazo por defecto |
| `severidad_requerida_para_cerrar` | false | Si cerrar exige ademas la validacion escrita del cierre. **Supuesto aplicado:** cerrar exige la nota (el prototipo la exige) |
| `max_seguimientos_por_mes` | 1 | El prototipo considera que un seguimiento registrado este mes cubre el mes. **Supuesto aplicado:** uno |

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

6. **Tres reglas, y son reglas de negocio de verdad.** Del prototipo:

   ```text
   vencida            = estado != 'cerrada' AND fecha_objetivo < hoy
   aceptacion_vigente = estado == 'aceptada' AND decision AND fecha_objetivo >= hoy
   necesita_seguimiento = estado != 'cerrada'
                           AND NOT aceptacion_vigente
                           AND NO hay un seguimiento registrado este mes
   ```

   La tercera es la que el prototipo se invento porque el dominio la exige: **una aceptacion de
   riesgo vence y vuelve a pedir seguimiento**. Risk-app no la tenia escrita en ninguna parte.

7. **Cerrar exige la validacion de cierre.** Aceptar exige **decision y fecha de vencimiento**.
   Esas dos reglas existen para que "cerrada" no sea un clic sin consecuencias y para que una
   aceptacion no sea eternal. El prototipo las exige; aqui se exigen en el **backend**, no solo
   en el formulario.

8. **El historial es append-only.** Cada cambio de estado, cada seguimiento y cada decision se
   registra y **no se edita ni se borra**. Es una bitacora de decisiones humanas sobre un
   resultado: distinta de `trabajo_actividades`, que es la bitacora del pipeline.

9. **El estado inicial es `abierta`.** Un riesgo recien detectado no se acepta, no se cierra y no
   tiene responsable.

10. **El riesgo se crea con el analisis.** No hay una pantalla de "nuevo riesgo": un riesgo que
    no salio de un analisis no es un riesgo. Los errores que el motor se equivoca se corrigen
    reananalizando (HU-10), no a mano.

11. **La severidad no sale del LLM sin rubrica.** Si la plantilla del cliente define un campo de
    severidad, se muestra; si no, no hay severidad. "Un LLM que dice 'Alta' sin definir que es
    'Alta' produce numeros inventados con apariencia de clasificacion".

12. **Servicio y version se asocian por hallazgo, no por documento.** El PDF de ejemplo cubre
    varios servicios/versiones en una evaluacion y la tabla de pagina 3 no incluye esas columnas.
    Se guardan en `datos` como campos extraidos solo cuando una pagina del hallazgo identifica
    explicitamente la asociacion; si no se puede determinar sin inferencia, ambos quedan `null`.
    No se propaga a cada hallazgo el alcance general de la pagina 2. La necesidad de permitir
    asociaciones multiples o un catalogo administrable sigue abierta en PP-13.

---

## 6. Modelo de datos

Dos tablas nuevas. La tercera, `analisis_documentos`, **no se toca**: el analisis sigue siendo
la evidencia.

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

**Servicio y version.** Son campos opcionales dentro de `datos` (por ejemplo, `servicio` y
`version_servicio`), sujetos al esquema de la plantilla. La lista y los filtros pueden agrupar
por esos valores cuando existan. No se agrega una entidad de servicios ni se fabrican valores a
partir del alcance general del informe. Si no aparecen explicitamente en el hallazgo, se
conservan como `null`; los datos extraidos no se editan desde la gestion (CA-12).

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

1. El usuario entra a `/riesgos`.
2. La lista trae los riesgos que puede ver: los de sus documentos y, si tiene
   `analisis.ver_todos`, los de la organizacion. El ambito es el mismo del listado de
   documentos.
3. La barra de herramientas trae **busqueda** (por clave, titulo o responsable) y **filtro por
   estado**. Los filtros viven en la URL, como en el listado de documentos (HU-09, CA-13).
4. Cada fila muestra: clave, titulo, documento, estado, responsable ("Sin asignar" si no hay) y
   fecha objetivo ("—" si no hay, marcada cuando esta vencida).
5. Pulsar la fila abre el dialogo del riesgo.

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

1. En `/seguimientos` esta la lista de los riesgos que necesitan seguimiento.
2. Cada fila muestra la clave, el titulo, el documento y el responsable, con las acciones
   **Abrir** y **Registrar seguimiento**.
3. Registrar un seguimiento pide una nota y la anade al historial, con la fecha de hoy.
4. **Un seguimiento registrado este mes saca el riesgo de la bandeja**: esa es la regla 3.

### 7.5 Revisar las aceptaciones

1. En `/aceptaciones` estan los riesgos con decision informada.
2. La pantalla dice, como el prototipo: "Una aceptacion vencida vuelve a requerir seguimiento".
3. Cada fila muestra la decision y su fecha de vencimiento; la vencida se marca.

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
| EC-02 | Un riesgo con **aceptacion vigente** y sin seguimiento este mes | **No** necesita seguimiento: la aceptacion vigente lo cubre (regla 3) |
| EC-03 | El analisis se **reananaliza** y el riesgo desaparece | Su fila y su gestion se conservan; el listado lo marca como no detectado |
| EC-04 | El analisis se **reananaliza** y el riesgo vuelve con **otros datos** | Se actualizan los datos extraidos; el estado, el responsable y las notas se conservan |
| EC-05 | Un riesgo **sin fecha objetivo** | Nunca esta vencido. El resumen no lo cuenta como vencido |
| EC-06 | La fecha objetivo es **hoy** | No esta vencido todavia: la regla es "fecha objetivo < hoy" |
| EC-07 | Un riesgo **cerrado** con notas | No aparece en abiertos, ni en vencidos, ni en la bandeja de seguimiento |
| EC-08 | El usuario registra **dos seguimientos en el mes** | Los dos quedan en el historial. La regla dice "uno", no "alguno" |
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

### CA-08: Un seguimiento del mes saca el riesgo de la bandeja
**Dado** un riesgo que necesita seguimiento
**Cuando** se le registra un seguimiento este mes
**Entonces** deja de aparecer en la bandeja
**Y** el seguimiento queda en el historial
**PASS** — `tests/integration/test_riesgos.py` comprueba que un seguimiento del mes saca el riesgo de la bandeja.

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
**Dado** la lista de riesgos
**Cuando** se abre
**Entonces** trae busqueda, filtro por estado, y cada fila con clave, titulo, documento, estado, responsable y fecha objetivo
**Y** el resumen trae los cuatro indicadores, el panel de lo que requiere atencion y el estado del portafolio
**PASS** — `PortafolioListaRiesgos.spec.ts`, typecheck, lint y build verifican los campos y estados visibles; el resumen muestra cuatro indicadores, atencion y conteo por estado.

### CA-14: Lo que no entra
**Dado** la fase de gestion
**Entonces** no hay exportacion a CSV, ni respaldo JSON, ni borrador de correo al responsable
**PASS** — fuera de alcance; no existen rutas ni acciones de exportacion o correo en HU-13.

---

## 11. Lo que esta HU agrega al proyecto

### Requisitos funcionales nuevos

Se agregan a `docs/CONTEXTO.md` seccion 7.1:

| RF | Requisito |
|---|---|
| RF-26 | Gestionar el ciclo de vida de un riesgo extraido: estado, responsable, fecha objetivo y decision de aceptacion |
| RF-27 | Consultar el portafolio de riesgos: el resumen, la lista con busqueda y filtro, la bandeja de seguimiento y las aceptaciones |
| RF-28 | Registrar el seguimiento de un riesgo en un historial que solo crece |

### Las pantallas

Se agregan a `docs/ARQUITECTURA-FRONTEND.md` seccion 11 (mapa de pantallas):

| Ruta | Pantalla | Permiso |
|---|---|---|
| `/resumen` | Resumen del portafolio de riesgos | `documentos.ver` |
| `/riesgos` | Lista de riesgos con busqueda y filtro | `documentos.ver` |
| `/seguimientos` | Bandeja de seguimiento pendiente | `documentos.ver` |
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
| Que no hay exportacion ni correo | `docs/ANALISIS-REFERENCIA-VULNERABILITY-TRACKER.md` seccion 5.3, y la "fase de correos" que ya se decidio aplazar |
| Que la severidad no es una columna fija | PP-13 abierta: la plantilla la define el cliente |
| Que no se borra un riesgo | Decision de esta HU: desincroniza la gestion de la evidencia |
