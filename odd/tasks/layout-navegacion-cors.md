Feature: Publicar e integrar la navegacion lateral y los ajustes locales de CORS.
Branch chain: `feat/layout-navegacion-cors-01` → `-02` → `-03` | Delivery: stacked PRs to main.
Runners: frontend (`npm run test`, `npm run typecheck`, `npm run lint`, `npm run build`); backend (`uv run pytest -m unit`).

## Specs

### S1 — Publicar e integrar los cambios existentes
User request: “subir esos cambios creo que ya exisite un pr sino hacerlo y mr luago actualizar main, en caso de conflictos arreglarlos, luego validaría todo en la rama hu 05 actualizada”

- Comprobar si ya existe un PR para `feat/layout-navegacion-y-cors`; si falta, publicar slices y crear PRs.
- Fusionar los slices en orden solo cuando los gates del repositorio los permitan; resolver conflictos sin sobrescribir cambios ajenos.
- Después de integrar el cambio, actualizar `main` y `feat/hu-05-compatibilidad-y-descarga-modelo` y verificar la integración de HU-05.
- No usar push forzado ni omitir protecciones.

### S2 — Mantener slices revisables
- La estrategia elegida por el usuario es “Stacked PRs to main”.
- Cada PR debe tener 400 o menos líneas cambiadas, incluir su contexto/dependencias y conservar pruebas y documentación junto al comportamiento que verifican.
- Orden previsto: CORS local; componente `AppShell` y sus pruebas; integración del shell y documentación.

## Tasks

- T1 | S1-S2 | inline | done; PRs #27–#29 publicados, cortes bajo 400 líneas.
- T2 | S1-S2 | inline | done; PRs #27–#29 fusionados; `main` local en `cd6b7bf`; HU-05 integrada localmente en `b5fd0b8`.
- T3 | S1 | inline | done; frontend local reconstruido y listo para validación manual del usuario; no se descargaron pesos reales.

## Log

### L1 — Original request
“subir esos cambios creo que ya exisite un pr sino hacerlo y mr luago actualizar main, en caso de conflictos arreglarlos, luego validaría todo en la rama hu 05 actualizada”

### L2 — Evidence and decisions
- `gh pr list` no encontró PR existente para `feat/layout-navegacion-y-cors`; `gh auth status` confirmó la sesión autorizada `JOspitia` y `git fetch origin main` dejó `origin/main` en `56f948c`.
- El diff original suma 691 líneas cambiadas. Cortes finales: CORS, pruebas y documento de seguimiento 109; `AppShell.vue` + `AppShell.spec.ts` 391; integración en `App.vue`/`InicioView.vue` + informe 286. Orden: CORS → shell → integración.
- La estrategia seleccionada fue “Stacked PRs to main”. RDD está habilitado por defecto; evaluar cada commit con el comando nativo antes de crear su PR.
- La verificación independiente recomendó cubrir el preflight real. La prueba nueva falla con la configuración base de `main` (1 falla: `127.0.0.1:5173`, HTTP 400) y pasa con el cambio (3 pruebas); la suite backend quedó en 192 passed, 83 deselected.

### L3 — Publicación y corrección del usuario (2026-11-29)
User correction: “que esta pendiente para hacer lo que te pedí? podrías solo hacerlo dejar la verificacion solo hacer que el cambio de esa rama este en main y actualizar el hu05”
- PR #27 (`fix(cors): permite el origen loopback en desarrollo local`) se fusionó con merge commit `90273607e8eb3f993917b763619ef999205fe213`; `main` local avanzó por fast-forward a `9027360`.
- PR #28 (`AppShell` + pruebas), 391 líneas, está abierto sobre `main`; PR #29 (integración + informe), 286 líneas, está abierto sobre PR #28. Ambos reportan `MERGEABLE`, `CLEAN` y sin checks remotos configurados en la consulta.
- El usuario pidió dejar la revisión adicional; la revisión nativa del candidato actualizado de CORS fue declinada solo para ese candidato. Las pruebas funcionales locales ya observadas se conservan como evidencia.
- PR #28 y PR #29: pruebas frontend (107), lint, typecheck, verificador de diseño y build pasaron. En PR #29, las pruebas enfocadas de integración pasaron (10).

### L4 — Integración en HU-05 y cierre (2026-11-29)
User preference: “estas ejecutando todos los test cada tanto y ahce que sea lenta la implementación ahcerlo solo cuando se hagan cambios grande ejemplo la implementacion de un nuevo hu”
- PR #28 se fusionó con `fad48d114c9192d478207b74b06d90ea090e1d7d`; PR #29 con `cd6b7bfc364b9417f923c3569bd0c365bd69cf35`. `main` local quedó en `cd6b7bf`.
- Se integró `main` en `feat/hu-05-compatibilidad-y-descarga-modelo` con el merge commit `b5fd0b8`. Se resolvieron conflictos en `App.vue` e `InicioView.vue`, conservando el chequeo de capacidad de HU-05 junto con `AppShell` y los accesos a módulos.
- Tras resolver los conflictos: pruebas enfocadas 13 passed; suite frontend 133 passed; lint y build pasaron; verificador de diseño: 76 archivos sin violaciones. El build informa un warning de chunks mayores a 500 kB, pero termina correctamente.
- Se reconstruyó el contenedor local `frontend-prod`; el bundle sirve `AppShell` y la vista de inicio, y el preflight a la API desde `127.0.0.1:5173` responde HTTP 200. La validación manual del usuario queda lista en `http://127.0.0.1:5173/login`; no se descargaron pesos de modelos ni se hizo push de HU-05.
- Preferencia de pruebas para el proyecto: correr la suite completa en cambios grandes (por ejemplo, una HU nueva); para cambios pequeños, ejecutar solo pruebas enfocadas y no repetir suites sin cambios nuevos.
