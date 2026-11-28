# HU-03 — Administracion de usuarios

## Encabezado

- **HU ID:** `HU-03`
- **Fecha:** 2026-11-27
- **Estado:** Backend implementado (2026-11-28). La interfaz (Vue) queda para el frontend
- **Cubre:** RF-16 (crear cuentas con nombres, apellidos, correo y contrasena autogenerada enviada por correo; asignar rol y organizacion; desactivar)
- **ADR relacionados:** ADR-13 (adaptador de administracion), ADR-18 (alta con credencial temporal), ADR-05 (Supabase Auth emite el token)
- **Bloquea:** ninguna directamente. Es necesaria para que la demo tenga mas de un usuario
- **Bloqueado por:** HU-01 (sesion), HU-02 (roles y permisos)

---

## 1. Titulo y descripcion

**Titulo:** HU-03 — Administracion de usuarios

**Descripcion:** Permitir que un administrador de la organizacion **cree las cuentas de las
personas** y les asigne su rol, sin que ningun usuario tenga que registrarse por su cuenta y
sin que el administrador tenga que inventar contrasenas.

El flujo es: el administrador carga los datos basicos de la persona (nombres, apellido 1,
apellido 2, correo), el sistema **genera una contrasena temporal**, crea la cuenta **sin
confirmar**, y envia el correo con esa credencial. La persona recibe el correo, entra, y el
sistema le **exige cambiar la contrasena** en el primer inicio de sesion.

**La contrasena nunca la elige el administrador.** Una contrasena elegida por una persona
para otra persona casi siempre es debil o reutilizada. El sistema la genera con un
generador criptografico, y el administrador nunca la ve.

---

## 2. Alcance y fuera de alcance

### En alcance

| # | Capacidad |
|---|---|
| 1 | Crear un usuario con datos basicos, rol y organizacion |
| 2 | Generar la contrasena temporal de forma criptografica |
| 3 | Enviar el correo con la credencial temporal y el enlace de confirmacion |
| 4 | Listar los usuarios de la organizacion, con su rol y su estado |
| 5 | Cambiar el rol o la organizacion de un usuario |
| 6 | Desactivar un usuario (y reactivarlo) |
| 7 | Forzar el cambio de contrasena en el primer inicio de sesion |
| 8 | Registrar toda operacion de aprovisionamiento en auditoria |

### Fuera de alcance

| # | Fuera de alcance | Va en |
|---|---|---|
| 1 | Que un usuario se registre solo | Ningun sitio. La cuenta la crea la organizacion |
| 2 | Recuperacion de contrasena por el usuario | Flujo de Supabase Auth |
| 3 | Verificacion por correo previa al primer uso | `[PENDIENTE]` Ver supuesto 3 |
| 4 | Importacion masiva desde CSV o Excel | `[PENDIENTE]` Si el cliente lo pide |
| 5 | Roles personalizados | PP-04 |
| 6 | Permisos individuales por usuario | PP-05 |
| 7 | Transferencia de un usuario entre organizaciones | `[PENDIENTE]` |
| 8 | Borrado definitivo de un usuario | `[PENDIENTE]` Hoy es desactivacion, no borrado |
| 9 | Envio de correo a multiples personas de una vez | Fuera de alcance |

---

## 3. Bloqueos y dependencias

### Lo que BLOQUEA esta HU

- **HU-01** (sesion): el administrador tiene que estar autenticado.
- **HU-02** (permisos): el rol que se asigna viene de la matriz.

### Esta HU BLOQUEA

- Nada tecnicamente. **Es la que habilita la demo**: sin ella hay un unico usuario.

---

## 4. Variables y configuracion

| Variable / parametro | dev | prod | Default |
|---|---|---|---|
| `SUPABASE_SERVICE_ROLE_KEY` | local | por definir | — (obligatoria, solo backend) |
| `RESEND_API_KEY` | — | por definir | — (**no implementado**: el adaptador es SMTP, ver 4.1) |
| `EMAIL_FROM` | `risk-app@localhost` | por definir | `risk-app@localhost` |
| `EMAIL_PROVEEDOR` | — | — | — (**no implementado**: el adaptador es SMTP, ver 4.1) |
| `EMAIL_SMTP_HOST` | `localhost` | por definir | `localhost` |
| `EMAIL_SMTP_PORT` | ver la nota | por definir | `1025` |
| `EMAIL_SMTP_USUARIO` | — | por definir | — (vacio = sin autenticacion) |
| `EMAIL_SMTP_CONTRASENA` | — | por definir | — (vacia = sin autenticacion) |
| `EMAIL_SMTP_TLS` | `false` | por definir | `false` |
| Longitud de la contrasena temporal | 20 | 20 | 20 |
| `LINK_TTL_SEGUNDOS` (URL firmada de subida) | 900 | 900 | 900 |
| `URL_FIRMADA_TTL_SEGUNDOS` (descarga) | 3600 | 3600 | 3600 |

