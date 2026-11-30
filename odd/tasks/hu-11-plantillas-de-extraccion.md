# HU-11 — Plantillas de extracción

Documento de feature de la implementación de `docs/HU/HU-11-plantillas-de-extraccion.md`.
Se continua desde el checkout raiz, rama `feat/hu-11-plantillas-de-extraccion`, basada en
`main@f76f53b` (HU-13 incluido). El worktree temporal ya no es el entorno de trabajo.

---

## Specs

Las specs citan textos literales de `docs/HU/HU-11-plantillas-de-extraccion.md`. Cada `S#` es una
unidad de trabajo.

### S1 — Alcance y ubicacion

Peticion literal del usuario: "vale entonces hagamos lo mismo crea una nueva rama a partir de main
que ya tiene el hu9 tambien si quieres actualiza el hu10 pero como estare trabajaando en ese puede
que sea modificado a futuro y comienza a trabajar en el hu11".

- HU-11 se construye **desde `main`**, en una rama propia.
- Lo que HU-11 necesite de HU-10 y no exista en `main` **no se reimplementa**.

### S2 — La identidad de una plantilla es (organizacion, nombre)

La version es una **columna de la misma tabla** (`plantillas_extraccion`), no una tabla aparte. No
hay columna que agrupe las versiones, asi que el par **(organizacion_id, nombre)** es la identidad de
una plantilla.

> "**Como se versiona.** La version es una **columna de la misma tabla**, no una tabla aparte: cada
> edicion inserta una fila nueva con `version = version_anterior + 1`, y las filas anteriores se
> conservan con `activa = false`."

- Editar **no cambia el nombre**: crea una version nueva del mismo nombre. El nombre no forma
  parte del contrato de edicion; si el cliente lo manda, se ignora (CE-04 dice que la
  organizacion del cliente se ignora, y el nombre juega el mismo papel).
- El nombre duplicado en la misma organizacion es **409** (SP-09).

### S3 — Una sola version activa, garantizada en la base

> "Dado una plantilla con varias versiones, cuando se consulta, entonces exactamente una version
> tiene `activa = true`"

- La garantia es **un indice unico parcial**, no solo una comprobacion del caso de uso: la base
  tiene que impedir dos versiones activas aunque dos admins editen a la vez (SP-10).
- El indice cubre tambien las plantillas del sistema (`organizacion_id` nulo), que en Postgres
  NO colisionan entre si en un indice normal porque `NULL != NULL`: la clave usa
  `coalesce(organizacion_id, ...)`.

### S4 — Editar es atomico

> "Dado una plantilla con version activa, cuando se edita y la insercion de la version nueva falla,
> entonces la version anterior sigue activa y no queda ninguna version a medias"

- Desactivar la version anterior e insertar la nueva es **una sola transaccion**, y en la v1 eso es
  una RPC de Postgres (`SKILL.md` 6.1: la atomicidad va en la funcion).
- La RPC es `security definer`, comprueba el permiso **en su cuerpo**, y tiene el ACL cerrado
  (ADR-37): `revoke` a `public` y a `anon`, `grant` a `authenticated`.

### S5 — Activar y desactivar tambien son atomicos

> "El administrador elige una version anterior y la activa. El backend desactiva la version activa
> actual y activa la elegida, en una transaccion."

> "Se **desactiva** la plantilla que esta en uso | Se permite. Los analisis en curso usan la version
> que ya tenian en memoria; los nuevos fallan con 422 hasta que se active una version | 200 / 422"

- Activar y desactivar son la misma operacion con un parametro, en una RPC.

### S6 — El esquema se valida contra el subconjunto del motor

> "Dado un esquema con `oneOf`, cuando se intenta guardar, entonces la respuesta es 422 y nombra la
> construccion no soportada y no se guarda ninguna version"

> "Un esquema con construcciones que el motor no soporta es un error de guardado, no un fallo de
> ejecucion posterior."

- El subconjunto admitido es el de `SKILL.md` 10.3: `type`, `properties`, `required`, `items`,
  `enum`, `additionalProperties: false`, `type: ["string","null"]`. Se rechazan `oneOf`, `anyOf`,
  `allOf`, `not`, `patternProperties`, `dependentSchemas` e `if/then/else`.
- **La validacion es del backend** (supuesto 4 de la HU): el cliente no es una frontera de
  confianza. No existe hoy ninguna funcion que valide el **esquema de la plantilla** contra el
  subconjunto: hay que escribirla, y el error **nombra** la construccion prohibida.
