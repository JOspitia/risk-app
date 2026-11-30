# Decisiones pendientes — Risk-app

> Preguntas abiertas que cambian la implementacion, y el historial de las ya cerradas.
> Cada una dice **que se decide**, **por que importa**, **que se asume mientras no se
> cierre** y **que bloquea**.

- **Estado:** vigente
- **Ultima actualizacion:** 2026-11-29

Cuando una pregunta se cierra: se responde aqui, se registra como ADR en
[ARQUITECTURA.md](ARQUITECTURA.md#10-registro-de-decisiones-adr) y se actualiza el documento
afectado.

---

## Resumen

| ID | Pregunta | Impacto | Estado |
|---|---|---|---|
| DP-01 | Arquitectura del backend: hexagonal o en capas | Alto | **Cerrada** — hexagonal (ADR-02) |
| DP-02 | Modo de ejecucion del LLM en la v1 | Alto | **Cerrada** — navegador (ADR-06) |
| DP-03 | Tipo de documentos: digitales, escaneados o ambos | Alto | **Cerrada** — solo digitales (ADR-11) |
| DP-04 | Politica de visibilidad y roles | Alto | **Cerrada** — el permiso decide (ADR-12, ADR-13, ADR-17) |
| DP-05 | Autenticacion | Alto | **Cerrada** — Supabase Auth (ADR-05) |
| DP-06 | Donde corre el backend | Alto | **Cerrada** — Vercel + Supabase (ADR-07) |
| DP-07 | Que hace exactamente el LLM con cada bloque | Medio | **Cerrada** — resumenes por bloque en un JSON (ADR-15) |
| DP-08 | Hardware de los equipos de los usuarios | Medio | **Cerrada** — 8 a 16 GB, equipos de oficina |
| DP-09 | Formato de la entrega de resultados | Bajo | **Cerrada** — JSON mapeado por DTO (ADR-15) |
| DP-10 | Modelo por defecto y como se elige | Medio | **Cerrada** — default + panel de configuracion (ADR-16) |
| DP-11 | Caminos disponibles para quien no tiene WebGPU | Alto | **Cerrada** — solo navegador (ADR-19) |
| DP-12 | Presupuesto de tiempo de analisis | Medio | **Cerrada** — trabajo asincrono y progreso (ADR-14) |
| DP-13 | Que pasa con los resultados cuando cambia la plantilla | Bajo | **Cerrada** — se guardan los documentos (ADR-20) |
| DP-14 | Alta de usuarios desde la app | Medio | **Cerrada** — contrasena autogenerada por correo (ADR-18) |
| DP-15 | Politica de retencion de los documentos archivados | Medio | **Cerrada** — supuesto por defecto (ADR-22) |
| DP-16 | Que hacen las sondas de salud y de disponibilidad | Medio | **Cerrada** - dos sondas: supervivencia y disponibilidad |
| DP-17 | Divergencias entre la HU-01 y otros documentos normativos | Bajo | **Cerrada** — manda el documento mas especifico |
| PP-24 | Clonacion/versionado de pentest | Alto | **Cerrada** — hereda servicio, owner y nombre; incrementa version numerica final; no copia fechas ni hallazgos |
| PP-25 | Cardinalidad de reportes y pentests | Alto | **Cerrada** — un PDF corresponde a una version/reporte; clonar crea el siguiente reporte y enlaza su origen |
| PP-26 | Fecha manual de vencimiento y agrupacion de seguimientos | Medio | **Cerrada** — vencimiento opcional/manual; seguimientos repetibles sin periodicidad calculada |
| PP-27 | Plantillas de correo reutilizables | Medio | **Abierta** — alcance, permisos y campos editables |

---

# Cerradas

## PP-24 — Clonacion/versionado — CERRADA

**Decision.** El formulario de clonacion hereda servicio, nombre del reporte y owner
principal; incrementa el ultimo segmento numerico de la version. Deja en blanco la fecha del
reporte y el vencimiento para que correspondan al nuevo pentest. Las versiones no numericas
quedan editables sin incremento automatico. Nunca hereda hallazgos ni archivos PDF.

**Motivo y reflejo.** Los hallazgos pertenecen a la evidencia de un PDF concreto; reutilizarlos
en otra evaluacion afirmaria que fueron detectados en un documento nuevo. La relacion
`pentest_origen_id` deja trazabilidad sin mezclar vulnerabilidades. Formulario en
`frontend/src/views/DocumentoNuevoView.vue`; prueba en `DocumentoNuevoView.spec.ts`.

## PP-25 — Cardinalidad de reportes — CERRADA

**Decision.** Cada PDF cargado es una version/reporte que funciona como unidad de pentest.
Las vulnerabilidades se asocian a ese reporte mediante `documento_id`; un clonado crea otro
documento y enlaza el origen. Esta HU no admite multiples PDFs fuente dentro de una misma
version de pentest.

**Motivo y reflejo.** El cliente definio un PDF nuevo por reporte y que sus vulnerabilidades
pertenecen a ese reporte. Este modelo conserva la identidad del riesgo dentro del documento
y evita mezclar evidencia entre PDFs. ADR-53, migracion 032 y filtro por `documento_id`.

## PP-26 — Vencimiento y periodicidad — CERRADA

**Decision.** La fecha de vencimiento es opcional y la ingresa una persona. Guardar un
seguimiento no crea fechas futuras ni calcula periodicidad; cada seguimiento tiene su propia
marca temporal de creacion.

**Motivo y reflejo.** Una cadencia automatica no fue solicitada y podria inventar una politica
de remediacion. `fecha_vencimiento` y `creado_en` conservan por separado la fecha manual del
reporte y la fecha real del seguimiento. ADR-54.

## DP-01 — Arquitectura del backend — CERRADA

**Decision.** `[DECIDIDO]` **Hexagonal (puertos y adaptadores).** ADR-02, 2026-11-27.

**Por que.** Hay tres adaptadores de salida intercambiables (Supabase, motor LLM,
almacenamiento) y dos modos de ejecucion del pipeline (navegador y servidor). La version en
capas resolveria el modo doble con banderas `if` repartidas por los servicios; con puertos
se resuelve con un adaptador mas. Ademas, el dominio se prueba sin base de datos ni red.

**Como se refleja en el codigo.** `domain/` sin dependencias de framework; los puertos los
define el dominio; `application/` con los casos de uso; `adapters/` con FastAPI, Supabase,
LLM y ETL. La tabla de mapeo contra la version en capas esta en `ARQUITECTURA.md` seccion
2.3, y los contratos del skill original se conservan mapeados uno a uno.

**El criterio de decision fue el costo de revertir.** Cambiar de estilo arquitectonico con
codigo escrito es caro; decidirlo antes de escribir la primera linea es gratis.

## DP-02 — Modo de ejecucion del LLM en la version 1 — CERRADA

**Decision.** `[DECIDIDO]` **El LLM se ejecuta en el navegador del usuario** (WebLLM sobre
WebGPU). ADR-06, 2026-11-27.

**Por que.** Tres razones se alinearon:

1. **Privacidad.** El documento no sale del equipo del usuario. Es la forma mas fuerte de
   cumplir el requisito critico.
2. **Costo.** No hay GPU que pagar. Los ~200 usuarios aportan su propio hardware.
3. **Despliegue.** Encaja con Vercel: la API solo recibe resultados ya calculados, asi que
   no necesita procesos largos ni cola de tareas.

**Como se refleja en el codigo.** El pipeline ETL + LLM vive en el frontend, en un Web
Worker. La API expone `POST /api/v1/documentos` para registrar resultados ya validados. El
modo `servidor_python` queda como un adaptador mas para la v2.

**Consecuencia asumida.** WebGPU no esta en todas las plataformas (~88.6% de cobertura
global). El camino alterno esta en DP-11.

## DP-05 — Autenticacion — CERRADA

**Decision.** `[DECIDIDO]` **Supabase Auth emite el JWT; el backend lo valida y lo reenvia a
Postgres para que RLS filtre.** ADR-05, 2026-11-27.

**Por que.** Una sola fuente de identidad. RLS deja de depender del codigo de aplicacion.
El hashing de contrasenas y la tabla de sesiones revocables quedan **fuera del alcance**, no
se mantienen como texto decorativo.

**Como se refleja en el codigo.** El backend valida firma, `exp`, `aud` e `iss` del token de
Supabase, resuelve el perfil (rol, `organizacion_id`) y construye el `AuditContext`. Nunca
usa la `service_role` para atender peticiones de usuario final; esa llave queda confinada al
adaptador de administracion (DP-14).

## DP-06 — Despliegue — CERRADA

**Decision.** `[DECIDIDO]` Despliegue en niveles. ADR-04, ADR-07, 2026-11-27.

| Nivel | Componente | Plataforma v1 |
|---|---|---|
| 1 | Frontend Vue estatico | Vercel (o cualquier CDN) |
| 2 | API FastAPI stateless | Vercel Functions (runtime de Python) |
| 3 | Datos, identidad y archivos | Supabase (Postgres + Auth + RLS + PostgREST + Storage) |
| 4 | Worker ETL con LLM hospedado | **No se desplega en la v1** (DP-11) |

**Por que.** El backend habla con Supabase **por HTTP**, no por TCP a Postgres. Eso lo deja
stateless y portable a Cloudflare Workers, Fly.io o un contenedor sin cambios de codigo. La
atomicidad de la persistencia se resuelve con funciones de Postgres (RPC), de modo que la
transaccion vive dentro de la base de datos.

**Sobre Docker.** Vercel **no** ejecuta contenedores Docker en produccion: compila desde el
codigo fuente. El `Dockerfile` sirve para el entorno local reproducible y para que el worker
de un futuro modo hospedado ya exista cuando se quiera ir a un servidor privado.

## DP-03 — Tipo de documentos — CERRADA

**Decision.** `[DECIDIDO]` **PDF con capa de texto (digitales). Sin OCR en la v1.**
ADR-11, 2026-11-27.

**Por que.** Los documentos que llegan al sistema son PDF generados digitalmente: el texto
se puede seleccionar y extraer directamente. Un escaneado se guarda como imagen y su texto
no existe hasta que alguien le haga OCR, que es un pipeline distinto.

**Como se refleja en el codigo.** Un PDF sin capa de texto se **detecta y se marca como
error explicito** (`estado = error`, `error_mensaje = "documento sin capa de texto: requiere
OCR"`), en vez de persistir un analisis vacio como si fuera valido. Ese es el fallo mas caro
del sistema porque no se ve: el documento queda "completado" y sin datos.

Cuando la operacion de OCR entre en el alcance, sera **otro adaptador de ETL**, no un
cambio en el pipeline. El puerto ya esta definido.

## DP-04 — Roles, permisos y creacion de usuarios — CERRADA

**Decision.** `[DECIDIDO]` Sistema de **roles y permisos granulares**, con la matriz en
datos, mas administracion de usuarios desde la propia aplicacion. ADR-12 y ADR-13.

**Por que.** El objetivo declarado es que el sistema sepa **que informacion puede ver cada
usuario que ingresa**, por encima del simple inicio de sesion. Y la administracion de
usuarios (crear cuentas, asignar roles) es parte del alcance.

**Como se refleja en el codigo.**

- La matriz de permisos vive en las tablas `permisos` y `rol_permisos`: agregar un permiso
  es un `insert`, no un despliegue.
- El permiso se comprueba **en el caso de uso**, no solo en el router.
- La regla de visibilidad es **"se ve lo que el permiso autoriza"**. No hay una regla fija
  de "solo lo propio" ni de "el equipo ve todo": lo decide la fila de `rol_permisos`. Por
  decision confirmada en reunion, el `analista` recibe `analisis.ver_todos` y
  `archivos.descargar`; puede consultar y descargar todo el portafolio de su organizacion
  (ADR-67). El RLS sigue impidiendo el acceso a otras organizaciones.
- Crear usuarios usa la Admin API de Supabase, a traves de un **adaptador de
  administracion** que es el unico modulo autorizado a usar la `service_role`. La excepcion
  queda documentada y acotada, con auditoria.
- La matriz inicial por rol (`admin`, `analista`, `auditor`) esta en
  `ARQUITECTURA.md` seccion 5.5.

**Pendiente de refinamiento.** Si un `auditor` ve tambien los bloques crudos o solo el
resumen consolidado.

## DP-07 — Que hace el LLM — CERRADA (para la v1)

**Decision.** `[DECIDIDO]` En la v1: el documento se divide en **50 bloques** (100 paginas a
3 por bloque), cada bloque genera un resumen, y esos 50 resumenes se consolidan en un
**JSON unico** junto con el resumen ejecutivo. ADR-15.

**Por que.** Es lo que el proyecto necesita hoy. La evolucion hacia responder preguntas
sobre el documento (RAG) **queda planteada pero no implementada**.

**Como se refleja en el codigo.** El JSON con los resumenes por bloque es el artefacto que
se guarda (`analisis_documentos.resumenes`) y el que consume la UI. Cada resumen conserva
su `indice` de bloque y su rango de paginas, que son las claves que permitiran indexar
mas adelante para el RAG. Guardarlos bien hoy es la mitad del trabajo del RAG de manana.

**Nota sobre los 50 bloques.** No es un numero fijo: sale de `total_paginas / 3` con el
tamano de bloque derivado de la ventana de contexto. Para un documento de 40 paginas
serian 20 bloques. El JSON no debe asumir 34.

## DP-08 — Hardware de los equipos — CERRADA

**Decision.** Equipos de trabajo de oficina, portatiles tipo ThinkPad, **8 a 16 GB de
RAM**. Las pruebas se hacen en un PC de prueba y los ajustes de hardware se aplican
despues.

**Por que importa.** Con 8 GB o mas y GPU con WebGPU (Chrome o Edge en Windows), el modo
navegador es viable. Los equipos de referencia son esos.

**Consecuencia.** El panel de configuracion debe **detectar** la capacidad del equipo y
sugerir el modelo que cabe, sin obligar al usuario a saber de VRAM.

## DP-09 — Entrega de resultados — CERRADA

**Decision.** `[DECIDIDO]` **El resultado es un JSON con las respuestas**, y se mapea con un
**DTO** para generar las respuestas de la API. ADR-15.

**Como se refleja en el codigo.** El JSONB de la base es un detalle de persistencia. El DTO
(`AnalisisResource`) es el contrato publico: decide que sale, y absorbe los cambios de
forma del JSON sin que el frontend se entere. Regla vigente: agregar un campo a la entidad
**no** lo agrega al DTO.

## DP-10 — Modelo por defecto y seleccion — CERRADA

**Decision.** `[DECIDIDO]` Hay un **modelo por defecto implementado**, y un **panel de
configuracion del motor** donde el usuario elige que modelo se ejecuta y ajusta sus
parametros. ADR-16.

**Como se refleja en el codigo.** El panel (`MotorConfigView`) ofrece: selector de modelo,
tamano de bloque, solapamiento, ventana de contexto y temperatura. La configuracion se
guarda por usuario o por organizacion y se aplica sin redesplegar.

**Complemento recomendado.** La app detecta la capacidad del equipo al entrar y **sugiere**
un modelo, dejando el selector por encima. Detectar es una ayuda; obligar a que cada
usuario investigue cuanta VRAM tiene antes de empezar es una barrera de adopcion.

## DP-12 — Tiempo de analisis y seguimiento — CERRADA

**Decision.** `[DECIDIDO]` El analisis entra en una **cola asincrona**, de modo que la app
siga funcionando mientras se procesa un documento, y se reporta **porcentaje de avance,
tiempo transcurrido y lista de actividades realizadas**. ADR-14.

**Como se refleja en el codigo.** La tabla `trabajos` y `trabajo_actividades`, el endpoint
`GET /api/v1/trabajos/{id}`, y la cola `pgmq` dentro de Postgres. Detalle completo en
`ARQUITECTURA.md` seccion 6.7.

**Un modelo unico para los dos modos.** El modo navegador no tiene cola, pero escribe en
la misma tabla `trabajos` y reporta por el mismo endpoint. La UI consume un solo contrato,
cualquiera que sea el modo.

**Lo que queda para el usuario final.** La UI debe mostrar: barra de progreso con
porcentaje, el paso actual en lenguaje llano ("analizando bloque 7 de 34"), el tiempo
transcurrido, y la bitacora de actividades. Sin esto, la espera en el equipo propio se
vive como un cuelgue.

**Donde vive la cola.** Con el LLM en el navegador, la cola **no esta en el servidor**: la
ejecucion vive en un Web Worker y la cola es del lado del cliente (varios documentos se
procesan en orden). El servidor es la autoridad sobre el estado: registra el trabajo,
recibe el progreso y lo persiste. La cola `pgmq` queda documentada para un eventual modo
hospedado, pero **no se construye en la v1**.

**Trabajo abandonado.** Si el usuario cierra la pestana a mitad del analisis, el trabajo se
queda en `en_proceso` para siempre. Se resuelve con un latido por reporte de progreso y
una tarea de mantenimiento que marca como `interrumpido` los trabajos sin latido.

## DP-11 — Caminos para quien no tiene WebGPU — CERRADA

**Decision.** `[DECIDIDO]` **Solo navegador.** El proyecto **no** hospeda el modelo.
ADR-19, 2026-11-27.

**Por que.** El usuario objetivo es personal administrativo que no va a instalar un LLM ni
a tener una GPU que dimensionar. El navegador es la unica via que no exige ninguna
intervencion tecnica.

**Consecuencias que quedan aceptadas:**

- La v1 **no necesita** servidor de modelos, GPU, memoria dedicada, worker con ETL en
  Python, ni cola en el servidor. Todo cabe en Vercel y Supabase.
- **Quien no tenga WebGPU no puede usar la aplicacion.** Cobertura global ~88.6%. La
  aplicacion debe decirlo de forma explicita y sugerir Chrome o Edge, no fallar en
  silencio.
- **La primera vez se descargan 1.5 a 3 GB.** Ese es el punto de friccion real: el usuario
  tiene que entender que esta descargando un modelo, cuanto lleva, y que queda guardado
  en su equipo. La interfaz de descarga debe explicar, mostrar el progreso y confirmar la
  persistencia.
- El modo hospedado queda documentado y **no construido**, con el contrato de `trabajo`
  preparado para que anadirlo no toque los casos de uso.

## DP-14 — Alta de usuarios desde la aplicacion — CERRADA

**Decision.** `[DECIDIDO]` El `admin` crea los usuarios **desde la aplicacion**. ADR-18,
2026-11-27.

**Datos que captura:** nombres, apellido 1, apellido 2, correo, y una **contrasena
autogenerada** que se envia al correo del usuario, seguida de confirmacion de la cuenta.

**Como se refleja en el codigo.**

- El caso de uso exige el permiso `usuarios.gestionar`.
- Genera la contrasena temporal, crea el usuario en Supabase con `email_confirm = false`,
  registra el perfil, envia el correo y marca `debe_cambiar_contrasena = true`.
- **El correo es un puerto de salida**, como el LLM o la base de datos: `NotificadorCorreo`,
  con una implementacion real (Resend, SES o SMTP) y una de desarrollo que solo escribe en
  el log. Sin esa segunda, el flujo no se puede probar sin contratar un servicio.
- La `service_role` queda confinada al adaptador de administracion, con la excepcion
  documentada (ADR-13).

**Riesgo aceptado.** La contrasena autogenerada viaja en claro por el correo y queda en el
buzon. Se mitiga obligando el cambio en el primer inicio de sesion. La alternativa mas
segura es un enlace de un solo uso para que el usuario elija su clave; es un cambio de
**solo el cuerpo del correo**, ni el puerto ni los casos de uso cambian.

---

## DP-13 — Que pasa con los resultados cuando cambia la plantilla — CERRADA

**Decision.** `[DECIDIDO]` **Se guardan los documentos y los resultados con la version de
plantilla con la que se hicieron.** Un analisis viejo no se reescribe; el documento
archivado permite re-analizar cuando se quiera.

**Por que.** La idea de negocio es guardar los documentos para poder volver a ellos. Eso
resuelve la pregunta de fondo: si la plantilla cambia, el documento sigue ahi, y volver a
analizarlo es una accion, no una migracion silenciosa.

**Como se refleja en el codigo.**

- `analisis_documentos` guarda `plantilla_id` y `plantilla_version`: el resultado es
  interpretable en el contexto de la plantilla con la que se produjo.
- `documentos.ruta_archivo` guarda el objeto archivado, con la clave
  `{organizacion_id}/{usuario_id}/{documento_id}.pdf`.
- Cambiar la plantilla **no** relanza nada. El resultado anterior se conserva intacto.
- **Re-analizar** es una accion explicita del dueno o de un admin: se descarga el archivo
  (URL firmada), el navegador lo analiza de nuevo con la plantilla vigente y el resultado
  se registra como un analisis nuevo. La version anterior se conserva.

**Consecuencia de privacidad.** Re-analizar significa que **el archivo vuelve a pasar por
el equipo del usuario**. Sigue sin procesarse en ningun servidor: el navegador lo analiza
como la primera vez. El unico sitio donde el archivo esta es el almacenamiento del
proyecto.

**Lo que queda por definir.** Si la plantilla es por organizacion o global, y si el
re-analisis reemplaza el resultado anterior o convive con el. La version anterior se
conserva en ambos casos; la reemplazo queda como la opcion mas simple.

**Cerrado al escribir HU-10.** La parte que faltaba —si el reanálisis reemplaza o convive—
queda **decidida**: el resultado vigente se reemplaza y el anterior **convive en el
historial** (ADR-25, tabla `analisis_historial`). Convivir por completo en
`analisis_documentos` obligaria a relajar el `unique` sobre `documento_id` y a hacer
ambigua la pregunta "cual es el analisis del documento". Lo que sigue abierto es
**quien puede pedir un reanálisis** (PP-10) y **cuantas veces** (PP-09).



## DP-15 — Politica de retencion de los documentos archivados — CERRADA (por ahora)

**Decision.** `[DECIDIDO]` **Supuesto por defecto: los documentos se conservan hasta que el
dueno o un administrador los elimina. Sin expiracion automatica.** ADR-22.

**Por que es un supuesto y no una politica.** El proyecto se va a presentar a una empresa
real, y ahi la retencion no es una decision de ingenieria: tiene plazos, base legal y
responsabilidad. Esos datos no existen todavia, y no se inventan.

**Que pasa cuando llegue el cliente.** Se cambia el valor y se actualiza este documento en
el mismo commit, con el ADR correspondiente. La mecanica ya esta: la eliminacion es una
accion del usuario, y el trabajo de borrado (base + archivo) ya esta especificado. Anadir
una expiracion automatica es una tarea de mantenimiento mas, no un cambio de modelo.

**Lo que hay que preguntarle al cliente cuando toque:**

- ¿Cuanto tiempo se conserva un documento?
- ¿Hay base legal para conservarlos, o es una decision de la empresa?
- ¿Quien puede eliminar un documento: solo el dueno, o tambien un administrador o un
  auditor?
- ¿Hay documentos que no se pueden eliminar (por obligacion legal) y que exijan una
  retencion mayor?

## DP-16 - Que hacen las sondas de salud y de disponibilidad - CERRADA

**Decision.** `[DECIDIDO]` **Dos sondas, no una.** `GET /health` es la **sonda de
supervivencia**: mira el proceso y responde 200 siempre, sin tocar la base. `GET /ready`
es la **sonda de disponibilidad**: consulta la vista publica `public.salud` y responde
**Por que.** El `HEALTHCHECK` del contenedor (`backend/Dockerfile:114`) mira solo el codigo
de salida. Si la sonda que el contenedor consulta dependiera de la base, un tropiezo de
Supabase reiniciaria en bucle un contenedor de FastAPI que esta sano. Y al reves: una
sonda que siempre responde 200 no distingue "todo bien" de "la base no esta", que es
justo lo que el orquestador necesita para dejar de mandar trafico.

Ninguna de las dos opciones servia sola. Por eso son dos.

**Como se refleja en el codigo.**
- `backend/app/adapters/http/salud.py`: `/health` y `/ready`, las dos con el envelope.
- `backend/app/application/use_cases/verificar_disponibilidad.py`: decide y levanta
  `ServicioNoDisponibleError` (503). El caso de uso no conoce HTTP.
- `backend/app/adapters/supabase/salud.py`: consulta la vista con la **llave publica**.
  Con la de servicio, RLS no aplicaria y la sonda mentiria sobre lo que el servidor ve.
- `supabase/migrations/013_vista_publica_de_salud.sql`: la vista, legible por `anon` y
  por `authenticated`.

**Lo que se corrigio de paso.** La vista `public.salud` que la arquitectura 8.1 nombraba
no existia en ninguna migracion, y `GET /health` no la consultaba. Ahora existe, y la
consulta `/ready`.
## DP-17 - Tres divergencias entre la HU-01 y otros documentos normativos - CERRADA

**Decision.** `[DECIDIDO]` Cuando dos documentos del repo se contradicen, **manda el
que es mas especifico sobre el tema**, no el que se escribio despues. Se resolvio
cada caso asi, y se anota para que las contradicciones no se pierdan.

**Por que.** Al implementar la HU-01 aparecieron tres contradicciones entre la HU,
el `SKILL.md`, el `CHECKLIST.md` y los ADR. Ninguna era una decision nueva: las tres
ya estaban tomadas en otra parte.

| Caso | Contradiccion | Como se resolvio | Norma que manda |
|---|---|---|---|
| Llave de firma del token | HU-01 CA-13 da `SUPABASE_JWT_SECRET` por **obligatoria** | Se valida con el **JWKS del proyecto**; `SUPABASE_JWT_SECRET` solo se usa si el token declara HS256 | Gate 2 (`CHECKLIST.md`) y ADR-31 |
| Organizacion efectiva | HU-01 5.4 la deja `[PENDIENTE]`; el esquema tiene dos fuentes | Sale de `organizaciones_miembros`, con `perfiles.organizacion_id` como respaldo | `001_esquema_inicial.sql:69` y ADR-33 |
| Token de una cuenta eliminada | `SKILL.md` 13.4 pide 401; HU-01 SP-07 pide 403 `perfil_inexistente` | **403 `perfil_inexistente`** | HU-01 6 (el backend no consulta `auth.users`) |

**Como se refleja en el codigo.** El validador decide el algoritmo por la cabecera
`alg` del token, no por la presencia de una variable de entorno: el stack local de
Supabase firma con ES256 y publica su clave en el JWKS, asi que un
`SUPABASE_JWT_SECRET` presente habria rechazado todos los tokens validos. El caso de
la cuenta eliminada queda cubierto por la prueba que lo documenta.

**La HU-01 se sincronizo.** Los tres puntos que quedaban con la redaccion anterior
(CA-13, 5.4 y SP-07) se corrigieron para que el documento diga lo que el codigo hace.

---

# Abiertas

_Ninguna abierta con impacto de arquitectura. Todas estan cerradas en la seccion de arriba.
Las siguientes son preguntas de parametrizacion, no de diseno, y se responden con los datos
del cliente cuando existan._

---

# Pendientes detectados al escribir las historias de usuario

Estos no surgieron de una decision de arquitectura, sino de **escribir los caminos de
error** de cada historia. Se anotan aqui para que no se pierdan dentro de los `.md` de HU,
que son documentos de trabajo y no la fuente de verdad.

| ID | Pendiente | Surge en | Impacto |
|---|---|---|---|
| PP-01 | Un usuario puede pertenecer a **varias organizaciones** con roles distintos. El modelo `organizaciones_miembros` lo permite, pero el `perfil` tiene un solo `organizacion_id` y el `AuditContext` no define como se elige la organizacion activa | HU-01 EC-06, HU-02 EC-02 | Medio. Afecta el modelo de contexto y el aislamiento. **Supuesto aplicado en HU-01:** la organizacion efectiva es la primera membresia por orden de creacion. Sigue abierta: el usuario puede cambiar de organizacion activa, y eso es una politica del cliente |
| PP-02 | **Sesion en cookie `httpOnly`** en lugar de `localStorage` | HU-01 supuesto 5 | Bajo por ahora. Depende de la politica de seguridad del cliente |
| PP-03 | **SSO corporativo** (SAML u OIDC) | HU-01 fuera de alcance 8 | Bajo. Se resuelve con Supabase si el cliente lo pide |
| PP-04 | **Roles personalizados** creados por el administrador | HU-02 fuera de alcance 4 | Bajo. Se resuelve con una fila mas en `roles` |
| PP-05 | **Permisos individuales** por usuario, por encima del rol | HU-02 fuera de alcance 5 | Bajo. Requiere una tabla `usuario_permisos` |
| PP-06 | **Permisos de campo**: ver un dato pero no editarlo | HU-02 fuera de alcance 6 | Bajo. Es una decision de negocio, no tecnica |
| PP-07 | Un usuario **sin `organizacion_id`** puede iniciar sesion pero no operar | HU-01 SP-08 | Bajo. Falta confirmar si debe bloquearse antes |
| PP-08 | La gestion de **roles `is_system` en caliente** (sin migracion) | HU-02 supuesto 3 | Bajo. Hoy solo se cambian por migracion |
| PP-09 | El **limite de reananalisis por documento y por dia** | HU-10 variable `max_reanalisis_por_dia` | Bajo. Se fija cuando el cliente diga cuanto se reanaliza. Sin limite, el historial crece sin control. **Supuesto aplicado en HU-10:** sin limite. El reanálisis se puede pedir tantas veces como haga falta y el historial crece con cada una; SP-11 (429) **no aplica** hasta que el cliente defina el limite |
| PP-10 | **Quien puede pedir un reanálisis**: cualquiera con `documentos.analizar` o solo un admin | HU-10 variable `permitir_reanalisis` | Medio. Es una politica del cliente. El interruptor por organizacion ya esta previsto. **Supuesto aplicado en HU-10:** cualquiera con `documentos.analizar`, sin interruptor por organizacion. El permiso se comprueba en el caso de uso, no solo en el router |
| PP-11 | El **nombre definitivo del campo** que enlaza un analisis del historial con el que lo sustituyo | HU-10 seccion de modelo de datos | Bajo. Es una decision de la migracion. Se documenta `reemplazado_por` como nombre provisional. **Resuelto en HU-10:** el campo es `reemplazado_por` y ya existe en el esquema (migracion 001). La HU-10 deja de marcarlo como provisional |
| PP-12 | La **duracion de la URL firmada** de descarga | HU-09 variable `duracion_url_firmada` | Bajo. Se asume 1 hora. Confirmar con el cliente |
| PP-13 | Los **campos de riesgo concretos** que se extraen | HU-07 seccion 4, HU-10 comparacion de hallazgos, `docs/ANALISIS-REFERENCIA-VULNERABILITY-TRACKER.md` §4, `docs/CONTRATO-RESULTADO-ANALISIS.md` | **Alto.** Depende del cliente. Sin esto la plantilla de extraccion sigue siendo generica y la demo no muestra el valor real. **El analisis del prototipo aporta la forma, no la respuesta**. **Supuesto aplicado en HU-10:** la comparacion cuenta como *campos detectados* las claves distintas de `datos` con valor distinto de `null` en al menos un riesgo (ADR-49). Con la plantilla generica vigente el conteo es cero, y el aviso de "cayo el numero de campos" solo aparecera cuando el cliente defina los campos. El PDF sintético aporta un ejemplo provisional de campos (pagina 3), no una plantilla ni una rubrica aprobadas |
| PP-16 | **Que permiso exige cada operacion del catalogo de roles**: hoy la escritura pide `usuarios.gestionar` y la lectura `organizacion.gestionar` | HU-02 (alcance, seccion 2; criterio CA-09) | Bajo. **Supuesto aplicado:** el de escritura es `usuarios.gestionar` (el permiso de administracion que ya existe en la matriz) y el de lectura es `organizacion.gestionar`, que es el que nombra la HU-02 seccion 7.3. Si el cliente quiere un solo permiso para las dos, se cambia en un caso de uso |
| PP-17 | **El administrador de una organizacion puede escribir el perfil de un usuario de otra** | HU-02 (implementacion, migracion 015), HU-03 (implementacion) | Medio. La **lectura** ya queda aislada por organizacion (migracion 015). La **escritura**: la HU-03 escribe el perfil y la membresia **con el JWT del actor**, y el caso de uso comprueba la pertenencia antes de escribir, asi que la API no toca a nadie de otra organizacion. Lo que sigue abierto es la **politica** `perfiles_actualizacion`: sigue dejando que quien tenga `usuarios.gestionar` escriba cualquier perfil por PostgREST, y en eso hay que decidir 404 o 403 (ver PP-18) |
| PP-18 | **403 o 404 para un usuario de otra organizacion**: la lectura responde 404 (ADR-30) y la escritura 403 (HU-03 SP-11) | HU-03 (implementacion, seccion 11.2) | Medio. Hoy conviven los dos: el 403 dice "existe, pero no es tuyo" y el 404 no confirma nada. **Pregunta para el cliente:** ¿se unifica en 404 (la politica de no confirmar existencia) o se unifica en 403 (la distincion que quiere la HU-03)? |
| PP-19 | **Paginacion del listado de usuarios**: hoy devuelve la lista completa | HU-03 (implementacion, seccion 11.5) | Bajo. `SKILL.md` 8 pide `(page, size)` con metadatos, y el envelope (`success`, `message`, `data`, `errors`, `timestamp`) no tiene donde ponerlos. Con ~200 usuarios por organizacion la lista completa cabe. Cuando se decida la forma del envelope paginado, se aplica aqui y en el resto de listas |
| PP-20 | **El puerto SMTP del stack local**: el CLI de Supabase 3.4.0 publica el puerto HTTP de Mailpit (8025) en el 1025 del host, y su SMTP no se publica | HU-03 (implementacion, seccion 4.1) | Bajo, pero bloquea el flujo local. El buzon esta en `http://127.0.0.1:1025`; para enviar por SMTP hay que publicar el puerto SMTP del contenedor (un relé en la red de Supabase) y apuntar `EMAIL_SMTP_PORT` ahi. Las pruebas no dependen de eso: levantan su propio servidor SMTP |
| PP-22 | **La fila de `trabajos` y el `trabajo_id` del alta** | HU-06 §7.2, HU-08 §7.1, ARQUITECTURA.md §7.0 | **Cerrada — ADR-47:** el alta crea solo el documento; el trabajo nace al iniciar un análisis |
| PP-21 | **Quien puede cambiar la configuracion del motor de la organizacion**: con la regla de SP-01, el permiso `configuracion.editar` concede el ambito de organizacion, y la migracion 003 lo da tambien al rol `analista` | HU-04 (implementacion, seccion 11.2) | Medio. La matriz de `ARQUITECTURA.md` 5.5 dice para el analista "si (propia)", y con la regla de SP-01 el analista puede cambiar **la politica del equipo**. Si lo que se quiere es que solo el administrador lo haga, es la **matriz** (que vive en datos) la que hay que cambiar: `delete from rol_permisos where rol = 'analista' and permiso = 'configuracion.editar'` |
| PP-14 | **Como se comparte el algoritmo de troceado** entre Python y TypeScript | ARQUITECTURA.md 1.2, `shared/chunking-casos.json` | Medio. La estructura de carpetas ya esta decidida; falta el mecanismo |
| PP-15 | Si el **resultado del analisis tiene ciclo de vida** (estado, responsable, fecha, decision) o es solo una consulta | Analisis de referencia §6.2, `docs/CONTRATO-RESULTADO-ANALISIS.md` | **Cerrada (2026-11-29).** El resultado **tiene ciclo de vida**: lo decide el cliente y lo implementa **HU-13**. Cambia el modelo de datos (el riesgo deja de ser un `jsonb` y pasa a tener tablas propias) y exige ADR |

### PP-14 — Como se comparte el troceado entre los dos lados

**Que se decide.** El algoritmo de troceado existe en los dos lados: Python calcula el
tamano de bloque desde la ventana del modelo, y TypeScript trocea el PDF en el
navegador. Python y TypeScript no pueden importar el mismo archivo.

**Por que importa.** Si los dos lados divergen, el sintoma no es "el bloque es
distinto": es que un bloque que el backend espera de 3 paginas llega con 4, el Reduce
mezcla paginas que no pertenecen al mismo contexto, y el analisis sale con datos
contradictorios entre bloques. En el navegador eso es muy dificil de diagnosticar.

**Lo que ya esta decidido** (`[DECIDIDO]`, no es parte de esta pregunta):

- El algoritmo vive en los dos lados, en codigo propio de cada uno.
- La **verificacion** es compartida: `shared/chunking-casos.json` tiene entradas y
  salidas esperadas, y las corre `pytest` en Python y `vitest` en TypeScript. Si los dos
  lados divergen, uno de los dos falla. Eso es exactamente el error que quiero que se
  detecte.

**Lo que falta decidir.** El **mecanismo** de compartir el codigo, que tiene tres vias:

| Via | Como funciona | A favor | En contra |
|---|---|---|---|
| **A. Codigo duplicado + casos dorados** | Cada lado tiene su implementacion; `shared/chunking-casos.json` obliga a que se comporten igual | Simple, sin dependencias, sin paso de build | Hay que mantener dos codigos; el caso dorado solo detecta la divergencia si alguien **anade** el caso |
| B. Generar TypeScript desde Python | Un script genera el `.ts` a partir del `.py` | Una sola fuente de verdad | Un paso de build que puede quedar viejo; acopla el frontend a Python |
| C. Paquete compartido publicado | Un paquete npm y uno PyPI con el mismo origen | Una sola fuente de verdad, sin paso de build | Dos artefactos que publicar y versionar; overkill para una funcion pura |

**Supuesto mientras no se cierre:** **A**, porque es la que ya esta documentada en
`ARQUITECTURA.md` 1.2 y en `SKILL.md` 10.2, y porque la funcion es pura y pequena: unas
60 lineas. El riesgo de A es que el caso dorado no explore por si solo: la disciplina de
**anadir un caso por cada cambio en laformula** es la que lo mitiga. Cuando la funcion
crezca o los casos dorados superen el dozens, se revisa hacia B.

**Que bloquea.** Nada critico: la opcion A funciona desde el primer dia. Solo bloquea si
mas adelante se quiere B o C, y eso seria una migracion pequena.

**Lo que hay que preguntarle al cliente cuando toque.** Nada: es una decision tecnica
interna. La unica pregunta relevante es si el proyecto llegara a tener varios
consumidores del algoritmo (por ejemplo, un script en Node para el worker), y eso lo
dice el volumen de trabajo, no el cliente.

**Supuesto mientras no se cierren:** se implementa lo minimo que las HU de la v1 necesitan.
PP-01 es el unico que toca el modelo de datos, y la decision ya esta tomada en el sentido de
**una organizacion activa por peticion**, con el resto como soporte para cuando el cliente
lo pida.

**PP-13 es el mas urgente de los nuevos:** sin los campos de riesgo concretos, la
extraccion es una demo generica. Es informacion que solo tiene el cliente.

### PP-13 — Que aporta el prototipo de referencia, y que no

El analisis del prototipo `vulnerability-tracker` (ver
`docs/ANALISIS-REFERENCIA-VULNERABILITY-TRACKER.md`) **si dice que campos existen y
como se llaman**. Su formulario de hallazgo tiene siete:

```
severity    Critica | Alta | Media | Baja
cvss        0 a 10 (decimal)
status      Abierta | En remediacion | Pendiente de retest |
            Pendiente de validacion | Aceptada | Cerrada
owner       correo del responsable
due         fecha objetivo / vencimiento de aceptacion
decision    (vacio) | Aceptacion de riesgo | Excepcion
notes       comentarios y validacion de cierre
```

**Lo que esto NO cierra.** El prototipo extrae de un **pentest**: un informe donde un
humano ya identifico los hallazgos. Un PDF arbitrario no viene con "`F-001`, severidad
Alta, CVSS 8.2". El LLM tendria que **inventar** esos valores, y un valor inventado es
peor que un campo vacio: parece dato y no lo es.

Por eso la pregunta que queda para el cliente no es "que campos", sino **dos**:
1. **Cuales se extraen del documento** (los que el LLM puede inferir razonablemente).
2. **Cuales define una persona despues** (el responsable, la fecha objetivo y la
   decision de aceptacion: ninguno de los tres esta en el PDF).

**La severidad tiene una condicion.** Si se extrae, la plantilla debe llevar la
**rubrica** que la define: un LLM que dice "Alta" sin definir que es "Alta" produce
numeros inventados con apariencia de clasificacion. Y la rubrica tiene que venir del
cliente, porque la severidad de un riesgo es una politica, no un hecho del documento.

#### Servicio y version del reporte — supuesto anterior supersedido

El cliente aclaro que los metadatos de servicio/version se ingresan en el formulario de carga,
no se infieren por vulnerabilidad. Cada PDF cargado representa una evaluacion/reporte y tiene
servicio, version, nombre, owner principal y fecha de vencimiento manual; la fecha oficial del
reporte es opcional. No se calcula el vencimiento ni una recurrencia mensual. La definicion de
persistencia y de clonado/versionado se registra en PP-24 y PP-25 abajo.

### PP-15 — Si el resultado del analisis se gestiona despues

> **Cerrada (2026-11-29):** el resultado **tiene ciclo de vida**. Lo decide el cliente y lo
> implementa `docs/HU/HU-13-gestion-de-riesgos.md`. El riesgo deja de ser una fila del `jsonb`
> de `analisis_documentos` y pasa a tener tablas propias (`riesgos` y `riesgo_historial`), con
> estado, responsable, fecha objetivo, decision y un historial que solo crece. La extraccion y
> la gestion son dos fases del mismo producto: la segunda trabaja sobre lo que la primera
> produjo. El analisis sigue siendo la evidencia y no se toca.
>
> Lo que **queda fuera** de esa decision, y sigue en fase 2: la exportacion a CSV y el
> respaldo JSON. Seguimientos por pentest, envio SMTP y PDFs de respuesta se implementan en
> las migraciones 033–035. Las plantillas editables propias quedan abiertas en PP-27.

### PP-24 — Clonacion de un pentest — CERRADA

**Decision.** Se heredan servicio, nombre de reporte y owner; la version incrementa su ultimo
segmento numerico. La fecha del reporte y el vencimiento se dejan vacios para que el usuario
los ingrese para la nueva version. Los formatos no numericos quedan editables y no se
incrementan automaticamente. No se copian hallazgos ni archivos.

**Reflejo.** `pentest_origen_id` conserva el origen; la nueva carga genera hallazgos ligados
al nuevo documento. ADR-54 y `DocumentoNuevoView.vue`.

### PP-25 — Relacion entre reporte PDF y pentest — CERRADA

**Decision.** Cada PDF representa un reporte/version de pentest. Sus vulnerabilidades se
relacionan mediante `riesgos.documento_id`; clonar crea otro documento y registra el origen.
Esta HU no permite multiples PDFs fuente dentro de una misma version.

**Motivo.** El cliente indicó que un PDF nuevo es un reporte y sus hallazgos pertenecen a ese
reporte. No se introduce una tabla duplicada de pentests ni una asociacion muchos-a-muchos.
ADR-54 y migracion 032.

### PP-26 — Seguimientos seleccionados y fecha de vencimiento — CERRADA

**Decision.** La fecha de vencimiento del reporte es opcional y manual. Un seguimiento puede
incluir una o varias vulnerabilidades del pentest y se puede repetir sin limite; no se calcula
una fecha de seguimiento futura ni una cadencia mensual. `creado_en` registra cuándo se guardó.

**Reflejo.** Campos `fecha_vencimiento`, `seguimientos_pentest` y
`seguimiento_pentest_riesgos`; ADR-61 y migraciones 033–035.

### PP-27 — Plantillas propias de correo — ABIERTA

**Que se decide.** El cliente pide una plantilla base y posibilidad de crear plantillas
reutilizables; falta definir quién las crea/edita, su alcance (usuario u organización), y si
se personalizan asunto y cuerpo o solo el cuerpo.

**Implementado parcialmente.** Existe una plantilla base generada al enviar. Sigue abierto
si las plantillas personalizadas pertenecen a una persona o a una organizacion, quién puede
administrarlas y qué partes (asunto/cuerpo) son editables. El permiso actual es
`riesgos.editar`; no se usara como contrato de administracion de plantillas sin definirlo.

### PP-16 — Que permiso exige cada operacion del catalogo de roles

**Que se decide.** Quien puede **leer** el catalogo de roles y quien puede
**escribirlo** (crear, modificar y eliminar roles).

**Supuesto mientras no se cierre.** La escritura exige `usuarios.gestionar` y
la lectura exige `organizacion.gestionar`. Los dos permisos ya existen en la
matriz, asi que no hace falta ninguna fila nueva. El de escritura es el que
gobierna la administracion de usuarios; el de lectura es el que la HU-02
(seccion 7.3) asigna a la pantalla de administracion.

**Por que importa.** Si el cliente quiere que la misma persona que administra
usuarios administre tambien la matriz, se cambia **una constante** en cada
caso de uso. Si quiere que el `analista` pueda crear roles, hace falta un
permiso nuevo en la matriz y una fila mas por rol.

**Que hay que preguntarle al cliente cuando toque.** ¿Quien administra la
matriz de roles: el mismo que administra usuarios, o alguien distinto?

### PP-17 — El aislamiento por organizacion de `perfiles`

**Que se decide.** Si el administrador de una organizacion puede ver y
modificar el perfil de un usuario de **otra** organizacion.

**Lo que ya esta decidido en la HU-02.** La **lectura** esta aislada: la
migracion 015 cambia la politica `perfiles_lectura` para que la rama de
`usuarios.gestionar` solo vea los perfiles de la organizacion activa del
actor. Antes, un administrador de la organizacion A leia el perfil de
cualquiera.

**Lo que queda abierto.** La **escritura**: `perfiles_actualizacion` sigue
usando la misma rama sin filtro de organizacion. PostgreSQL aplica la
politica de lectura tambien al `UPDATE`, asi que hoy el administrador **no**
logra cambiar el perfil de otro (la fila no le aparece), pero la politica
deberia decirlo explicitamente en vez de depender de ese efecto.

**Por que no se cierro aqui.** Cambiar el rol, el estado o la organizacion de
un usuario es negocio de **HU-03** (asignar roles y membresias), y las
pruebas de la HU-01 dependian de que un administrador pudiera administrar a
otro. La HU-02 deja el aislamiento de la lectura, que es lo que necesitan sus
criterios, y reporta este hueco en vez de esconderlo.

**Lo que hizo la HU-03 (2026-11-28).** La administracion de usuarios escribe
el perfil y la membresia **con el JWT del actor**, no con la llave de
servicio: RLS decide, y el caso de uso comprueba la pertenencia del usuario a
la organizacion del actor **antes** de escribir. Por eso la API no toca a
nadie de otra organizacion, y la respuesta es 403 (SP-11).

Lo que sigue abierto es la **politica** `perfiles_actualizacion`: por
PostgREST, con el JWT del actor, un administrador con `usuarios.gestionar`
sigue pudiendo escribir cualquier perfil. No es un camino que exista en la
aplicacion, pero la politica deberia decirlo explicitamente en vez de
depender de un efecto. Y hay que decidir **que** respuesta darle (PP-18).

### PP-21 - Quien puede cambiar la politica del motor del equipo

**Que se decide.** La configuracion del motor IA tiene dos ambitos: la
**preferencia personal** de cada persona y la **politica del equipo**. La
HU-04 (SP-01 y suposicion 7) deja claro que el permiso `configuracion.editar`
es el de la politica del equipo, y que la preferencia personal es de cada
persona.

**Por que importa.** La matriz que vive en la base (migracion 003) da
`configuracion.editar` a los roles `admin` y `analista`, y la matriz
documentada en `ARQUITECTURA.md` 5.5 dice, para el analista, "si (propia)":
la intencion es que el analista edite **la suya**, no la del equipo.

**Lo que hay hoy (2026-11-28).** Con la regla de SP-01, un analista **puede**
cambiar la politica del equipo, porque tiene `configuracion.editar`. La
migracion 016 corrigio el otro extremo: antes, la politica de insercion de
`configuracion_motor` no exigia **ningun** permiso para el ambito de
organizacion, y cualquiera podia insertar la politica del equipo.

**Lo que falta decidir.** Si `configuracion.editar` se deja solo en el rol
`admin` (y entonces `analista` lo pierde, porque su ambito personal no lo
necesita), o si se crea un permiso nuevo, `configuracion.editar_organizacion`,
para el ambito de la organizacion.

**Por que no se cierra aqui.** La matriz **vive en datos** (`rol_permisos`), y
cambiarla es una decision de producto sobre quien puede cambiar la politica
del equipo. La HU-04 implementa lo que la HU dice, y lo que la HU dice es
que el permiso decide el ambito.

**Que bloquea.** Nada: hoy el sistema es coherente con la HU. Lo que cambia es
una fila de `rol_permisos`.

### PP-22 — Cuando se crea el trabajo — CERRADA

**Decision.** `[DECIDIDO]` El alta de HU-06 registra solamente el documento. El trabajo
se crea cuando el usuario inicia un analisis, mediante el flujo de HU-08, y ese flujo
devuelve el `trabajo_id`.

**Por que.** Documento y trabajo tienen ciclos de vida distintos: el documento puede
quedar archivado sin analizarse, y un reanalisis crea un trabajo nuevo para el mismo
documento. Crear el trabajo durante la carga produciria trabajos sin ejecucion y
confundiria el archivo con el proceso (ADR-29, ADR-47).

**Como se refleja.** HU-06 no devuelve `trabajo_id`; HU-07 recibe el `trabajo_id` del
inicio de analisis y reporta el avance por el contrato de HU-08. El cierre de PP-22 no
adelanta la implementacion de la consola ni del seguimiento persistido de HU-08.

---

## Preguntas de negocio heredadas del documento original

| ID | Pregunta | Impacto | Estado |
|---|---|---|---|
| DN-01 | ¿Que tipo de documentos son y como vienen? | ETL, OCR | **Cerrada** (DP-03): digitales |
| DN-02 | ¿Que equipos usan los ~200 usuarios? | Modo de ejecucion | **Cerrada** (DP-08): 8-16 GB, oficina |
| DN-03 | ¿Que debe hacer exactamente el LLM con las 100 paginas? | Esquema | **Cerrada** (DP-07): resumenes + JSON |
| DN-04 | ¿Quien ve los resultados de cada persona? | RLS, roles | **Cerrada** (DP-04): roles y permisos |