**El proveedor de correo se elige por entorno.** En desarrollo, `log`: el correo se escribe
en el log y el flujo se prueba sin contratar nada. En produccion, `resend` u otro.

### 4.1 La nota del puerto SMTP (implementado)

`[DECIDIDO]` El adaptador de correo habla **SMTP** con `smtplib` (biblioteca estandar), dentro
de `asyncio.to_thread` para no bloquear el bucle de eventos. No se anaden dependencias.

**El stack local no publica el puerto SMTP de Mailpit.** El CLI de Supabase 3.4.0 publica el
puerto **HTTP** de Mailpit (8025 dentro del contenedor) en el **1025** del host, y su SMTP
(1025 dentro del contenedor) no se publica. Verificado el 2026-11-28 contra el stack local:

```
docker ps --format "{{.Names}}\t{{.Ports}}"
supabase_inbucket_risk-app   0.0.0.0:1025->8025/tcp
```

Por eso `localhost:1025` es la **bandeja** (`http://127.0.0.1:1025`), no el servidor SMTP. Para
que el correo salga en local hay que publicar el SMTP y apuntar `EMAIL_SMTP_PORT` a ese puerto
(un relé en la red de Supabase que reenvia a `supabase_inbucket_risk-app:1025`; el buzon sigue
siendo el de Mailpit, en el 1025 del host).

**Las pruebas no dependen de eso**: `tests/integration/smtp_de_prueba.py` levanta un servidor
SMTP minimo en un puerto libre y el buzon de la sesion es ese. La prueba mira el mensaje que
**llego por SMTP**, no el que se compuso.


---

## 5. Suposiciones

1. La organizacion tiene **un unico administrador** al principio, sembrado en la base. Los
   demas los crea ese administrador.
2. El correo es **la unica via de entrega** de la credencial. Si el correo no llega, el
   administrador **no puede ver la contrasena**: no se guarda en ningun lado. Hay que
   reenviar una credencial nueva.
3. La contrasena temporal se genera con un generador criptografico (`secrets`), **no** con
   `random`. Una contrasena predecible para un usuario recien creado es una puerta abierta.
4. La cuenta se crea **con el correo confirmado** (`email_confirm = true`) y con la
   credencial temporal en el correo. `[DECIDIDO]` Es lo unico que hace que la credencial
   temporal sirva para algo: con `email_confirm = false`, `signInWithPassword` responde
   "Email not confirmed" y el usuario **no puede entrar** hasta confirmar, con lo que la
   clave del correo queda sin uso.
   - El enlace del correo es de **confirmacion de la clave**, no de alta. Se genera con la
     API de administracion de Supabase, como enlace de tipo *recovery*, no de tipo *signup*
     ni *magiclink*: esos autentican al usuario en un paso, y entonces la contrasena
     temporal sobra y confunde.
   - El camino triste cuando el usuario intenta entrar **antes** de usar el enlace esta
     documentado en SP-09.
5. `perfiles.debe_cambiar_contrasena = true` hasta que el usuario cambie su clave. La
   interfaz lo fuerza **antes** de mostrar cualquier pantalla protegida.
6. **Desactivar no es borrar.** Un usuario desactivado conserva su historia (documentos que
   subio, analisis, auditoria) y no puede operar. El borrado definitivo se decide con el
   cliente (DP-15 y PP-01).
7. La `service_role` **solo** se usa desde el adaptador de administracion. Ningun endpoint de
   datos de negocio la alcanza.
8. El correo con la credencial **no se registra** en los logs de negocio. El log registra
   que se envio, a quien y cuando, nunca su contenido.
9. Un administrador **no puede desactivar al ultimo administrador** de la organizacion: la
   organizacion se quedaria sin quien administre.