- El mensaje de error 422 es de dominio (`EsquemaPlantillaInvalidoError`), no una prosa suelta.

### S7 — Los limites de la plantilla

| Parametro | Valor | Nota |
|---|---|---|
| `version_inicial` | 1 | La primera version de toda plantilla. La asigna el servidor (CE-01) |
| `max_campos_por_plantilla` | 30 | `[PROPUESTO]` en la HU. **Supuesto aplicado**: 30, como constante del dominio |
| `max_longitud_instruccion` | 4000 | `[PROPUESTO]` en la HU. **Supuesto aplicado**: 4000, como constante del dominio |
| `plantilla_semilla_v1` | incluida | `[DECIDIDO]`: ya se siembra en `supabase/seed.sql` y en la migracion 021 |

- La version y la `activa` las asigna el servidor; si el cliente las manda, se ignoran (CE-01,
  CE-02).

### S8 — Permisos

> "Dado un usuario sin `plantillas.editar`, cuando llama a `POST /api/v1/plantillas` por la API,
> entonces la operacion se deniega aunque el router lo permitiera"

- `plantillas.editar` para crear, editar, activar y desactivar. Lo tiene **solo admin**.
- `plantillas.ver` para leer (listar y detalle). Lo tienen los tres roles.
- El permiso se comprueba **en el caso de uso**, antes de consultar la fila (ADR-30).

### S9 — Caminos tristes

| Caso | Comportamiento | Codigo |
|---|---|---|
| SP-01 | Sin `plantillas.editar` | 403 |
| SP-02 | El esquema no es JSON valido | 422 con el error de parseo |
| SP-03 | El esquema usa `oneOf` u otra construccion no soportada | 422 **nombro la construccion** |
| SP-04 | El esquema tiene mas campos que el maximo | 422 |
| SP-05 | La instruccion es demasiado larga | 422 |
| SP-06 | La plantilla es de otra organizacion | 404 |
| SP-07 | Se edita una plantilla del sistema (`organizacion_id` nulo) sin ser admin | 403 |
| SP-08 | Se edita una plantilla que no existe | 404 |
| SP-09 | El nombre ya existe en la organizacion | 409 |
| SP-10 | Dos admins editan a la vez | 409, resuelto por el indice unico de version activa |
| SP-11 | La plantilla no tiene ninguna version activa | 422 al analizar con ella |
| SP-12 | Se desactiva la plantilla que esta en uso | Se permite; los analisis nuevos fallan con 422 |

### S10 — Sin version activa, el analisis falla con explicacion

> "Dado una plantilla sin version activa, cuando se intenta analizar con ella, entonces la respuesta
> es 422 y dice que la plantilla no tiene version activa"

- **Decision de resolucion (ADR):** la plantilla de la organizacion **tapona** la del sistema,
  este o no activa. Si la organizacion tiene una plantilla y ninguna de sus versiones esta activa,
  el analisis falla con **422**, y **no** cae en silencio a la plantilla del sistema.
- Si la organizacion no tiene ninguna plantilla, se usa la del sistema; si tampoco hay, 404.

### S11 — Desactivar no rompe los analisis

> "Dado una plantilla con 200 analisis asociados, cuando se desactiva, entonces los 200 analisis
> siguen consultables y muestran su version"

- Desactivar cambia `activa`; no borra ni toca `analisis_documentos`. No hay endpoint de borrado
  (CE-05): una plantilla con analisis asociados no se borra nunca.

### S12 — Los endpoints

| Metodo | Ruta | Que hace | Permiso |
|---|---|---|---|
| GET | `/api/v1/plantillas` | Lista las plantillas visibles con su version y si estan activas | `plantillas.ver` |
| POST | `/api/v1/plantillas` | Crea una plantilla (version 1, activa) | `plantillas.editar` |
| GET | `/api/v1/plantillas/{id}` | Detalle: la plantilla, sus versiones y cuantos analisis uso cada una | `plantillas.ver` |
| PUT | `/api/v1/plantillas/{id}` | Edita creando una version nueva | `plantillas.editar` |
| PUT | `/api/v1/plantillas/{id}/versiones/{version}/activar` | Activa esa version | `plantillas.editar` |
| PUT | `/api/v1/plantillas/{id}/versiones/{version}/desactivar` | Desactiva esa version | `plantillas.editar` |

