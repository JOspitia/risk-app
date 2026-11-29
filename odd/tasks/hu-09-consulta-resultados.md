# HU-09 — Consulta de resultados

Objetivo: implementar HU-09 en `feat/hu-09-consulta-resultados` (worktree), con el listado de documentos, el detalle y la consulta del analisis, sin exponer la ruta del bucket.
Entrega: una HU funcional; runners: `uv run pytest` y `npm run test`.

## Specs

### S1 — Alcance autorizado
El usuario pidió: "ya hice el pr y mr del hu8 a main quedo funcional, ahora necesitaria que en el proyecto tmp implementes el hu9". Implementar HU-09 siguiendo `docs/HU/HU-09-consulta-de-resultados.md` en el worktree `C:/Users/Johan/AppData/Local/Temp/risk-app-fix-json`, sin tocar el árbol principal (que tiene trabajo sin commitear de otra persona).

### S2 — El backend: listado, detalle y analisis
Aplicar CA-01 a CA-08 y CA-11 a CA-14 de `docs/HU/HU-09-consulta-de-resultados.md`:

- **El listado** (`GET /api/v1/documentos`) con paginacion que trae metadatos: `page` (default 1, se recorta), `size` (default 20, maximo 100) y los filtros `filtro_estado` (`todos | en_proceso | completado | error | interrumpido`), `filtro_ambito` (`mis_documentos | organizacion`) y `filtro_plantilla`.
- **El ambito lo decide el permiso, no una regla fija**: "Un `analista` que pide `ambito = organizacion` **sin** `analisis.ver_todos` recibe la lista propia, no un 403: la ausencia del permiso se traduce en menos resultados, no en un error."
- **El DTO de salida es la frontera de seguridad**: `AnalisisResource` con `documento_id`, `total_bloques`, `resumen_ejecutivo`, `riesgos`, `resumenes` y `plantilla_version`; `ResumenBloqueResource` con `indice`, `paginas` y `resumen`. "**No sale:** `usuario_id`, `hash_sha256`, `ruta_archivo`, `organizacion_id` interno ni ninguna columna que no este en el DTO. `ruta_archivo` es el **mas sensible**: es la ruta en el bucket privado, y aunque sola no sirva para nada, no tiene por que viajar."
- **Los caminos tristes**: 404 si el documento no existe o es de otra organizacion ("RLS filtra la fila y la respuesta no confirma que ese identificador exista"), 403 si falta el permiso de la accion en la misma organizacion ("El usuario ya sabe que existe: esta en su equipo. Ocultarlo no aporta seguridad"), 409 si el documento no tiene archivo archivado ("El documento se analisó pero el archivo no se guardó"), y 404 en el endpoint de analisis si el analisis todavia no existe ("No se devuelve un analisis vacio").
- **La descarga** va por URL firmada de una hora (`duracion_url_firmada = 3600`) y exige `archivos.descargar`; si el almacenamiento responde 400 o 403, la UI detecta que expiro y pide una nueva.
- El detalle por bloques pagina con `max_bloques_por_consulta = 100` y dice de que pagina salio cada dato.

### S3 — El frontend: el listado y el detalle
- `/documentos` pasa de esqueleto a la pantalla real del listado, con la tabla del sistema de diseno, el filtro por ambito y estado en la URL, el estado vacio y el error.
- `/documentos/:id` deja de ser un esqueleto: muestra el documento, su estado y el resultado del analisis (resumen ejecutivo, riesgos con su confianza y sus paginas de evidencia), el avance si el documento esta en proceso, y el boton de descarga.
- `/documentos/:id/analisis` (la pantalla que dejo HU-07) sigue siendo la que dispara el analisis; HU-09 no la cambia, pero el listado tiene que poder llevar a ella.
- "El filtro vive en la URL" (CA-13): el filtro por ambito y estado se puede compartir con un enlace.

### S4 — Verificacion
Los criterios de aceptacion tienen prueba, el backend revalida lo que el cliente le manda (el cliente no es una frontera de confianza) y el detalle nunca expone la ruta del bucket (CA-14). La evidencia queda en la HU y en el CHECKLIST.

## Tasks

- T1 | S2 | worker | backend: listado paginado con filtros y metadatos, detalle, analisis, detalle por bloques y descarga; el DTO es la frontera de seguridad.
- T2 | S3 | worker | frontend: el listado y el detalle con el resultado del analisis, el filtro en la URL y el estado vacio.
- T3 | S1-S4 | inline | la verificacion completa, la evidencia en la HU y el CHECKLIST, y los commits.

## Log

- L1 (2026-11-29): "ya hice el pr y mr del hu8 a main quedo funcional, ahora necesitaria que en el proyecto tmp implementes el hu9"
- L2 (2026-11-29): El trabajo se hace en un worktree aparte (`C:/Users/Johan/AppData/Local/Temp/risk-app-fix-json`) sobre `main` con HU-08 mergeada, para no mezclarlo con el trabajo sin commitear del arbol principal. La rama `fix/json-truncado` (arreglo del JSON truncado, validado a mano por el usuario) queda aparte, sin mergear.
- L3 (2026-11-29): El worktree no tiene `frontend/.env` (esta gitignorado): la suite del frontend ahi se corre con las variables `VITE_*` por entorno. La API del worktree usa las mismas llaves que la que corre (se leen del contenedor vivo).