10. Un administrador **no puede cambiarse su propio rol** a uno con menos permisos, para no
    dejar la organizacion sin administracion.

---

## 6. Modelo de datos

### Modificacion a tabla existente

```sql
-- perfiles: datos de la persona y bandera de cambio de contrasena
alter table perfiles
  add column nombres                 text,
  add column apellido_1              text,
  add column apellido_2              text,
  add column correo                  text,
  add column debe_cambiar_contrasena boolean not null default false,
  add column activo                  boolean not null default true;

-- El correo se copia desde `auth.users` al crear la cuenta. Es una copia: la fuente de
-- verdad sigue siendo `auth.users`. La razon de copiarla es que el listado de usuarios
-- no debe leer `auth.users` con `service_role` en cada peticion.

-- El nombre completo se arma en el Resource, no se duplica en la base.
```

**Nota:** los datos personales viven en `perfiles`, no en `auth.users`. `auth.users` la
administra Supabase y no se toca desde la aplicacion (salvo por la Admin API para el alta).

### El unico uso de `service_role`

```
POST /api/v1/usuarios
  1. ctx.permisos.exige("usuarios.gestionar")     <- en el caso de uso
  2. Se genera la contrasena temporal
  3. adaptador_admin.crear_usuario(...)             <- unico uso de service_role
  4. Se registra el perfil en `perfiles`
  5. Se envia el correo
  6. Se marca debe_cambiar_contrasena = true
  7. Se registra en auditoria
```

---

## 7. Camino feliz principal

### 7.1 Crear un usuario

1. El administrador abre "Administracion > Usuarios".
2. Pulsa "Nuevo usuario".
3. El formulario pide: nombres, apellido 1, apellido 2 (opcional), correo, rol y
   organizacion. La organizacion viene precargada: el administrador no puede crear usuarios
   en otra.
4. Pulsa "Crear usuario".
5. El frontend llama a `POST /api/v1/usuarios`.
6. El caso de uso comprueba el permiso `usuarios.gestionar`. Sin el, responde 403.
7. El backend genera la contrasena temporal.
8. El backend crea el usuario en Supabase con `email_confirm = true` y la contrasena
   temporal.
9. El backend registra el perfil en `perfiles` con el rol, la organizacion y
   `debe_cambiar_contrasena = true`.
10. El backend envia el correo con la credencial y el enlace de confirmacion.
11. El backend registra la operacion en auditoria con el actor.
12. La API responde `201` con el recurso del usuario. **La contrasena no viaja de vuelta**:
    el backend la descarta despues de enviar el correo.

```json
{
  "success": true,
  "message": "Usuario creado. Se le envio la credencial por correo.",
  "data": {
    "id": "b21e...",
    "nombres": "Luis",
    "apellido_1": "Ramirez",
    "apellido_2": "Osorio",
    "display_name": "Luis Ramirez Osorio",
    "rol": "analista",
    "organizacion_id": "c41a...",
    "debe_cambiar_contrasena": true,
    "activo": true
  },
  "errors": null,
  "timestamp": "2026-11-27T14:00:00Z"
}
```

### 7.2 La persona recibe el correo y entra

1. La persona recibe el correo con su credencial temporal.
2. Abre la aplicacion, se autentica y funciona.
3. La API responde que `debe_cambiar_contrasena = true`.
4. La UI muestra el formulario de nueva contrasena **antes** de cualquier pantalla protegida.
5. Elige una contrasena nueva. La API la cambia y limpia la bandera.
6. Recien entonces ve la aplicacion.

### 7.3 Listar usuarios

1. El administrador abre "Administracion > Usuarios".
2. La UI llama a `GET /api/v1/usuarios`.
3. La API devuelve los usuarios **de su organizacion**, con su rol y su estado.
4. La tabla muestra: nombre, correo, rol, estado y si debe cambiar la contrasena.

### 7.4 Cambiar el rol

1. El administrador cambia el rol de un usuario en la tabla.
2. La UI llama a `PATCH /api/v1/usuarios/{id}` con el nuevo rol.
3. El caso de uso comprueba `usuarios.gestionar` y que el usuario pertenece a la misma
   organizacion.
4. Se actualiza el rol y se registra en auditoria.
5. El cambio aplica **de inmediato**: los permisos se resuelven por consulta, sin cache.

### 7.5 Desactivar un usuario

