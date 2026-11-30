# Plan de implementacion — del analisis a la gestion de riesgos

> Que falta para que Risk-app funcione como el ejemplo que nos dio el cliente: un informe
> de vulnerabilidades entra, el modelo lo lee, y los riesgos se gestionan.
>
> **Fecha:** 2026-11-29
> **Rama:** este documento es la hoja de ruta. La implementacion de cada bloque sale en su
> propia rama, con su HU y su PR.
> **Material del cliente:** `odd/tasks/docs/Informe_Sintetico_de_Vulnerabilidades.pdf`

---

## 1. Que es este plan

El proyecto ya sabe leer un PDF, extraer texto, analizarlo en el navegador y persistir el
resultado. Y ya esta especificado como se gestiona ese resultado (HU-13).

Lo que falta es **el circuito completo**, y este plan lo ordena:

1. HU-11, plantillas de extraccion, ya esta integrada en `main` (PR #45).
2. Cerrar HU-12, eliminacion de documentos, en `feat/hu-12-eliminacion-documento`.
3. **Preparar una plantilla provisional** basada en la pagina 3 del PDF de ejemplo. No es
   una plantilla ni una rubrica aprobadas por el cliente; esa limitacion queda en PP-13.
4. Implementar la gestion de riesgos (HU-13) usando el mismo PDF como fixture sintetico.
5. Comprobar el circuito entero con el PDF de ejemplo, de punta a punta.

Las tres fuentes de este plan:

| Fuente | Que aporta |
|---|---|
| Lo ya construido (HU-01 a HU-11) | La base sobre la que se construye |
| `referencias/vulnerability-tracker/` y su analisis | La forma de gestionar un riesgo (HU-13) |
| `odd/tasks/docs/Informe_Sintetico_de_Vulnerabilidades.pdf` | La forma real del documento que se va a analizar |

---

## 2. Donde estamos

### 2.1 Hecho y verificado

| HU | Que entrega | Estado |
|---|---|---|
| HU-01 | Acceso y sesion | Mergeada (`main`) |
| HU-02 | Roles y permisos | Mergeada |
| HU-03 | Administracion de usuarios | Mergeada |
| HU-04 | Configuracion del motor IA | Mergeada |
| HU-05 | Compatibilidad del equipo y descarga del modelo | Mergeada |
| HU-06 | Carga y archivo del documento | Mergeada |
| HU-07 | Analisis del documento (ETL + Map-Reduce) | Mergeada |
| HU-08 | Seguimiento del trabajo | Mergeada |
| HU-09 | Consulta de resultados y descarga | Mergeada |
| HU-10 | Reanalisis con la plantilla vigente | Mergeada (PR #42) |
| HU-11 | Plantillas de extraccion versionadas | Mergeada (PR #45) |
| HU-13 | **Gestion de los riesgos extraidos** | **Especificada** (PR #43), en implementacion desde `feat/hu-13-gestion-riesgos-implementacion` |

La suite del backend tiene **314 pruebas no integrales** y la del frontend **300**, todas en verde, mas
`ruff`, `mypy`, `lint-imports`, el typecheck y el verificador de diseno.

### 2.2 En marcha

**HU-12 (eliminacion de un documento y su archivo)**: integrada en `main` mediante PR #46
(`ac37ed8`). La migracion 030 se aplico a Supabase local; no se ha aplicado al proyecto
remoto. Pasaron 2 pruebas de integracion, 323 pruebas backend no integrales, 305 pruebas
frontend, lint, build, Ruff, mypy y lint-imports.

### 2.3 Especificado, sin empezar

- **HU-13** (gestion de los riesgos): escrita y mergeada. Cierra **PP-15** y activa el
  **Gate 13** del checklist, que existia esperando esa respuesta.

---

## 3. Que dice el documento del cliente

Leido con `pypdf` y con el mismo `pdf.js` que usa el pipeline. Son **10 paginas** y es un
informe de pentest **sintetico** ("Northstar Cyber Advisory Services", "Orion Customer Portal
Security Review", cliente ficticio "ExampleCo"), marcado en cada pagina como
`SYNTHETIC SAMPLE - NOT REAL`. Es decir: **material de pruebas perfecto**, sin datos reales y
sin riesgo de privacidad.

### 3.1 Su anatomia

| Pagina | Que hay |
|---|---|
| 1 | Portada: titulo, cliente, fecha, estado ("Training / demonstration only") y el aviso de que todo es ficticio |
| 2 | Overview: resumen ejecutivo (6 hallazgos: 1 Critical, 2 High, 2 Moderate, 1 Low), objetivo, grafico por severidad y alcance |
| **3** | **Findings Summary: la tabla de hallazgos** (fuente principal de C.1 a C.6) |
| 4 a 9 | Una pagina por hallazgo, con la misma estructura: `C.x` titulo, `Risk:`, `CVSS Score:`, `Location:`, Descripcion, Business Impact, Recommendations (vinetas), References (CWE/OWASP), Illustrative Evidence |
| 10 | Appendix: la escala de severidad (puntaje -> severidad, con la justificacion) |

### 3.2 La pagina 3: la tabla de hallazgos

Es la parte que indico el solicitante: **lo que se va a analizar es la tabla de la pagina 3**.
Sus columnas son exactamente las del prototipo de referencia:

| # | Finding Title | Score | Description | Recommendation |
|---|---|---|---|---|
| C.1 | Broken object-level authorization in invoice API | 9.1 Critical | A user could access another tenant's invoice metadata... | Enforce server-side tenant ownership checks... |
| C.2 | Password-reset tokens not invalidated after use | 8.1 High | A reset token remains valid for a short period... | Make reset tokens single-use, short-lived... |
| C.3 | Administrative export lacks role enforcement | 7.4 High | An authenticated basic user can request... | Use deny-by-default authorization... |
| C.4 | Secrets stored in CI variables with excessive scope | 5.9 Moderate | A build token is available to more pipelines... | Replace shared tokens with short-lived... |
| C.5 | Container image runs as root | 4.8 Moderate | The application process uses the root user... | Run as a dedicated non-root user... |
| C.6 | Verbose error responses disclose implementation detail | 2.7 Low | Unhandled errors reveal internal class names... | Return generic client errors... |

### 3.3 Lo que se extrae y lo que no

Esto es lo que separa la extraccion de la gestion, y **PP-13** vive justo en esta linea:

| Dato | De donde sale | Estado |
|---|---|---|
| Codigo del hallazgo (`C.1`) | La tabla de la pagina 3 | **Se extrae** |
| Titulo | La tabla y la pagina de detalle | **Se extrae** |
| Puntaje (CVSS: 9.1, 8.1, ...) | La tabla | **Se extrae** |
| Severidad (Critical, High, ...) | La tabla, y la escala del apendice | **Se extrae** (y no se inventa: el puntaje esta en el documento) |
| Descripcion y recomendacion | La tabla | **Se extrae** |
| Ubicacion, impacto, referencias, evidencia | Las paginas 4 a 9 | **Se extrae** |
| **Estado del riesgo** | No esta en el PDF | **Lo define una persona** (HU-13) |
| **Responsable** | No esta en el PDF | **Lo define una persona** (HU-13) |
| **Fecha objetivo** | No esta en el PDF | **Lo define una persona** (HU-13) |
| **Decision de aceptacion** | No esta en el PDF | **Lo define una persona** (HU-13) |

> La separacion es la del analisis del prototipo: "el responsable, la fecha objetivo y la
> decision de aceptacion: ninguno de los tres esta en el PDF". Por eso la gestion no puede ser
> un paso del analisis: es una fase aparte, sobre lo que el analisis produjo.

### 3.4 La rúbrica de severidad (el apendice)

La pagina 10 trae la escala, con su justificacion:

| Puntaje | Severidad |
|---|---|
| 9 - 10 | Critical |
| 7 - 8.9 | High |
| 5 - 6.9 | Moderate |
| 1 - 4.9 | Low |

> El propio documento dice que esa escala es "ilustrativa" y que **no** es la metodologia
> aprobada de Appgate. La rúbrica real la define el cliente (**PP-13**). Lo que si se puede
> cerrar hoy: **el puntaje esta en el documento**, asi que la severidad se deriva de un numero
> leido, no de una clasificacion inventada por el modelo. Ese era el riesgo que el analisis del
> prototipo senalo: "un LLM que dice 'Alta' sin definir que es 'Alta' produce numeros
> inventados con apariencia de clasificacion".

### 3.5 Lo que el pipeline ve hoy de la pagina 3

Verificado ejecutando el mismo `pdf.js` del frontend sobre el PDF:

```text
B   Findings Summary  The following table summarizes the fictional findings...  #   Finding
Title   Score   Description   Recommendation C.1 Broken object-level authorization in
invoice API 9.1 Critical  A user could access another tenant's invoice metadata by changing
a record identifier. Enforce server-side tenant ownership checks for every object request.
C.2   Password-reset tokens not invalidated after use   8.1 High  ...
```

**La tabla llega aplanada**: `pipelinePdf.ts` concatena los items de `pdf.js` con espacios y
descarta las coordenadas (`textoDeLaPagina` solo usa `str` y `hasEOL`).

Es recuperable —cada fila empieza por su codigo `C.N`— pero **fragil**: el modelo tiene que
deducir donde termina una celda y empieza la siguiente, y un error ahi mezcla la recomendacion
de un hallazgo con la descripcion del siguiente.

**La buena noticia**: `pdf.js` si entrega las coordenadas (`transform[4]` = x,
`transform[5]` = y), y en esta pagina las celdas de la tabla **alinean en columnas**
(cabecera en x = 52, 82, 194, 246). El ETL puede, si se quiere, reconstruir las filas.

---

## 4. El plan, por bloques

### Estado al 2026-11-30

| Bloque | Que era | Estado |
|---|---|---|
| 0 | Cerrar HU-11 (plantillas) | **Hecho** (PR #45) |
| 1 | La plantilla de este cliente (PP-13) | **Hecho a medias**: el seeder `backend/scripts/seed_plantillas_ejemplo.py` crea las cinco plantillas de ejemplo derivadas de la tabla de la pagina 3. Falta el **fixture dorado** de los seis hallazgos y la **verificacion manual** |
| 2 | La tabla en el ETL (reconstruir las filas con el `x`/`y` de `pdf.js`) | **Pendiente**, y solo si la prueba de fuego falla (camino A primero) |
| 3 | HU-13: la gestion de riesgos | **Hecho** (PR #47), con la interfaz y los mensajes de la API en ingles (ADR-60) |
| 4 | HU-12: la eliminacion | **Hecho** (PR #46) |
| 5 | Exportacion y correo (el Gate 13.4 y el 13.5) | **Pendiente**: dos HUs propias |

Queda **una sola cosa sin hacer**: la **verificacion manual de punta a punta** con el PDF del
cliente y el motor en el equipo (la "prueba de fuego" de la seccion 5). Todo lo demas tiene
prueba automatica.

### Bloque 0 — Cerrar HU-11 (completado; PR #45)

| # | Tarea | Donde |
|---|---|---|
| 0.1 | Pruebas unitarias de la validacion del esquema | `backend/tests/unit/test_validacion_esquema_plantilla.py` |
| 0.2 | Pruebas unitarias de los seis casos de uso | `backend/tests/unit/test_plantillas.py` |
| 0.3 | Pruebas de integracion contra Supabase local | `backend/tests/integration/test_plantillas.py` |
| 0.4 | PR de HU-11 integrada en `main` | PR #45 |

**Por que primero**: HU-13 usa la version de la plantilla (`plantilla_version`) para
comparar, y HU-10 ya la compara. Sin HU-11 mergeada, la plantilla que se usa en el analisis
es la generica y no hay version que comparar.

### Bloque 1 — La plantilla de este cliente (PP-13 avanza) (hecho a medias; el seeder, falta el fixture)

La plantilla es lo que el motor recibe para armar el prompt y el JSON Schema. La de hoy
("Generica v1", con `campo_1` y `campo_2`) no sirve para un informe de vulnerabilidades.

| # | Tarea | Donde |
|---|---|---|
| 1.1 | Definir el JSON Schema provisional de la plantilla "Informe de vulnerabilidades" con la tabla de pagina 3 como fuente principal | migracion nueva (semilla) |
| 1.2 | Escribir la instruccion: pagina 3 como fuente de hallazgos; paginas 4-9 como detalle; pagina 10 como rubrica sintetica no aprobada | la misma migracion |
| 1.3 | Sembrarla en `supabase/seed.sql` y en la migracion (como hizo la "Generica v1" en 021) | `supabase/seed.sql`, migracion |
| 1.4 | Fixture con los **6 hallazgos esperados** (codigo, titulo, puntaje, severidad) | `backend/tests/fixtures/` |
| 1.5 | Verificar C.1..C.6 y puntajes/severidades literales con fixture y ejecucion manual; no asumir resultados deterministas del LLM en pruebas unitarias | pruebas de contrato/fixture + verificacion manual local |

**El JSON Schema propuesto** (los campos que salen del documento; el `datos` del contrato):

| Campo | Tipo | De donde |
|---|---|---|
| `codigo` | string | La columna `#` de la tabla |
| `puntaje` | number | La columna `Score` (9.1, 8.1, ...) |
| `severidad` | string (enum) | La palabra de la columna `Score` (Critical, High, Moderate, Low) |
| `descripcion` | string | La columna `Description` |
| `recomendacion` | string | La columna `Recommendation` |
| `ubicacion` | string | `Location:` de la pagina de detalle |
| `impacto` | string | `Business Impact` |
| `referencias` | string | `References` (CWE-639, OWASP API1:2023, ...) |
| `evidencia_ilustrativa` | string | `Illustrative Evidence` |
| `servicio` | string nullable | `Location` del detalle solo cuando identifica un servicio sin ambiguedad |
| `version_servicio` | string nullable | Solo cuando el informe atribuye explicitamente esa version al servicio del hallazgo |

> **Los campos de gestion no van en la plantilla.** `estado`, `responsable`, `fecha_objetivo` y
> `decision` no estan en el PDF: los define una persona, y son de HU-13. Si fueran parte de la
> plantilla, el modelo tendria que inventarlos.

**La instruccion** (la que arma el prompt) tiene que decir, como minimo:

- La tabla de hallazgos esta en la **pagina 3**, y es la fuente de la lista de hallazgos.
- Cada fila empieza por un codigo con la forma `C.N`: es la clave del riesgo.
- La severidad viene de la palabra que acompana al puntaje, y el puntaje no se altera.
- Las paginas 4 a 9 amplian cada hallazgo; no son hallazgos nuevos.

### Bloque 2 — La tabla en el ETL (1 dia, opcional pero recomendado)

Hoy la tabla llega aplanada (3.5). Dos caminos:

| Camino | Que cuesta | Que arriesga |
|---|---|---|
| **A. Solo la instruccion** | Nada: la instruccion dice "una fila por hallazgo, en el orden de la tabla" | El modelo puede mezclar celdas entre filas |
| **B. Reconstruir la tabla en el ETL** | Conservar el `x`/`y` de `pdf.js` y agrupar por columna en `pipelinePdf.ts` | Toca el ETL, que es la parte que todos los analisis dependen |

**La recomendacion es A primero, y B solo si la prueba de fuego falla.** B es una mejora real
del pipeline, pero es el camino mas delicado del ETL y conviene no mezclarla con el resto.

### Bloque 3 — HU-13: la gestion de riesgos (completado; PR #47)

La HU ya esta escrita y mergeada ([PR #43](https://github.com/JOspitia/risk-app/pull/43)).
La implementacion va en bloques, cada uno en su rama:

| # | Bloque | Que lleva | Toca |
|---|---|---|---|
| 3.1 | **Modelo de datos** | Tablas `riesgos` y `riesgo_historial`, la migracion **031**, el **ADR-58**, el permiso `riesgos.editar` en la matriz, el backfill de analisis existentes y el `upsert` atomico en `guardar_analisis` | `supabase/migrations/`, `domain/`, `adapters/` |
| 3.2 | **Reglas y validaciones** | Las tres reglas (vencida, aceptacion vigente, necesita seguimiento) en codigo puro, y las validaciones de cerrar y aceptar | `domain/services/`, `application/use_cases/` |
| 3.3 | **HTTP** | Los siete endpoints, los recursos y los providers | `adapters/http/` |
| 3.4 | **Componentes del sistema de diseno** | `TablaDatos`, `TablaColumna`, `BarraHerramientas`, `Paginacion` y `TarjetaCifra`: el inventario del documento de diseno los pide y **no existen** | `frontend/src/components/` |
| 3.5 | **Las cuatro pantallas** | `/resumen`, `/riesgos`, `/seguimientos`, `/aceptaciones` | `frontend/src/views/`, `router/` |
| 3.6 | **Verificacion manual** | El circuito de prueba de la seccion 5, al disponer del modelo local compatible con WebGPU | Pendiente de ejecucion visual |

> **La numeracion de las migraciones y de los ADR**:
> migraciones **027** (HU-10), **029** (HU-11), **030** (HU-12) y **031** (HU-13).
> ADR: **48-49** (HU-10), **50-53** (HU-11), **55-57** (HU-12 y trabajo relacionado) y
> **58** (HU-13). El 54 quedo reservado por un plan anterior, pero no se registro.
> El CLI de Supabase lleva el control por el prefijo numerico: dos migraciones con el mismo
> numero hacen que la segunda se salte **en silencio**.

### Bloque 4 — HU-12, la eliminacion (completado; PR #46)

El endpoint elimina primero el objeto de Storage con el JWT del actor y, solo si Storage confirma
que ya no existe, invoca la RPC que limpia dependencias, conserva el tombstone y registra la
auditoria en una transaccion. La HU incluye confirmacion explicita en la interfaz y pruebas de
permisos de dueño/administrador y de fallo de Storage.

### Bloque 5 — La fase 2 que el gate deja abierta (mas adelante)

El **Gate 13.4** (exportacion a CSV y respaldo JSON) y el **13.5** (correo al responsable) estan
"aplazados a la fase 2" y el propio gate pide **una HU para cada uno**: que se exporta, quien
puede hacerlo, si queda en la bitacora, y como escapa las formulas de la hoja de calculo del
receptor. Son dos HUs mas, no parte de esta.

---

## 5. El circuito de prueba (la prueba de fuego)

Una sola prueba, de punta a punta, con el PDF del cliente. Es lo que demuestra que el plan
funciona:

1. **Subir** `Informe_Sintetico_de_Vulnerabilidades.pdf` desde el navegador (HU-06).
2. **Analizarlo** con la plantilla "Informe de vulnerabilidades v1" (bloque 1).
   - **Esperado**: 6 riesgos, con los codigos `C.1` a `C.6`, los puntajes 9.1, 8.1, 7.4, 5.9,
     4.8 y 2.7, y las severidades Critical, High, High, Moderate, Moderate y Low.
   - **Si salen menos de 6**: el problema es la tabla aplanada (3.5). Ahi se decide entre el
     camino A y el B del bloque 2.
3. **Gestionar** los riesgos (bloque 3):
   - Poner `C.1` en `en_remediacion` con responsable y fecha objetivo.
   - Aceptar `C.3` con decision y fecha de vencimiento.
   - Cerrar `C.6` **con** la nota de validacion de cierre.
   - Intentar cerrar `C.2` sin nota: el backend responde 422.
   - Registrar un seguimiento de `C.4`.
4. **Comprobar las reglas**:
   - `C.1` con fecha pasada aparece como vencido.
   - `C.3` con la aceptacion vigente **no** aparece en la bandeja de seguimiento.
   - `C.4` con seguimiento de este mes **no** aparece en la bandeja.
   - `C.5` (sin fecha) aparece en la bandeja de seguimiento.
5. **Ver el resumen**: los cuatro indicadores, el panel de lo que requiere atencion y el estado
   del portafolio con los seis estados.
6. **Reanalizar** el documento con la plantilla cambiada (HU-10) y comprobar que la gestion
   sobrevive: el estado, el responsable y las notas siguen igual.

---

## 6. Los riesgos y las preguntas abiertas

| # | Riesgo o pregunta | Que pasa si | Que se hace |
|---|---|---|---|
| 1 | **La tabla aplanada** confunde al modelo | Salen 5 riesgos, o con codigo cruzado | Instruccion mas precisa (camino A) o reconstruir la tabla en el ETL (camino B) |
| 2 | **La rúbrica real** del cliente | El PDF dice que su escala es ilustrativa y que no es la metodologia de Appgate | **PP-13**: la plantilla usa la escala del documento, y se pide al cliente la suya |
| 3 | **El analisis de 10 paginas** con un modelo de 3B | Tarda minutos, y el tiempo de espera es largo | El motor ya reporta el avance (HU-08). El PDF de 10 paginas es el caso de prueba del tiempo |
| 4 | **La gestion sin formulario visual** | La v1 edita JSON a mano, sin arrastrar y soltar | Fuera de alcance por decision de la HU-11 |
| 5 | **Los componentes del sistema de diseno que faltan** | Las pantallas nuevas los necesitan | Se construyen en el bloque 3.4, con las reglas del documento de diseno |
| 6 | **La numeracion entre ramas** | Dos migraciones con el mismo numero, y la segunda se salta en silencio | La tabla de la seccion 4 |
| 7 | **PP-15 y PP-13** | PP-15 esta cerrada (el resultado tiene ciclo de vida). PP-13 sigue abierta: los campos de la plantilla los define el cliente | La plantilla del bloque 1 es un **supuesto**: se documenta y se revisa con el cliente |
| 8 | **La exportacion y el correo** | El gate los pide y estan aplazados | Dos HUs propias, mas adelante |

---

## 7. Donde esta cada cosa

| Que | Donde |
|---|---|
| El PDF del cliente | `odd/tasks/docs/Informe_Sintetico_de_Vulnerabilidades.pdf` |
| El prototipo de referencia | `referencias/vulnerability-tracker/` |
| Su analisis | `docs/ANALISIS-REFERENCIA-VULNERABILITY-TRACKER.md` |
| La HU de la gestion | `docs/HU/HU-13-gestion-de-riesgos.md` |
| El gate que espera esta fase | `CHECKLIST.md`, Gate 13 |
| El contrato del resultado | `docs/CONTRATO-RESULTADO-ANALISIS.md` |
| La escala de severidad del PDF | Pagina 10 (Appendix, D.1) |
| La tabla de hallazgos del PDF | Pagina 3 (B, Findings Summary) |
| Los fixtures dorados del troceado | `shared/chunking-casos.json` |
| El ETL | `frontend/src/services/pipelinePdf.ts`, `pipelineTexto.ts` |
| El prompt y el JSON Schema | `frontend/src/services/pipelineAnalisis.ts` |
| La validacion del resultado en el backend | `backend/app/domain/services/validacion_analisis.py` |

---

## 8. Trazabilidad

- **HU**: HU-11 (mergeada, PR #45), HU-12 (mergeada, PR #46), HU-13 (bloque 3)
- **PP**: PP-13 (la plantilla de este cliente), PP-15 (cerrada: el resultado tiene ciclo de vida)
- **Gate**: Gate 13 (activado por HU-13), Gate 6 (el ETL y el LLM)
- **ADR**: ADR-25 (el historial del analisis), ADR-30 (403 sin permiso), ADR-34 (editar una
  plantilla crea una version), y el ADR-58 que cierra el bloque 3.1
- **RF**: RF-11 (plantillas), RF-26 a RF-28 (la gestion)
- **Referencia**: `docs/ANALISIS-REFERENCIA-VULNERABILITY-TRACKER.md`
