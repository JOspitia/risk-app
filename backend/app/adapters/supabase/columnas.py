"""Las columnas de cada tabla, en un solo constante.

Cuando el modelo gana un campo, **todas** las proyecciones, todos los
`RETURNING` y todos los mapeadores de fila tienen que cambiar. Un desajuste
aparece como un fallo en runtime lejos de la edicion que lo causo
(`SKILL.md` 4.4 y 12.9).

Duplicar la proyeccion en varias consultas garantiza que se desincronizan.
"""

from __future__ import annotations

# `perfiles`: los datos de negocio del usuario. No se pide `eliminado_en` ni
# `creado_en`: son columnas internas de la tabla, no conceptos del dominio.
COLUMNAS_PERFIL = (
    "id, nombres, apellido_1, apellido_2, display_name, correo, rol, "
    "organizacion_id, debe_cambiar_contrasena, activo"
)

# `perfiles`: la unica columna que escribe el backend al confirmar el cambio
# de credencial. Vive aqui con las demas para que la escritura no se disperse
# por el codigo: si el nombre de la columna cambia, cambia en un solo lugar.
COLUMNAS_CONFIRMACION_CONTRASENA = "debe_cambiar_contrasena"

# `perfiles`: las columnas que escribe la administracion de usuarios (HU-03).
# El nombre lleva el sufijo porque `COLUMNAS_ROL` es la proyeccion de la
# tabla `roles`: dos constantes con el mismo nombre se pisan en silencio.
COLUMNAS_ROL_PERFIL = "rol"
COLUMNAS_ACTIVO_PERFIL = "activo"

# `public.salud`: la vista publica que confirma que el esquema esta aplicado.
COLUMNAS_SALUD = "roles_cargados, permisos_cargados"

# `organizaciones_miembros`: la pertenencia que define el aislamiento (ADR-33).
# `usuario_id` esta porque la membresia es la que lista a los miembros: sin
# el, una fila de membresia no dice de quien es.
COLUMNAS_MEMBRESIA = "organizacion_id, usuario_id, rol"

# `sesiones_revocadas`: solo el `session_id` se guarda, nunca el token (ADR-31).
COLUMNAS_SESION_REVOCADA = "session_id, usuario_id, revocado_en, expira_en"

# `auditoria`: la bitacora. `creado_en` lo pone la base de datos.
COLUMNAS_AUDITORIA = (
    "usuario_id, organizacion_id, actor, accion, entidad, entidad_id, "
    "detalles, ip, user_agent"
)

# `roles`: el catalogo de roles. `is_system` si el rol viene con el sistema y
# es intocable desde la aplicacion.
COLUMNAS_ROL = "clave, nombre, descripcion, is_system"

# `permisos`: el catalogo de permisos.
COLUMNAS_PERMISO = "clave, nombre, descripcion"

# `rol_permisos`: la matriz. Vive en datos: agregar un permiso es un
# `insert`, no un despliegue (ADR-12).
COLUMNAS_ROL_PERMISOS = "rol, permiso"

# `configuracion_motor`: la parametrizacion del motor IA, por usuario o por
# organizacion (HU-04). `eliminado_en` no se pide: es una columna interna de
# la tabla, y las consultas filtran por ella.
COLUMNAS_CONFIGURACION_MOTOR = (
    "usuario_id, organizacion_id, ambito, modelo, modo_ejecucion, "
    "tamano_chunk_paginas, overlap_paginas, ventana_contexto, temperatura"
)

# `documentos`: la proyeccion del reanálisis (HU-10). Es mas corta que la
# del registro del documento: aqui solo hacen falta el dueno, la
# organizacion, el estado y la ruta del archivo archivado.
COLUMNAS_DOCUMENTO_REANALISIS = "id,usuario_id,organizacion_id,estado,ruta_archivo"

# `analisis_documentos` y `analisis_historial`: la proyeccion del analisis
# que se compara (HU-10). La misma constante sirve para las dos tablas: el
# analisis vigente y el anterior se leen igual, y `riesgos` es lo que se
# compara (CA-12).
COLUMNAS_ANALISIS = "id,documento_id,plantilla_id,plantilla_version,riesgos"

# `plantillas_extraccion`: las columnas de una version de plantilla (HU-11).
# `activa` se pide porque el listado dice si cada plantilla tiene version
# activa, y `creado_en` porque el historial ordena por el.
COLUMNAS_PLANTILLA = (
    "id,organizacion_id,nombre,version,esquema,instruccion,activa,creado_en"
)