1. El administrador marca al usuario como inactivo.
2. La UI pide confirmacion.
3. La API marca la cuenta en Supabase como deshabilitada.
4. El usuario no puede autenticarse. Si tenia una sesion abierta, sus peticiones pasan a
   responder 403 en cuanto el backend resuelve sus permisos como vacios.
5. La operacion queda en auditoria.

---

## 8. Caminos tristes

| # | Escenario | Comportamiento del sistema | Codigo |
|---|---|---|---|
| SP-01 | El actor no tiene `usuarios.gestionar` | `ProhibidoError` | 403 |
| SP-02 | El correo ya existe en Supabase | `ConflictoError` con mensaje explicito | 409 |
| SP-03 | El correo ya existe en `perfiles` de otra organizacion | 409. **No se revela** si el correo existe en otra organizacion, para no filtrar la base de usuarios | 409 |
| SP-04 | Falta un campo obligatorio (nombres, apellido 1 o correo) | 422 de validacion | 422 |
| SP-05 | El correo no tiene formato valido | 422 de validacion | 422 |
| SP-06 | El rol enviado no existe en la matriz | 422. No se crea el usuario | 422 |
| SP-07 | La organizacion no existe o no es la del actor | 403 | 403 |
| SP-08 | El proveedor de correo falla | El **usuario ya fue creado**. Se responde 500 con un mensaje que dice que la cuenta existe pero que el correo no pudo enviarse, y el admin puede reenviar la credencial | 500 |
| SP-09 | El administrador intenta desactivar al ultimo administrador activo | 422 con mensaje explicito | 422 |
| SP-10 | El administrador intenta cambiarse su propio rol a uno menor | 422 | 422 |
| SP-11 | El administrador intenta modificar un usuario de otra organizacion | 403 | 403 |
| SP-12 | El administrador intenta editar un usuario desactivado | Se permite reactivar, no editar el rol sin reactivarlo | 422 |
| SP-13 | El usuario intenta entrar con la credencial temporal **antes** de usar el enlace del correo | Supabase responde "Email not confirmed". La UI lo explica en espanol y le dice que revise el correo. La credencial es valida: lo que falta es el enlace | 401 |
| SP-14 | El correo ya existe en `auth.users` | 409. El administrador reenvia la credencial al usuario existente en vez de crear un duplicado | 409 |

**SP-08 es el caso importante.** El orden correcto es: crear la cuenta, y si el correo falla,
informar con precision. Si se creara la cuenta **despues** del correo, un correo duplicado
dejaria cuentas huerfanas. Y si se revirtiera la cuenta cuando el correo falla, el usuario
podria haberse recibido el correo igual y encontrarse con una cuenta que ya no existe.

---

## 9. Casos limite y casos "estupidos"

### Casos limite

| # | Caso | Comportamiento del sistema |
|---|---|---|
| EC-01 | El correo tiene mayusculas | Se normaliza a minusculas antes de crear. `Ana@X.com` y `ana@x.com` son la misma persona |
| EC-02 | El correo tiene espacios al inicio o al final | Se recortan |
| EC-03 | El mismo nombre y apellido que alguien existente | Se permite. El correo es la identidad |
| EC-04 | El usuario cambia su contrasena temporal | La bandera se limpia y la contrasena temporal deja de servir |
| EC-05 | El usuario nunca entra | La cuenta queda con `debe_cambiar_contrasena = true` para siempre. No es un problema: es el estado correcto |
| EC-06 | Se reenvia la credencial de un usuario que ya entro | Se genera una contrasena nueva y se marca de nuevo `debe_cambiar_contrasena = true`. La anterior queda invalida |
| EC-07 | El administrador se desactiva a si mismo | 422. Un administrador no puede dejar la organizacion sin administrador |
| EC-08 | Un usuario desactivado tiene documentos | Los documentos siguen siendo suyos y siguen visibles para el admin. Desactivar no borra trabajo |
| EC-09 | La organizacion tiene mas de un administrador | Cualquiera de ellos puede desactivar a los demas, salvo al ultimo |

### Casos "estupidos"

