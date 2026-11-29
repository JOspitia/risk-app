# HU-10 — Reanálisis con la plantilla vigente

Documento de feature de la implementación de `docs/HU/HU-10-reanalisis-con-plantilla-vigente.md`.
Se implementa en el worktree temporal `C:/Users/Johan/AppData/Local/Temp/opencode/risk-app-hu10`,
rama `feat/hu-10-reanalisis`, base `main` (0b9caf6). La raiz del repositorio queda intacta:
alli se trabaja HU-09.

---

## Specs

Las specs citan textos literales. `S#` son las unidades de trabajo; cada una referencia
los criterios de aceptacion (CA), los caminos tristes (SP) y los casos limite (EC) de
`docs/HU/HU-10-reanalisis-con-plantilla-vigente.md`.

### S1 — Alcance y ubicacion

- Peticion literal del usuario: "podrías en el proyecto temporal ir trabajando en el hu10 ya
  estoy trabajando en el 9 en la carpeta raiz hazlo a partir de main, lo que necesites del hu9
  que sea bloqueante no lo hagas validalo del proyecto raiz que ahi se esta trabajando en el hu9".
- HU-10 se construye **desde `main`**, en un worktree separado.
- Lo que HU-10 necesite de HU-09 y no exista en `main` **no se reimplementa**: se valida
  contra la raiz (donde HU-09 esta en curso) y se documenta el punto de integracion.

### S2 — El reanálisis no pide el archivo (CA-01)

> "El reanálisis no pide el archivo al usuario: el frontend obtiene el PDF desde el bucket
> privado por URL firmada y el PDF **nunca** pasa por la funcion del backend"

- El PDF viaja del bucket privado al navegador. El backend **nunca** recibe el archivo.
- La UI no abre el selector de archivos en el modo reanalisis.

### S3 — El analisis anterior se conserva (CA-02, CA-11)

> "El analisis anterior sigue consultable y no se sobrescribio"

> "La persistencia del reanálisis es atomica: el analisis anterior pasa al historial, el nuevo
> queda vigente y el documento queda `completado`, **en una sola transaccion**"

- La transaccion ya existe en `guardar_analisis` (migracion 021): mueve el analisis vigente a
  `analisis_historial` y actualiza `analisis_documentos` en el mismo movimiento.
- HU-10 no reescribe esa RPC: la reutiliza y le anade el **estado de la reanalisis** (un trabajo
> nuevo de tipo `reanalisis`).

### S4 — Un reanálisis es un trabajo mas (CA-03)

> "Un reanálisis en curso tiene `tipo = 'reanalisis'`, su propio progreso y su propia bitacora,
> y el trabajo anterior no se modifico"

- El trabajo nuevo se abre con `tipo = 'reanalisis'`.
- El trabajo anterior (el del analisis original) no se toca.

### S5 — Solo se ofrece si la plantilla cambio (CA-04)

> "Dado un documento cuyo analisis uso la version vigente de la plantilla, cuando se abre el
> detalle, entonces la accion de reanálisis no se ofrece"

- Si la version de la plantilla del analisis original es igual a la version activa, no hay
  reanalisis: la accion no se ofrece y el backend responde 409.

### S6 — La version de plantilla queda registrada (CA-05, CA-10)

> "Dado un reanálisis con la version 2 de la plantilla, cuando se consulta el analisis, entonces
> la respuesta trae `plantilla_version = 2`"

> "El reanálisis usa la plantilla vigente: el pipeline usa el esquema y la instruccion de la
> version 2"

- El reanálisis usa **la plantilla activa de la organizacion** en el momento de pedirlo, no la
  del analisis original.

### S7 — Un fallo no deja al documento sin analisis (CA-06)

> "Dado un reanálisis que falla a mitad, cuando el trabajo termina en `error`, entonces el
> analisis anterior sigue siendo el vigente y consultable"

### S8 — La caida de hallazgos se avisa (CA-07)

> "Dado un analisis anterior con 5 campos obligatorios detectados, cuando el reanálisis detecta 3,
> entonces la respuesta dice que se detectaron menos campos que en el analisis anterior y el
> resultado nuevo queda guardado de todos modos"

- El aviso es **informativo**: no bloquea, no revierte.

### S9 — La comparacion es por riesgo (CA-12, la primera)

> "Dado un documento reanalizado con riesgos `r-a`, `r-b` y `r-c` y el analisis anterior tenia
> `r-a`, `r-b` y `r-d`, cuando se pide la comparacion, entonces la respuesta dice que `r-a` y
> `r-b` **persisten**, que `r-c` es **nuevo** y que `r-d` **desaparecio** y si las plantillas son
> distintas, la respuesta lo advierte"