- Las dos ultimas rutas **no existian** en `docs/ARQUITECTURA.md`: se agregan al contrato (y son
  un ADR, porque cambian el contrato de la API).
- `GET /api/v1/plantillas/activa` (la que usa el pipeline) **no cambia de nombre**: cambia su
  semantica interior por la regla de resolucion de S10.
- El envelope es el de siempre (`SKILL.md` 1.9) y los recursos son la frontera de seguridad: de la
  plantilla sale lo que el cliente necesita, no columnas internas.

### S13 — El frontend: dos pantallas y un componente que falta

- El mapa de pantallas de `docs/ARQUITECTURA-FRONTEND.md` ya contempla las dos:
  `/plantillas` (HU-11, `plantillas.ver`) y `/plantillas/:id` (HU-11, `plantillas.editar`). Hoy no
  existe ninguna.
- La pantalla de lista muestra las plantillas visibles, de que organizacion es cada una (EC-02) y si
  esta activa.
- La pantalla de edicion tiene: nombre (solo al crear), instruccion y **esquema JSON** (texto), con
  el error **en el campo** y siempre visible.
- **Falta el componente `CampoAreaTexto`**: el inventario del sistema de diseno lo pide para "el
  esquema de una plantilla" y no existe. Se crea, con las reglas del sistema (etiqueta arriba,
  campo de 32 px, esquina recta, foco con anillo de 2 px, ayuda debajo).
- La edicion del **esquema** es JSON a mano (fuera de alcance 1: no hay editor visual).
- Reglas que aplican: un solo boton primario por pantalla, los tres estados obligatorios (Cargando,
  EstadoVacio, AvisoEnLinea), sin glassmorfismo, sin esquinas redondeadas, sin emoji.

### S14 — La comparacion con la HU ya implementada

- HU-10 ya leo la plantilla activa (`GET /plantillas/activa`) y el reanálisis compara por
  `plantilla_version`. HU-11 **no** reimplementa nada de eso: cambia la regla de resolucion (S10) y
  el `ConsultarPlantillaActiva` que ya existe.
- `plantillas.editar` es un permiso **nuevo** para el frontend: el boton de editar se habilita con
  `permisos.tiene('plantillas.editar')`.

---

## Tasks

| ID | Spec | Tarea | Ruta | Commit |
|---|---|---|---|---|
| T1 | S2, S3 | Migracion `029_plantillas_version_activa.sql`: indice unico de version activa y las dos RPC | inline (parent) | `f5e2deb` |
| T2 | S6, S7 | Servicio de dominio que valida el esquema de la plantilla contra el subconjunto del motor | writer backend | `fd14940` |
| T3 | S8, S9, S10, S11 | Casos de uso: listar, detalle, crear, editar, activar y desactivar | writer backend | `981feb5` |
| T4 | S4, S5 | RPCs de Postgres: editar (desactivar + insertar) y cambiar la version activa | inline (parent) | `f5e2deb` |
| T5 | S12 | HTTP: router, schemas y recursos de las seis rutas | writer backend | `63ad507` |
| T6 | S1..S12 | Pruebas de backend de los criterios de aceptacion y de los caminos tristes | raiz, `backend/tests/integration/test_plantillas.py` | en curso |
| T7 | S13 | Frontend: servicio de plantillas, componente `CampoAreaTexto` y las dos pantallas | writer frontend | `b3de88d`, `bea5800`, `eb74746` |
| T8 | S13 | Pruebas de frontend de las dos pantallas | writer frontend | `9544444` |
| T9 | S10, S12 | Documentacion: ADR-50 a ADR-53 y ADR-55, contrato de endpoints y este documento | inline (parent) | este commit |
| T10 | S1..S14 | Verificacion completa: pytest, ruff, mypy, lint-imports, test/typecheck/build del frontend | inline (parent) | este commit |

---

## Log

- **L1** (peticion del usuario, literal): "vale entonces hagamos lo mismo crea una nueva rama a partir
  de main que ya tiene el hu9 tambien si quieres actualiza el hu10 pero como estare trabajaando en
  ese puede que sea modificado a futuro y comienza a trabajar en el hu11"
- **L2** (ubicacion, actualizado 2026-11-29): checkout raiz `C:/Users/Johan/Documents/Proyectos/Risk-app`,
  rama `feat/hu-11-plantillas-de-extraccion`, rebasada sobre `main@9300753` (HU-10 incluido).