| # | Caso | Comportamiento del sistema |
|---|---|---|
| CE-01 | El cliente envia `rol: "superadmin"` | 422. El rol no existe en la matriz |
| CE-02 | El cliente envia `organizacion_id` de otra organizacion | 403. La organizacion la determina el actor, no el cuerpo |
| CE-03 | El cliente envia `activo: false` al crear | Se ignora. El usuario se crea activo |
| CE-04 | El cliente intenta enviar `debe_cambiar_contrasena: false` | Se ignora. La bandera la pone el sistema |
| CE-05 | Dos administradores crean al mismo correo a la vez | Exactamente uno tiene exito; el otro recibe 409. El unico perdedor es el que choca con el constraint |
| CE-06 | El correo tiene un `+` o un `.` antes de la `@` | Se trata como correo normal. No se aplica normalizacion de estilo: es una decision del cliente (PP-05) |
| CE-07 | Nombre con 5000 caracteres | 422 de validacion por longitud |
| CE-08 | El cliente pide la contrasena temporal en la respuesta | **No se devuelve nunca.** La API responde sin ella, siempre |

---

## 10. Criterios de aceptacion

### CA-01: El admin crea un usuario
**Dado** un administrador con el permiso `usuarios.gestionar`
**Cuando** crea un usuario con nombres, apellidos, correo, rol y organizacion
**Entonces** responde 201 con el recurso del usuario
**Y** la cuenta existe en Supabase **sin confirmar**
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_administrar_usuarios.py::TestAlta::test_el_administrador_crea_un_usuario` (201 con el recurso, y la cuenta existe: se autentica con la credencial temporal). Ver la nota 11.1: la cuenta se crea **confirmada**, por el supuesto 4

### CA-02: La contrasena nunca sale del servidor
**Dado** la respuesta de `POST /api/v1/usuarios`
**Cuando** se inspecciona el cuerpo real
**Entonces** **no** contiene la contrasena temporal ni ninguna credencial
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_administrar_usuarios.py::TestAlta::test_la_respuesta_no_lleva_la_credencial` (la credencial que llego al buzon no esta en la respuesta, y el recurso no tiene ningun campo de credencial)

### CA-03: La contrasena es criptografica
**Dado** el codigo que genera la credencial
**Cuando** se revisa
**Entonces** usa un generador criptografico (`secrets`), **no** `random`
**Y** dos ejecuciones seguidas no producen la misma cadena
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_administrar_usuarios.py::TestCredencialTemporal::test_la_contrasena_temporal_es_criptografica`

### CA-04: El correo se envia
**Dado** un usuario recien creado
**Cuando** se mira la bandeja del development
**Entonces** hay un correo con la credencial temporal y el enlace de confirmacion
**Y** el cuerpo del correo **no** aparece en los logs de negocio
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_administrar_usuarios.py::TestAlta::test_el_correo_llega_con_la_credencial_y_el_enlace` (el mensaje que llego por SMTP trae la credencial y el enlace de tipo *recovery*, y ninguno de los dos aparece en los logs)

### CA-05: El cambio de contrasena es obligatorio
**Dado** un usuario con `debe_cambiar_contrasena = true`
**Cuando** inicia sesion
**Entonces** la UI le pide la nueva contrasena antes de mostrar cualquier pantalla protegida
**Y** no puede saltarse esa pantalla
&nbsp;&nbsp;&nbsp;&nbsp;**PASS (backend)** -- `backend/tests/integration/test_administrar_usuarios.py::TestAlta::test_el_administrador_crea_un_usuario` (el usuario nace con `debe_cambiar_contrasena = true`) y `backend/app/application/use_cases/cambiar_contrasena.py` (el backend limpia la bandera cuando el frontend confirma el cambio). **La parte de la interfaz (Vue) no es de esta HU**

### CA-06: Permiso denegado
**Dado** un usuario sin `usuarios.gestionar`
**Cuando** llama a `POST /api/v1/usuarios`
**Entonces** responde 403
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_administrar_usuarios.py::TestPermiso::test_sin_el_permiso_no_se_crea_el_usuario` (403 y el adaptador de aprovisionamiento ni se toca)

### CA-07: Correo duplicado
**Dado** un correo que ya existe
**Cuando** se intenta crear otro usuario con el
**Entonces** responde 409 y **no** se crea el usuario
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_administrar_usuarios.py::TestCorreoDuplicado::test_el_correo_duplicado_es_409_y_no_crea_el_usuario` (409 `correo_duplicado`, y el listado sigue con un solo usuario con ese correo)

