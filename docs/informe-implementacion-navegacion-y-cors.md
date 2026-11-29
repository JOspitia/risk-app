# Informe de Implementación: Shell de Navegación Global y Soporte CORS Local

- **Rama:** `feat/layout-navegacion-y-cors`
- **Rama base:** `main` (commit `56f948c`)
- **Fecha:** 2026-11-28
- **Estado:** Implementado, verificado y probado

---

## 1. Diagnóstico del problema

### 1.1 Error de CORS en la llamada a `/api/v1/auth/me`
Al ingresar con credenciales válidas en `http://127.0.0.1:5173/login`, Supabase Auth autenticaba correctamente al usuario (`token?grant_type=password` respondía 200 OK). Sin embargo, al redirigir al inicio, la llamada hacia `GET http://localhost:8000/api/v1/auth/me` fallaba en la verificación preflight:

```http
OPTIONS http://localhost:8000/api/v1/auth/me
Status: 400 Bad Request
Content-Length: 22
Body: Disallowed CORS origin
```

**Causa:**
El navegador accedía a la aplicación mediante `http://127.0.0.1:5173`. Para la especificación CORS del navegador y el middleware `CORSMiddleware` de Starlette/FastAPI, `127.0.0.1` y `localhost` son orígenes distintos. La configuración en `backend/.env` solo permitía `http://localhost:5173`, rechazando cualquier solicitud originada desde la IP numérica `127.0.0.1`. Al fallar esta petición, `sesion.perfil` quedaba en `null`, impidiendo que la pantalla mostrara el perfil y rol del usuario.

### 1.2 Ausencia de marco de navegación global
En el frontend no existía el componente de marco de aplicación (`AppShell`) especificado en la sección 9 de `docs/ARQUITECTURA-FRONTEND.md`. El componente raíz `App.vue` renderizaba directamente `<RouterView />` sin barra superior ni barra lateral. Como resultado, tras iniciar sesión, el usuario solo veía el encabezado estático y el botón de salida de `InicioView.vue`, sin enlaces ni menús para acceder a los módulos ya implementados (`/documentos`, `/motor`, `/organizacion`, `/usuarios`).

---

## 2. Cambios implementados

### 2.1 Backend: Soporte de orígenes locales en CORS
- Se actualizó `backend/.env.example` y la configuración local `backend/.env` para incluir por defecto tanto `http://localhost:5173` como `http://127.0.0.1:5173` en la variable `CORS_ORIGINS`.
- Se añadió prueba unitaria en `backend/tests/unit/test_config.py` comprobando que múltiples orígenes separados por comas son parseados correctamente por `Config`.

### 2.2 Frontend: Componente `AppShell.vue`
Se implementó `frontend/src/components/AppShell.vue` conforme a la sección 9 de `docs/ARQUITECTURA-FRONTEND.md`:
1. **Barra superior (48 px / `h-12`):**
   - Fondo `--color-superficie-2` con borde inferior de 1 px `--color-borde`.
   - A la izquierda: texto de marca "Risk-app" enlazado al inicio e indicador de organización activa.
   - A la derecha: control de modo claro/oscuro (`InterruptorTema`), nombre del usuario autenticado, rol en `--color-texto-3` y botón "Salir" de cierre de sesión (`#shell-salir`).
2. **Barra lateral (232 px / `w-[232px]`):**
   - Fondo `--color-superficie` con borde derecho de 1 px `--color-borde`.
   - Sección **Principal**: enlaces a "Inicio" (`/`) y "Documentos" (`/documentos`).
   - Sección **Administración**: enlaces a "Configuración del motor" (`/motor`), "Organización" (`/organizacion`) y "Usuarios" (`/usuarios`).
   - Ocultación estricta por permisos: los módulos administrativos solo se muestran si la sesión cuenta con los permisos respectivos (`configuracion.ver`, `organizacion.gestionar`, `usuarios.gestionar`), cumpliendo la regla 9.2 (*"Elemento sin permiso: no se muestra. Oculto y punto"*).
   - Indicador de ruta activa: borde izquierdo de 2 px en `--color-primario` y fondo `--color-superficie-3`.
   - Iconos: SVG en línea monocromos de 16 px, con trazo de 1.5 px y esquinas rectas (`currentColor`), sin dependencias externas ni emojis.