- **L3** (evidencia, mapeo del codigo): la tabla `plantillas_extraccion` ya existe con `version` como
  columna; **no** existe el indice de version activa unica; **no** existe ninguna RPC de plantillas;
  el unico endpoint es `GET /api/v1/plantillas/activa`.
- **L4** (evidencia, mapeo del codigo): el permiso `plantillas.editar` ya existe en la matriz y lo
  tiene **solo admin**; `plantillas.ver` lo tienen los tres roles.
- **L5** (evidencia, mapeo del codigo): **no existe** ninguna funcion que valide el esquema de una
  plantilla contra el subconjunto del motor. `validacion_analisis.py` valida un **valor** contra un
  esquema, que es otra cosa.
- **L6** (decision): la identidad de una plantilla es (organizacion, nombre) y editar no cambia el
  nombre. Sin columna que agrupe versiones, el nombre es lo que las agrupa.
- **L7** (decision): la plantilla de la organizacion **tapona** la del sistema, este o no activa. Sin
  version activa, el analisis falla con 422 en vez de caer en silencio a la del sistema (S10).
- **L8** (decision): activar y desactivar son una RPC con un parametro; editar es otra RPC que
  desactiva e inserta. Las dos son `security definer` con el ACL cerrado (ADR-37).
- **L9** (hueco de la HU): la HU 7.4 describe activar una version pero la ruta no estaba en el
  contrato de la API. Se agregan `PUT /plantillas/{id}/versiones/{version}/activar` y
  `.../desactivar`, y queda como ADR.
- **L10** (supuestos explicitos): `max_campos_por_plantilla = 30` y
  `max_longitud_instruccion = 4000` son `[PROPUESTO]` en la HU: se aplican como constantes del
  dominio y quedan anotadas como supuesto.
- **L11** (numeracion de ADR, 2026-11-29): `main` termina en **ADR-47**, y la rama de HU-10
  agrega **ADR-48 y ADR-49**. HU-11 nace de `main`, asi que si usara 48 y 49 **colisionaria**
  con HU-10 al fusionarse. Por eso HU-11 empieza en **ADR-50**: el hueco (48 y 49) es de HU-10
  y queda explicito. Los ADR de HU-11 son ADR-50 (identidad y version activa unica), ADR-51
  (editar es atomico, en una RPC), ADR-52 (la plantilla de la organizacion tapona la del
  sistema) y ADR-53 (el esquema se valida en el backend).
- **L12** (ubicacion al inicio): HU-11 se desarrollo inicialmente en un worktree temporal separado;
  despues el usuario pidio continuar en el checkout raiz. Se preservaron los cambios locales ajenos.
- **L13** (numeracion de la migracion, 2026-11-29): la migracion de HU-11 es la **029**, no la 028.
  La rama de HU-10 (en la raiz) ya usa el 027, y el CLI de Supabase lleva el control por el
  **prefijo numerico**: dos migraciones con el mismo numero hacen que la segunda se salte en
  silencio y el esquema queda a medias. Con 029 no hay choque. Si HU-10 gana otra migracion,
  puede usar el 028 sin problema.
- **L14** (entorno): el worktree de HU-11 **no necesita** los contenedores `risk-app-api` ni
  `risk-app-frontend-dev`: son los de la raiz (con HU-10) y quedan corriendo ahi. Lo que si se
  necesita es el stack local de Supabase (`supabase_db_risk-app`, `supabase_auth_risk-app`,
  `supabase_rest_risk-app`, `supabase_storage_risk-app`), que es compartido: las pruebas de
  integracion hablan con el por HTTP y la API se levanta en proceso, sin contenedor.
- **L15** (la migracion 029, aplicada a mano): el CLI no pudo aplicarla: la base local tiene la
  **027** de HU-10 aplicada, y el worktree de HU-11 (que sale de `main`) no tiene ese archivo, asi
  que el CLI decia "Remote migration versions not found in local migrations directory". Se aplico
  con `psql` sobre el contenedor y se registro en `supabase_migrations.schema_migrations` a mano
  (`029 | plantillas_version_activa`). Las dos funciones y el indice quedaron verificados en la
  base. **Aviso para el usuario:** un `supabase db reset` desde la raiz reaplica solo las
  migraciones de la raiz, asi que la 029 desaparece de la base y hay que volver a aplicarla.