### S10 — La clave no se usa entre documentos distintos (CA-13)

> "Dado dos documentos analizados con el mismo modelo y la misma plantilla, cuando se comparan sus
> riesgos, entonces **no** se emparejan por `clave`, porque la clave es opaca y solo tiene sentido
> dentro del analisis que la produjo"

### S11 — Caminos tristes con codigo

| Caso | Comportamiento | Codigo |
|---|---|---|
| SP-01 | "El documento **no esta archivado**: 409. Sin el archivo no hay reanálisis. El mensaje dice que hay que volver a subirlo" | 409 |
| SP-02 | "La **plantilla no cambio** desde el analisis original: 409. No hay nada que actualizar" | 409 |
| SP-03 | "El documento **esta en proceso**: 409. No se reananaliza un documento que ya se esta analizando" | 409 |
| SP-07 | "La **plantilla activa fue eliminada**: 404. No hay plantilla vigente contra la cual reanalizar" | 404 |
| SP-09 | "El usuario **no tiene `documentos.analizar`**: 403" | 403 |
| SP-10 | "El documento es de **otro usuario**: 404 si es de otra organizacion; 403 si es de la misma y falta el permiso" | 404 / 403 |
| SP-12 | "El **resultado nuevo no supera la validacion**: 422 y no se persiste nada. El analisis anterior sigue siendo el vigente" | 422 |

- El permiso `documentos.analizar` se comprueba **en el caso de uso**, no solo en el router
  (CA-09).

### S12 — El reanálisis no crea un documento nuevo (CA-12, la segunda)

> "Dado un documento archivado, cuando se reanaliza, entonces sigue siendo **el mismo**
> `documento_id` y el hash del archivo no cambia"

> Nota: la HU numera dos criterios como CA-12. El segundo pasa a **CA-14** y la HU se corrige
> en el mismo commit.

### S13 — El endpoint (contrato de API)

- `POST /api/v1/documentos/{id}/reanalisis` -> abre el trabajo de reanalisis y devuelve
  `trabajo_id`. Es el endpoint que ya documenta `docs/ARQUITECTURA.md` seccion 7 (tabla de
  endpoints).
- `GET /api/v1/documentos/{id}/reanalisis` -> **estado** de la reanalisis: si se puede hacer, con
  que version de plantilla se analizo y cual es la vigente. Es de solo lectura y existe para que
  la UI decida **si ofrece la accion** (CA-04) sin depender de la consulta de resultados de
  HU-09.
- Ambos envelopes y codigos siguen el contrato de `SKILL.md` (contrato 1.9).

### S14 — Lo que NO se implementa (supuestos explicitos)

| Parametro | Valor | Motivo |
|---|---|---|
| `permitir_reanalisis` | `true`, sin interruptor | `[PROPUESTO]` en la HU. PP-10 sigue abierta: lo define el cliente |
| `max_reanalisis_por_dia` | sin limite | `[PENDIENTE]` en la HU y PP-09: depende del uso real |
| `version_maxima_analisis` | sin limite | `[PROPUESTO]` en la HU |
| Comparar **documentos** distintos | no se permite | CA-13: la clave es opaca |

- SP-11 (429 por limite) **no aplica** hasta que el cliente defina el limite. Se documenta, no se
  simula.
- CE-03 (500 reanálisis en bucle) queda acotado por el mismo supuesto.

### S15 — Comparacion: que es "un campo obligatorio detectado"

La HU no define el conteo y PP-13 sigue abierta (los campos concretos los define el cliente).
Supuesto explicito, a confirmar con el cliente:

> **Campos detectados** de un analisis = el numero de claves distintas de `datos` (los campos
> que define la plantilla) que aparecen con un valor distinto de `null` en al menos un riesgo del
> analisis.

- Es contable, explicable y testeable con la plantilla generica vigente.
- Si el numero nuevo es **menor** que el anterior, la respuesta avisa: "el reanálisis detecto N
  campos menos que el analisis anterior".

---

## Tasks

