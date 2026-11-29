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

- T1 | S1-S2 | inline | in progress; localizar PR, dividir/verificar cortes y publicar PRs.
- T2 | S1-S2 | inline | pending; fusionar cada PR permitido y actualizar referencias locales de `main`.
- T3 | S1 | inline | pending; actualizar HU-05 y ejecutar verificaciones de integración, sin descargar pesos reales.

## Log

### L1 — Original request
“subir esos cambios creo que ya exisite un pr sino hacerlo y mr luago actualizar main, en caso de conflictos arreglarlos, luego validaría todo en la rama hu 05 actualizada”

### L2 — Evidence and decisions
- `gh pr list` no encontró PR existente para `feat/layout-navegacion-y-cors`; `gh auth status` confirmó la sesión autorizada `JOspitia` y `git fetch origin main` dejó `origin/main` en `56f948c`.
- El diff original suma 691 líneas cambiadas. Cortes estimados: CORS 14; `AppShell.vue` + `AppShell.spec.ts` 391; integración en `App.vue`/`InicioView.vue` + informe 288. Orden: CORS → shell → integración.
- La estrategia seleccionada fue “Stacked PRs to main”. RDD está habilitado por defecto; evaluar cada commit con el comando nativo antes de crear su PR.