3. **Área de contenido:**
   - Contenedor flexible con `overflow-auto`, padding de 20 px (`p-5`) y sin restricción artificial de ancho máximo.

### 2.3 Frontend: Integración en `App.vue`
- Se modificó `frontend/src/App.vue` para envolver `<RouterView />` con `<AppShell>` de manera condicional para todas las rutas autenticadas.
- Las rutas públicas (`meta.publico === true`, como login) y de cambio obligatorio de contraseña (`/cambiar-contrasena`) se muestran sin shell, según lo establecido en `docs/ARQUITECTURA-FRONTEND.md`.

### 2.4 Frontend: Rediseño de `InicioView.vue`
- Incorporación de una tarjeta con el perfil del usuario activo (nombre, rol y estado de sesión).
- Incorporación de un panel de **Módulos del sistema** con tarjetas/enlaces directos hacia los módulos permitidos para el usuario.
- Conservación del panel de permisos efectivos de la sesión y del botón de salida.

### 2.5 Pruebas unitarias
- Se creó `frontend/src/components/AppShell.spec.ts` con cobertura de:
  - Renderizado de barra superior con datos de usuario y rol.
  - Renderizado de enlaces de la barra lateral.
  - Ocultación de enlaces administrativos sin permisos.
  - Aparición de enlaces administrativos cuando se otorgan permisos.
  - Comportamiento del botón de salida.

---

## 3. Evidencias de verificación

| Verificación | Comando | Resultado |
|---|---|---|
| Pruebas unitarias backend | `uv run pytest -m unit` | **189 passed** |
| Linting backend | `uv run ruff check .` | **All checks passed** |
| Tipado estricto backend | `uv run mypy app` | **Success: no issues found in 93 source files** |
| Contratos hexagonales | `uv run lint-imports` | **4 kept, 0 broken** |
| Sistema de diseño frontend | `npm run verificar:diseno` | **61 archivos revisados, 0 violaciones** |
| Tipado vue-tsc frontend | `npm run typecheck` | **vue-tsc --build --force sin errores** |
| Linting frontend | `npm run lint` | **0 errors, 0 warnings** |
| Pruebas unitarias frontend | `npm run test -- --run` | **25 test files passed, 107 tests passed** |
| Compilación de producción | `npm run build` | **Build exitoso en 303ms** |

---

## 4. Estructura de Pull Request sugerida

```markdown
## Que
Implementa el marco de navegacion global (AppShell) y corrige el soporte de CORS local para el origen 127.0.0.1.

## Por que
Al acceder a la aplicacion en http://127.0.0.1:5173, la API del backend rechazaba las peticiones preflight OPTIONS por no incluir la IP numerica en CORS_ORIGINS. Adicionalmente, el frontend carecia de la barra superior y la barra lateral especificadas en la seccion 9 de docs/ARQUITECTURA-FRONTEND.md, dejando las vistas autenticadas sin navegacion entre modulos.

## Como se valido
- Backend: suite unitaria de pytest (189 pruebas en PASS), mypy estricto, ruff y lint-imports.
- Frontend: suite vitest (107 pruebas en PASS, incluyendo AppShell.spec.ts), verificador de reglas de diseno (61 archivos sin violaciones), vue-tsc y build de produccion.

## Trazabilidad
- HU: HU-01, HU-02
- Arquitectura: docs/ARQUITECTURA-FRONTEND.md seccion 9

## Checklist
- [x] CORS_ORIGINS incluye localhost y 127.0.0.1 en entorno local
- [x] AppShell implementa barra superior de 48 px y lateral de 232 px
- [x] Elementos de navegacion sin permiso quedan ocultos (regla 9.2)
- [x] Sin violaciones en el verificador del sistema de diseno
- [x] Pruebas unitarias de frontend y backend en verde
```
