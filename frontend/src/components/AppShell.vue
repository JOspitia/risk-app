<script setup lang="ts">
/**
 * AppShell: Marco principal de la aplicacion.
 *
 * Implementa la seccion 9 de `docs/ARQUITECTURA-FRONTEND.md`:
 * - Barra superior de 48 px con marca, organizacion, tema, usuario y salida.
 * - Barra lateral de 232 px con navegacion por modulos segun permisos.
 * - Area de contenido flexible con padding de 20 px.
 *
 * Regla 9.2: "Elemento sin permiso: no se muestra. Oculto y punto."
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Boton from '@/components/Boton.vue'
import InterruptorTema from '@/components/InterruptorTema.vue'
import { usePermisosStore } from '@/stores/permisos'
import { useSesionStore } from '@/stores/sesion'

const sesion = useSesionStore()
const permisos = usePermisosStore()
const router = useRouter()
const route = useRoute()

type ItemNavegacion = {
  nombre: string
  ruta: string
  permiso?: string
  icono:
    | 'inicio'
    | 'documentos'
    | 'trabajos'
    | 'motor'
    | 'plantillas'
    | 'organizacion'
    | 'usuarios'
    | 'riesgos'
}

const seccionPrincipal: ItemNavegacion[] = [
  { nombre: 'Home', ruta: '/', icono: 'inicio' },
  { nombre: 'Documents', ruta: '/documentos', icono: 'documentos' },
  { nombre: 'Analysis jobs', ruta: '/trabajos', permiso: 'documentos.ver', icono: 'trabajos' },
  { nombre: 'Vulnerabilities', ruta: '/resumen', permiso: 'documentos.ver', icono: 'riesgos' },
  { nombre: 'Reports', ruta: '/reportes', permiso: 'documentos.ver', icono: 'documentos' },
]

const itemsPrincipalesVisibles = computed(() =>
  seccionPrincipal.filter(
    (item) => item.permiso === undefined || permisos.tiene(item.permiso),
  ),
)

const seccionAdministracion: ItemNavegacion[] = [
  {
    nombre: 'Model configuration',
    ruta: '/motor',
    permiso: 'configuracion.ver',
    icono: 'motor',
  },
  {
    nombre: 'Templates',
    ruta: '/plantillas',
    permiso: 'plantillas.ver',
    icono: 'plantillas',
  },
  {
    nombre: 'Organization',
    ruta: '/organizacion',
    permiso: 'organizacion.gestionar',
    icono: 'organizacion',
  },
  {
    nombre: 'Users',
    ruta: '/usuarios',
    permiso: 'usuarios.gestionar',
    icono: 'usuarios',
  },
]

const itemsAdminVisibles = computed(() =>
  seccionAdministracion.filter(
    (item) => item.permiso === undefined || permisos.tiene(item.permiso),
  ),
)

function esRutaActiva(ruta: string): boolean {
  if (ruta === '/') {
    return route.path === '/'
  }
  if (ruta === '/resumen') {
    return ['/resumen', '/riesgos', '/seguimientos', '/aceptaciones'].includes(route.path)
  }
  return route.path.startsWith(ruta)
}

async function salir(): Promise<void> {
  await sesion.cerrarSesion()
  await router.push({ name: 'login' })
}

const nombreUsuario = computed(() => {
  const p = sesion.perfil
  if (!p) return 'User'
  return p.display_name ?? `${p.nombres} ${p.apellido_1}`
})

const rolUsuario = computed(() => {
  const rol = sesion.perfil?.rol
  const etiquetas: Record<string, string> = {
    administrador: 'Administrator',
    analista: 'Analyst',
  }
  return rol ? etiquetas[rol] ?? rol : 'Analyst'
})
</script>

<template>
  <div class="fixed inset-x-0 top-0 flex h-dvh w-full min-w-0 flex-col overflow-hidden bg-fondo text-texto-2">
    <!-- Barra superior 48 px -->
    <header class="flex h-12 shrink-0 items-center justify-between border-b border-borde bg-superficie-2 px-4">
      <div class="flex items-center gap-3">
        <RouterLink
          to="/"
          class="text-base font-semibold text-texto hover:text-primario-texto"
        >
          Risk-app
        </RouterLink>
        <span class="text-borde">|</span>
        <span class="text-xs text-texto-3">
          {{ sesion.perfil?.organizacion_id ? 'Active organization' : 'Document analysis' }}
        </span>
      </div>

      <div class="flex items-center gap-4">
        <InterruptorTema />

        <div class="hidden items-center gap-2 sm:flex">
          <span class="text-sm font-medium text-texto">
            {{ nombreUsuario }}
          </span>
          <span class="font-mono text-xs text-texto-3">
            ({{ rolUsuario }})
          </span>
        </div>

        <Boton
          id="shell-salir"
          variante="secundario"
          :deshabilitado="sesion.cargando"
          @click="salir"
        >
          Log out
        </Boton>
      </div>
    </header>

    <!-- Cuerpo principal con lateral + contenido -->
    <div class="flex min-h-0 min-w-0 flex-1 overflow-hidden">
      <!-- Barra lateral 232 px -->
      <aside
        class="flex w-[232px] shrink-0 flex-col justify-between border-r border-borde bg-superficie py-3"
        aria-label="Primary navigation"
      >
        <div class="flex flex-col gap-4">
          <!-- Sección Principal -->
          <div>
            <p class="px-3 pb-1 text-xs font-semibold tracking-wider text-texto-4 uppercase">
              Main
            </p>
            <nav class="flex flex-col">
              <RouterLink
                v-for="item in itemsPrincipalesVisibles"
                :key="item.ruta"
                :to="item.ruta"
                class="flex h-8 items-center gap-2 px-3 text-sm transition-colors"
                :class="
                  esRutaActiva(item.ruta)
                    ? 'border-l-2 border-primario bg-superficie-3 font-medium text-texto'
                    : 'border-l-2 border-transparent text-texto-2 hover:bg-superficie-2 hover:text-texto'
                "
              >
                <!-- Icono Inicio -->
                <svg
                  v-if="item.icono === 'inicio'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M3 10l9-7 9 7v11h-6v-6h-6v6H3V10z" />
                </svg>

                <!-- Icono Documentos -->
                <svg
                  v-else-if="item.icono === 'documentos'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M14 2H6v20h12V8l-4-6z" />
                  <path d="M14 2v6h6" />
                  <path d="M9 13h6" />
                  <path d="M9 17h4" />
                </svg>

                <svg
                  v-else-if="item.icono === 'trabajos'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <circle
                    cx="12"
                    cy="12"
                    r="9"
                  />
                  <path d="M12 7v5l3 2" />
                </svg>

                <svg
                  v-else-if="item.icono === 'riesgos'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M4 19V5M4 19h17" />
                  <path d="m7 15 4-4 3 2 5-6" />
                  <circle
                    cx="19"
                    cy="7"
                    r="1"
                  />
                </svg>

                <span>{{ item.nombre }}</span>
              </RouterLink>
            </nav>
          </div>

          <!-- Sección Administración -->
          <div v-if="itemsAdminVisibles.length > 0">
            <p class="px-3 pb-1 text-xs font-semibold tracking-wider text-texto-4 uppercase">
              Administration
            </p>
            <nav class="flex flex-col">
              <RouterLink
                v-for="item in itemsAdminVisibles"
                :key="item.ruta"
                :to="item.ruta"
                class="flex h-8 items-center gap-2 px-3 text-sm transition-colors"
                :class="
                  esRutaActiva(item.ruta)
                    ? 'border-l-2 border-primario bg-superficie-3 font-medium text-texto'
                    : 'border-l-2 border-transparent text-texto-2 hover:bg-superficie-2 hover:text-texto'
                "
              >
                <!-- Icono Motor -->
                <svg
                  v-if="item.icono === 'motor'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <circle
                    cx="12"
                    cy="12"
                    r="3"
                  />
                  <path
                    d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-2 2 2 2 0 01-2-2v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83 0 2 2 0 010-2.83l.06-.06a1.65 1.65 0 00.33-1.82 1.65 1.65 0 00-1.51-1H3a2 2 0 01-2-2 2 2 0 012-2h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 010-2.83 2 2 0 012.83 0l.06.06a1.65 1.65 0 001.82.33H9a1.65 1.65 0 001-1.51V3a2 2 0 012-2 2 2 0 012 2v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 0 2 2 0 010 2.83l-.06.06a1.65 1.65 0 00-.33 1.82V9a1.65 1.65 0 001.51 1H21a2 2 0 012 2 2 2 0 01-2 2h-.09a1.65 1.65 0 00-1.51 1z"
                  />
                </svg>

                <!-- Icono Plantillas -->
                <svg
                  v-else-if="item.icono === 'plantillas'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <rect
                    x="4"
                    y="3"
                    width="16"
                    height="18"
                  />
                  <path d="M8 8h8M8 12h8M8 16h5" />
                </svg>

                <!-- Icono Organización -->
                <svg
                  v-else-if="item.icono === 'organizacion'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M3 21h18" />
                  <path d="M5 21V7l8-4v18" />
                  <path d="M19 21V11l-6-3" />
                  <path d="M9 9h1" />
                  <path d="M9 13h1" />
                  <path d="M9 17h1" />
                </svg>

                <!-- Icono Usuarios -->
                <svg
                  v-else-if="item.icono === 'usuarios'"
                  class="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.5"
                  aria-hidden="true"
                >
                  <path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2" />
                  <circle
                    cx="9"
                    cy="7"
                    r="4"
                  />
                  <path d="M23 21v-2a4 4 0 00-3-3.87" />
                  <path d="M16 3.13a4 4 0 010 7.75" />
                </svg>

                <span>{{ item.nombre }}</span>
              </RouterLink>
            </nav>
          </div>
        </div>

        <!-- Pie lateral -->
        <div class="border-t border-borde px-3 pt-3">
          <p class="text-xs text-texto-4">
            v0.1.0 · Private analysis
          </p>
        </div>
      </aside>

      <!-- Área de contenido flexible (padding de 20 px) -->
      <main class="min-h-0 min-w-0 flex-1 overflow-y-auto overscroll-contain bg-fondo p-5">
        <slot />
      </main>
    </div>
  </div>
</template>