| ID | Spec | Tarea | Ruta | Commit |
|---|---|---|---|---|
| T1 | S3, S4, S6, S11 | Migracion `027_reanalisis.sql`: RPC `abrir_reanalisis` (documento archivado, en `completado`, plantilla vigente distinta, trabajo `tipo = 'reanalisis'`) | writer backend | `f5a39dc` |
| T2 | S8, S9, S10, S15 | Dominio y aplicacion: comparacion pura de analisis (campos detectados, persistentes/nuevos/desaparecidos, aviso de plantillas distintas) y casos de uso | writer backend | `f5a39dc`, `5853b7d`, `62646cf` |
| T3 | S5, S11, S13 | HTTP: `POST` y `GET /api/v1/documentos/{id}/reanalisis`, schemas, recursos y permisos | writer backend | `5853b7d`, `7849d3b` |
| T4 | S2..S12 | Pruebas de backend de los criterios de aceptacion y de los caminos tristes | writer backend | `62646cf`, `c919026` |
| T5 | S2, S6, S7, S8 | Frontend: servicio de reanalisis (descarga firmada -> PDF en memoria -> pipeline) y modo reanalisis de la vista de analisis | writer frontend | `05b77bb` |
| T6 | S5, S9, S12 | Frontend: accion de reanalisis en el detalle, aviso de comparacion y su prueba | writer frontend | `05b77bb`, `6a453e8` |
| T7 | S1, S13, S14 | Documentacion: ADR, decisiones pendientes, CHECKLIST, correccion de CA duplicada, ARQUITECTURA y contrato OpenAPI | inline (parent) | `7cd85a6`, `8d9d507` |
| T8 | S1..S15 | Verificacion completa: pytest, ruff, mypy, lint-imports, test/typecheck/build del frontend | inline (parent) | este commit |

---

## Log

- **L1** (peticion del usuario, literal): "podrías en el proyecto temporal ir trabajando en el hu10
  ya estoy trabajando en el 9 en la carpeta raiz hazlo a partir de main, lo que necesites del hu9
  que sea bloqueante no lo hagas validalo del proyecto raiz que ahi se esta trabajando en el hu9"
- **L2** (decision de ubicacion): el worktree `C:/Users/Johan/AppData/Local/Temp/opencode/risk-app-hu10`
  nasce de `main` (0b9caf6) en la rama `feat/hu-10-reanalisis`. La raiz sigue con HU-09 en
  `feat/hu-09-consulta-resultados` y sus cambios sin commitear: no se tocan.
- **L3** (evidencia, base `main`): la migracion 021 ya implementa el historial: `guardar_analisis`
  mueve el analisis vigente a `analisis_historial` y actualiza `analisis_documentos` en la misma
  transaccion, y cierra el trabajo del documento. HU-10 no reescribe esa RPC.
- **L4** (evidencia, base `main`): `abrir_trabajo` (migracion 022) **rechaza** los documentos en
  `completado` y crea el trabajo con `tipo = 'analisis'` fijo. Por eso HU-10 necesita una RPC
  propia, `abrir_reanalisis`.
- **L5** (evidencia, raiz con HU-09): HU-09 ya expone `plantilla_version` en el analisis del
  detalle y reescribe `DocumentoDetalleView.vue`. HU-10 **no** reimplementa esa lectura: agrega su
  propio endpoint de estado (`GET /documentos/{id}/reanalisis`) y su integracion en el detalle es
  la unica parte que habra que reconciliar cuando HU-09 aterrice.
- **L6** (decision): la comparacion por riesgo y el conteo de campos detectados se calculan en el
  backend, en codigo puro, y se devuelven en la respuesta del registro del analisis.
- **L7** (supuesto explicito, S15): "campos obligatorios detectados" = claves distintas de `datos`
  con valor distinto de `null` en al menos un riesgo. PP-13 sigue abierta.
- **L8** (ADR nuevos, 2026-11-29): **ADR-48** — el reanálisis abre su propio trabajo con
  `tipo = 'reanalisis'` y su propia RPC (`abrir_reanalisis`), porque `abrir_trabajo` rechaza los
  documentos en `completado` y crea el trabajo con `tipo = 'analisis'` fijo: sus precondiciones
  son las opuestas. **ADR-49** — la comparación se calcula en el servidor, en codigo puro,
  emparejando riesgos por `clave`; la clave es opaca y solo tiene sentido dentro del analisis
  que la produjo (CA-13).
- **L9** (mapa de solapamiento con HU-09, verificado contra la raiz): HU-09 **no** toca
  `RegistrarAnalisis`, `AnalisisRegistradoDTO` ni `AnalisisRegistradoResource`, asi que la
  respuesta del registro puede llevar `comparacion` sin choque. El unico archivo que se solapa
  de verdad es `frontend/src/views/DocumentoDetalleView.vue`, que HU-09 reescribe entero: ahi
  habra que re-aplicar el boton de reanálisis. `frontend/src/api/types.ts` es generado y lo
  regenera cada rama.