### CA-08: El service_role no se escapa
**Dado** el codigo del backend
**Cuando** se busca el uso de `service_role`
**Entonces** solo aparece en `adapters/supabase/admin.py`
**Y** ningun router de datos de negocio lo alcanza
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_administrar_usuarios.py::TestServiceRole` (la llave solo se nombra en `config.py` (donde se declara), en la sonda de salud (que solo informa de que esta configurada) y en `adapters/supabase/admin.py`; y el adaptador solo habla con la API de identidad, nunca con `rest/v1`)

### CA-09: Aislamiento entre organizaciones
**Dado** un administrador de la organizacion A
**Cuando** intenta modificar un usuario de la organizacion B
**Entonces** responde 403
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_administrar_usuarios.py::TestAislamientoEntreOrganizaciones::test_un_usuario_de_otra_organizacion_es_403` (403 `prohibido`). Ver la nota 11.2: la lectura de un miembro de otra organizacion sigue siendo 404 (ADR-30)

### CA-10: No queda sin administrador
**Dado** una organizacion con un unico administrador activo
**Cuando** intenta desactivarse a si mismo
**Entonces** responde 422 con un mensaje explicito
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_administrar_usuarios.py::TestUltimoAdministrador::test_no_se_desactiva_al_ultimo_administrador` (422 `ultimo_administrador`)

### CA-11: Desactivar es reversible
**Dado** un usuario desactivado
**Cuando** el administrador lo reactiva
**Entonces** puede volver a autenticarse
**Y** sus documentos siguen intactos
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_administrar_usuarios.py::TestEstadoYCambioDeRol::test_un_usuario_desactivado_vuelve_a_autenticarse` (vuelve a autenticarse, y la fila del perfil sigue ahi con sus datos: desactivar es una bandera, no un borrado). No hay documentos todavia: llegan con la HU-06

### CA-12: El rol cambia de inmediato
**Dado** un usuario con rol `analista`
**Cuando** el administrador se lo cambia a `auditor`
**Entonces** en la peticion siguiente ya no puede analizar, sin reiniciar sesion ni esperar
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_administrar_usuarios.py::TestEstadoYCambioDeRol::test_el_rol_cambia_de_inmediato` (el mismo token, la peticion siguiente: `documentos.analizar` ya no esta)

### CA-13: Auditoria
**Dado** un alta de usuario
**Cuando** se consulta la bitacora
**Entonces** hay una entrada con el actor, la accion y el usuario afectado
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_administrar_usuarios.py::TestAlta::test_el_alta_queda_en_la_bitacora` (accion `usuario.creado`, `usuario_id` del actor y `entidad_id` del usuario afectado)