- **L16** (estado al pausar los workers, 2026-11-29): el usuario pidio pausar los dos writers y
  commitear lo hecho. Quedo **completo**: el dominio (validacion del esquema, puertos, errores),
  los seis casos de uso, el adaptador, las seis rutas HTTP, la migracion con las dos RPC y el
  indice, el frontend completo (servicio, `CampoAreaTexto`, listado y editor) y sus pruebas.
  Quedo **pendiente**: **las pruebas de backend de HU-11** (T6). El writer de backend se pauso
  justo antes de escribirlas, asi que **ningun criterio de aceptacion de la HU tiene todavia una
  prueba de backend**: el codigo esta verificado por `mypy`, `ruff`, `lint-imports` y por las
  405 pruebas del resto de la suite, pero el comportamiento propio de HU-11 todavia no esta
  probado. Es el primer trabajo al retomar.
- **L17** (verificacion, 2026-11-29): `pytest` -> **405 passed** (el unico rojo era el snapshot
  del contrato, regenerado); `ruff check` limpio (hubo una linea de mas de 100 caracteres, corregida);
  `mypy` sin problemas en 115 archivos; `lint-imports` con los 4 contratos intactos. Frontend:
  `npm run test` -> **279 pruebas en 48 archivos** verdes; `npm run lint` limpio;
  `npm run verificar:diseno` -> 108 archivos sin violaciones. El `typecheck` del frontend queda en
  rojo **solo** por las rutas nuevas, que ya estan en `frontend/src/api/types.ts` (regenerado en
  `a6a3d7d`): con los tipos regenerados deberia pasar, y queda por confirmar con el typecheck
  completo.
- **L18** (numeracion de ADR): HU-11 usa **ADR-50 a ADR-53**, porque `main` termina en ADR-47 y la
  rama de HU-10 agrega ADR-48 y ADR-49. Si las dos ramas se fusionan, los numeros no colisionan.
- **L19** (T6, 2026-11-29): se agregaron pruebas de integracion para creacion y valores autoritativos,
  versionado inmutable, validacion `oneOf` sin escritura, permisos, nombre duplicado, aislamiento
  entre organizaciones, rechazo de edicion de la semilla, desactivacion sin version activa y
  disponibilidad de la semilla. Las 9 pruebas pasan contra Supabase local. El request schema habia
  configurado `extra="forbid"`, contradiciendo CE-01, CE-02 y CE-04: ahora ignora esos campos como
  requiere la HU. OpenAPI y los tipos TypeScript se regeneraron. T6 sigue en curso: faltan caminos
  tristes y evidencia de atomicidad.
- **L20** (filtro y seeder, 2026-11-29): el filtro de documentos usa un selector legible con las
  versiones que tienen analisis visibles; busca tanto en `analisis_documentos` como en
  `analisis_historial`. El seeder `backend/scripts/seed_plantillas_ejemplo.py` crea cinco ejemplos
  idempotentes para una organizacion indicada y solo cambia la plantilla activa si se ejecuta con
  `--activar`. No reasigna ni falsifica analisis existentes. Se ejecuto para la organizacion
  `Equipo de Validacion`; creo cinco ejemplos sin activar ni desactivar plantillas.
- **L21** (plan y base de rama, 2026-11-29): `origin/main` sigue en `f76f53b`; el commit
  `c74ce17` con `docs/PLAN-IMPLEMENTACION.md` vive en `origin/docs/plan-implementacion`, no en main.
  El archivo local sin seguimiento coincide con ese commit y se preserva. El plan reserva ADR-54
  para HU-13, por lo que la decision del filtro se registra como ADR-55. No habia commits nuevos de
  main para rebasar HU-11.
- **L22** (seleccion al analizar, 2026-11-29): la pantalla de analisis ofrece las versiones
  activas por nombre/version del grupo aplicable y mantiene la eleccion en ese analisis. El backend
  valida el ID bajo RLS, el tenant, la precedencia organizacion/sistema y el estado activo antes de
  validar el esquema, sin cambiar el estado de otras plantillas; el reanalisis sigue usando la
  activa por HU-10. ADR-56 registra esta semantica. El seeder acepta
  tambien `--organizacion-id`, porque la base local tiene multiples organizaciones con el mismo
  nombre.
- **L23** (editor de plantilla, 2026-11-29): al consultar un detalle sin version activa, el
  contrato trae la version representativa y el historial, pero no `instruccion`/`esquema` sueltos.
  El parser del frontend debe tomar esos campos de la version representativa (`version`), no solo
  de una activa; asi se puede revisar y editar una plantilla inactiva sin mostrar campos vacios.