- **L10** (puertos y modulos nuevos, para que HU-09 no los pise): `domain/services/comparacion_analisis.py`,
  `domain/ports/reanalisis.py`, `application/dto/reanalisis.py`, `application/use_cases/reanalisis.py`,
  `adapters/supabase/reanalisis.py`, `adapters/http/schemas/reanalisis.py` y
  `adapters/http/routers/reanalisis.py` son de HU-10. El caso de uso del reanálisis vive en un
  router aparte, con el mismo prefijo `/api/v1/documentos`, para no competir con las rutas que
  HU-09 agrega a `routers/documentos.py`.
- **L11** (verificacion, 2026-11-29, worktree): `uv run pytest -q` -> **431 passed** (unitarias,
  contrato e integracion contra el stack local; la migracion 027 quedo aplicada con
  `supabase migration up --local`, sin `db reset`). `uv run ruff check .` -> limpio. `uv run mypy
  app` -> sin problemas en 120 archivos. `uv run lint-imports` -> los 4 contratos intactos.
  `uv run ruff format --check .` -> 19 archivos **preexistentes** sin formatear (ninguno de
  HU-10): no se tocaron. Frontend: `npm run test` -> **231 pruebas en 44 archivos**, todas
  verdes; `npm run typecheck`, `npm run lint` y `npm run verificar:diseno` limpios.
  Nota de entorno: el worktree no tiene `.env` (esta en `.gitignore`), asi que la suite del
  backend necesita `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` y
  `SUPABASE_JWT_SECRET`, y la del frontend `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`
  y `VITE_API_BASE_URL`.
- **L11b** (hueco que cerro el padre al pausar el writer): faltaba la prueba del **SP-08**
  (el reanálisis que falla a mitad). Se agrego a `tests/integration/test_reanalisis.py`: el
  fallo deja el documento en `error`, el analisis anterior sigue vigente y el reanálisis se
  puede reintentar. Con ella, CA-06 tiene prueba y no solo argumento.
- **L12** (corte de la entrega): la rama son **12 commits** (11 tras el rebase, mas el `fix` del
  linter) y unas **5.020 lineas** de cambio sobre `main`.
  Es mas que el corte de 400 lineas que se usa para un PR, asi que la forma de publicacion la
  decide el usuario: el PR puede ir completo (12 commits) o encadenado. El limite de la
  verificacion automatica esta cubierto; la **verificacion manual en el navegador** ( reanálisis
  de punta a punta con un PDF real) queda pendiente: el pipeline y la UI ya estan, pero el
  camino completo con el motor en el equipo no se ha ejecutado a mano.
- **L13** (dos arreglos que hizo el padre al pausar el writer): `ConsultarEstadoReanalisis` y
  `CompararAnalisisDocumento` no exigian permiso; ahora exigen `documentos.analizar` (deny by
  default, y el permiso se comprueba en el caso de uso). Y las columnas de las tablas nuevas se
  movieron al modulo compartido `adapters/supabase/columnas.py` (Gate 4.2 del checklist).
- **L14** (main se movio, 2026-11-29) **HU-09 fue mergeado** (`ad584c1`, PR #41) mientras HU-10
  estaba en curso: la rama quedo con base `0b9caf6`, o sea 11 commits por detras del main actual.
- **L15** (rebase, 2026-11-29) La rama se rebaseo sobre `main@ad584c1`. **Dos conflictos
  reales**, ambos resueltos a mano:
  - `backend/tests/contract/openapi.json` y `frontend/src/api/types.ts`: son **generados**, no se
    resuelven a mano: se regeneran (`ACTUALIZAR_CONTRATO=1 uv run pytest tests/contract` y
    `npm run api:types`).
  - `frontend/src/views/DocumentoDetalleView.vue`: HU-09 lo reescribio entero (872 lineas). Se
    tomo **la version de HU-09** y se le volvio a aplicar la accion de reanálisis: la consulta
    del estado, el `puedeReanalizar` (estado de la API **y** permiso) y el boton. El archivo de
    pruebas tambien lo habia creado HU-09: se tomo su version y se le agregaron las pruebas de
    HU-10.
  - `deps.py`, `schemas/documentos.py` y `use_cases/documentos.py` **auto-mergearon** sin
    conflicto: HU-09 no toca `RegistrarAnalisis` ni su recurso.
  - Despues del rebase: **448 pruebas del backend** en verde y **257 del frontend** (45
    archivos), mas `ruff`, `mypy`, `lint-imports`, `typecheck`, `lint` y el verificador de diseno
    limpios. Quedo un `fix` (`ba439b1`) por una linea de mas de 100 caracteres.
- **L16** (que sigue pendiente) La **verificacion manual en el navegador**: el reanálisis de
  punta a punta con un PDF real y el motor en el equipo. La automatizacion esta; el camino a
  mano no se ha ejecutado. Y la rama sigue **sin pushear**: el push y el PR son del usuario.