### CA-14: El fallo de correo no deja cuentas huerfanas
**Dado** que el proveedor de correo falla
**Cuando** se crea un usuario
**Entonces** la cuenta **si** queda creada, y la respuesta dice explicitamente que el correo
no pudo enviarse y que hay que reenviar la credencial
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_administrar_usuarios.py::TestFalloDelCorreo::test_el_fallo_del_correo_deja_la_cuenta_creada` (500 `notificacion_fallida`, la cuenta queda creada y no se borra, el mensaje pide reenviar la credencial, y el alta queda en la bitacora)

---

## 11. Lo que se implemento, y las decisiones que tomo

Esta seccion la escribio la implementacion (2026-11-28). No es normativa: es el registro de
**como** quedo cada cosa y de **que** se aparto de la especificacion.

### 11.1 La cuenta se crea confirmada (apartamiento del supuesto 4 y de CA-01)

El supuesto 4 dice `email_confirm = true` y lo marca `[DECIDIDO]`: con la cuenta sin confirmar,
Supabase responde "Email not confirmed" y la credencial del correo no sirve de nada. CA-01 dice
"sin confirmar" y SP-13 describe el camino de "Email not confirmed". **Las dos cosas no pueden
ser verdad a la vez.**

Se implemento `email_confirm = true`, por tres razones:

1. El supuesto 4 es el unico fragmento de la HU marcado `[DECIDIDO]`, y su razon es explicita.
2. El puerto de correo (`SKILL.md` 9.3) entrega **la credencial temporal**: si la cuenta esta sin
   confirmar, la clave que viaja en el correo no sirve hasta que el usuario usa el enlace, y el
   reenvio de SP-08 y SP-14 tampoco serviria de nada.
3. CA-05 (el cambio de credencial obligatorio en el primer inicio de sesion) presupone que el
   usuario **puede** iniciar sesion.

Consecuencia: **SP-13 no ocurre en el flujo de la HU-03**. La prueba
`TestCuentaSinConfirmar::test_una_cuenta_sin_confirmar_responde_email_not_confirmed` fija el
contrato de Auth que la interfaz tiene que traducir ("email not confirmed" -> "revisa tu
correo"), no una respuesta de nuestro endpoint.

### 11.2 El usuario de otra organizacion: 403 al escribir, 404 al leer

SP-11 y CA-09 piden 403 para un usuario de otra organizacion. ADR-30 (`SKILL.md` 9.1) pide 404
para toda fila que RLS filtra, y dice por que: "un 403 sobre un recurso de otra organizacion
confirmaria que ese identificador existe".

Se implemento **403 en las escrituras** (como pide la HU) y **404 en la lectura** (como pide
ADR-30 y como ya hacia `GET /api/v1/usuarios/{usuario_id}` desde la HU-02). Para distinguirlos
hace falta saber si la cuenta existe, y eso lo responde el proveedor de identidad, no RLS: el
adaptador de administracion consulta la cuenta y, si existe pero no es de esta organizacion, la
respuesta es 403.

La incoherencia entre el 403 de escritura y el 404 de lectura **esta anotada en
`docs/DECISIONES-PENDIENTES.md`** (PP-17) como pregunta para el cliente.

### 11.3 La organizacion no se transfiere

La capacidad 5 dice "cambiar el rol **o la organizacion**", pero el alcance fuera de alcance #7
dice que la transferencia entre organizaciones esta `[PENDIENTE]`. Se implemento el **cambio de
rol**; la organizacion del cuerpo se valida contra la del actor (SP-07, CE-02) y no mueve a
nadie.

### 11.4 `activo` y `debe_cambiar_contrasena` en el alta: 422, no "se ignora"

CE-03 y CE-04 dicen que `activo: false` y `debe_cambiar_contrasena: false` "se ignoran". Los
cuerpos de la API son `extra = "forbid"` (`SKILL.md` 1.3, decision consciente del proyecto), asi
que mandarlos es **422**, no un campo ignorado. El efecto pedido se cumple igual: el usuario se
crea activo y con la bandera puesta por el sistema.

### 11.5 El listado no pagina

El listado devuelve **todos** los usuarios de la organizacion en `data`. `SKILL.md` 8 pide
paginacion con `(page, size)` y metadatos, y el envelope del proyecto no tiene donde ponerlos
(`success`, `message`, `data`, `errors`, `timestamp`). Con ~200 usuarios por organizacion la
lista completa cabe de sobra. Queda anotado en `docs/DECISIONES-PENDIENTES.md` como pregunta
para cuando el envelope tenga un lugar para la paginacion.

### 11.6 Los endpoints

| Metodo | Ruta | Que hace |
|---|---|---|
| `GET` | `/api/v1/usuarios` | Los usuarios de la organizacion, con su rol y su estado |
| `POST` | `/api/v1/usuarios` | El alta: crea la cuenta, el perfil, la membresia y envia la credencial |
| `GET` | `/api/v1/usuarios/{usuario_id}` | El perfil de un miembro (ya existia, de la HU-02) |
| `PATCH` | `/api/v1/usuarios/{usuario_id}` | El rol, la organizacion o el estado de un miembro |
| `POST` | `/api/v1/usuarios/{usuario_id}/credencial` | Reenvia la credencial temporal (SP-08, SP-14) |

Todos exigen `usuarios.gestionar`, y el permiso se comprueba en el caso de uso.

### 11.7 Donde vive cada cosa

| Pieza | Ubicacion |
|---|---|
| Puerto de correo | `backend/app/domain/ports/notificador.py` |
| Puerto de aprovisionamiento | `backend/app/domain/ports/administracion_usuarios.py` |
| Puerto de membresias | `backend/app/domain/ports/membresias.py` |
| Credencial temporal | `backend/app/domain/services/credenciales.py` |
| Casos de uso | `backend/app/application/use_cases/{crear,listar,modificar,reenviar}_usuario*.py` |
| Adaptador de administracion (el unico con `service_role`) | `backend/app/adapters/supabase/admin.py` |
| Adaptador de correo (SMTP) | `backend/app/adapters/correo/smtp.py` |
| Miembros y perfiles | `backend/app/adapters/supabase/{membresias,perfiles}.py` |

