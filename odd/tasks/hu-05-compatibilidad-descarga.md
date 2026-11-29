Feature: HU-05 compatibility checks and local model download.
Implementation branch: `feat/hu-05-compatibilidad-y-descarga-modelo` | Tracker branch: `feat/hu-05-chain` | Delivery: feature-branch-chain (user-selected 2026-11-29) | Runner: `frontend/` npm scripts.

## Specs

### S1 — Resume HU-05
User request: “estos cambios se realizanron en una rama puedes continuar en la rama anterior con el proceso, estaba usando la ia de minimax para ese proceso ahora estoy usando gpt-6 luna por lo que ncesitarías contexto estoy usando engram o puedes seguir los documentos en la carpeta docs”.

Implement and verify the acceptance criteria and error paths in `docs/HU/HU-05-compatibilidad-y-descarga-modelo.md`. Exact requirements relevant to the resumed blockers:

> `TAMANO_MAXIMO_MODELO_MB` | `3072` | Por encima del limite de 3 GB
>
> | EC-03 | El usuario abre la app en dos pestanas a la vez | Ambas detectan la cache. Si una esta descargando, la otra espera. WebLLM no admite dos motores en el mismo origen a la vez |
>
> | SP-04 | La descarga **supera el timeout** (10 min) | Se cancela con un mensaje claro |
>
> | SP-06 | No hay espacio en disco | Se detecta por el error de la descarga. El mensaje dice cuanto se necesita y cuanto hay |
>
> | EC-01 | El equipo reporta 0 MB de VRAM | Se trata como "VRAM desconocida": no se bloquea, se sugiere el modelo mas pequeno |
>
> ### CA-11: Sin conexion, el analisis local funciona
> **Dado** un equipo con el modelo ya descargado y sin conexion
> **Cuando** el usuario analiza un documento
> **Entonces** la extraccion y el analisis se completan
> **Y** los resultados quedan en cola para enviarse al servidor cuando vuelva la conexion
> **Y** la cola esta en **IndexedDB**, no en `localStorage`: 50 bloques con sus resumenes y datos estructurados no caben en el limite de `localStorage`
> **Y** la cola sobrevive a cerrar la pestana

Decision from user: “Tope estricto (Recomendado)” for the 3072 MB maximum, despite HU-04's Qwen3 4B catalog entry at 3400 MB. Align selection and download eligibility to that limit.

## Tasks

- T1 | S1 | inline | done; commit `1959d47` (initial HU-05 download flow and tests).
- T2 | S1 | inline | done; implementation, tests, independent recheck, and native review passed; commit `f584ce0`.
- T3 | S1 | inline | done; descarga real de Qwen3 0.6B en Brave y reutilización al volver por el mismo origen (`127.0.0.1`) confirmadas manualmente.
- T4 | S1 | inline | pending dependency: CA-11's analysis pipeline and IndexedDB result queue belong to HU-07, which is not implemented yet.
- T5 | S1 | inline | in progress; `feat/hu-05-chain` tracker worktree is created from `main`. The implementation diff still needs cohesive <=400-line slices. GitHub PR creation/push/merge is separately blocked until the credential/session is explicitly authorized.

## Log

### L1 — Original request
“se realizo lo siguientes en lugar de continuar con la actividad que se estaba realziando de implementar los hu para validar el front, sería continuar la actividad que se estaba realizando hu-04 -05 Se ha implementado la solución en una nueva rama a partir de main, siguiendo el estándar del repositorio (CONTRIBUTING.md, AGENTS.md y docs/ARQUITECTURA-FRONTEND.md).”

### L2 — Evidence and decisions
- Resumed the saved HU-05 work on `feat/hu-05-compatibilidad-y-descarga-modelo`; retained both the original HU-05 WIP stash and the unrelated untracked navigation placeholder in separate stashes.
- Initial verification exposed a progress test that completed its mocked download before rendering progress. The test now holds the engine promise open, and the success state closes the stale confirmation dialog.
- Commit `1959d47`; typecheck, all 120 frontend tests, lint, and build passed; design checker reviewed 71 files with no violations.
- Independent verification found timeout/retry and cross-tab races, missing available-space figure, zero-VRAM suggestion gap, and CA-11 dependency on HU-07.
- The user chose a strict 3072 MB cap. Native review assessment for commit `1959d47` was medium / `under_budget`; no native review was due.
- T2 fixes: WebLLM now runs in a dedicated terminable worker under an origin-wide exclusive Web Lock; timeout cleanup completes before releasing the lock, then retries are bounded. Quota errors include browser-reported free space when available. Zero VRAM is treated as unknown and recommends the smallest eligible model; models above 3072 MB cannot be newly selected, saved, or downloaded, while an existing oversized setting remains visible and can be replaced.
- T2 verification: focused tests passed (5 files / 25 tests); `npm run typecheck`, full `npm run test` (29 files / 128 tests), `npm run lint`, and `npm run build` passed. Design checker reviewed 74 files without violations. Independent verifier recheck passed all five original blockers; its isolated probe passed (1 file / 2 tests). Real browser/WebGPU validation remains pending; no model weights were downloaded.
- Native review for the combined `main..f584ce0` candidate was granted, approved, and acknowledged; lineage `review-a297025c6919d5a7` is burned. One non-blocking readability suggestion noted the duplicated WebGPU documentation URL; it is informational and was not changed in this candidate.

### L3 — Descarga manual y precisión del aviso (2026-11-29)
User correction: “vale entonces hacerlo entonces y cambiar el mensaje para dejar en claro al usuario esta parte ya que este mensaje El navegador no permite guardar el modelo de forma permanente. Se descargo igual, pero habra que descargarlo otra vez en la proxima sesion. es muy ambiguo no explica correctamente, era probar solo la descarga tocaba probaralgo más manual?”
- La UI alcanzó “Listo” tras la descarga, pero Brave no confirmó `navigator.storage.persist()`. Eso no prueba que la caché vaya a borrarse en la próxima sesión; hace falta validar una reapertura en el mismo navegador, perfil y origen.
- Se corrigió el aviso para explicar que el modelo sí se descargó, que puede reutilizarse mientras siga en caché y que el navegador podría eliminarlo bajo presión de espacio o al borrar los datos del sitio.
- Prueba enfocada `npm run test -- src/components/ModeloEnElEquipo.spec.ts`: 6 passed. Build Docker frontend completó y el contenedor local se recreó; la descarga manual y el ciclo de reapertura siguen pendientes de confirmación.

### L4 — Confirmación de caché por origen (2026-11-29)
User report: “si fue error mio si aparece descargada”
- La consola mostró origen `http://localhost:5173`, mientras la descarga original se hizo en `http://127.0.0.1:5173`; son orígenes distintos y no comparten Cache API.
- Al volver al origen de descarga (`127.0.0.1`), la UI mostró el modelo ya descargado. CA-07 y la validación manual de descarga/cache quedan confirmadas. `persistente: false` no causó esta diferencia.

### L5 — Estrategia de publicación autorizada (2026-11-29)
User decision: “cadena de prs no volver a preguntar recordar que no estaré necesito que contionues siempre utilizar lo que recomiendes”.
- Se eligió Feature Branch Chain: tracker draft/no-merge desde `main`, seguido de PRs hijos dependientes; el tracker se fusiona solo cuando toda la cadena está integrada.
- `main` sí es ancestro de la rama HU-05. Diff verificado: 23 archivos, 2.656 adiciones y 41 eliminaciones (2.697 líneas, incluyendo el documento ODD); estrategia y cortes se aplican según `skills/chained-pr` y `work-unit-commits`.
- La revisión RDD del rango `f584ce0..1a1eb4e` fue medium / `under_budget`; no corresponde iniciar revisión nativa para este cambio.
- Se creó localmente `feat/hu-05-chain` desde `main` para el tracker; el worktree de HU-05 permanece separado y sin cambios ajenos.
- El primer mapeo confirmó que los commits heredados no son cortes de PR revisables: `1959d47` tiene 2.161 líneas cambiadas y `f584ce0` 681; hay que dividir una sola vez por unidades de comportamiento, conservando pruebas junto al código.
