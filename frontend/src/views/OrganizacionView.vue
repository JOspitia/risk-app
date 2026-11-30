<script setup lang="ts">
/**
 * Roles, permisos y miembros de la organizacion.
 *
 * La pantalla que exige `organizacion.gestionar` (HU-02 7.3). Muestra dos
 * cosas:
 *
 * 1. Los **permisos de esta sesion**: lo que la persona puede hacer hoy. No
 *    sale de la peticion ni de un header: sale de `organizaciones_miembros`
 *    (HU-02 CA-06).
 * 2. La **matriz de roles y permisos**: los roles del catalogo y los permisos
 *    que cada uno tiene concedidos.
 *
 * El rol de esta sesion se marca en la matriz. Sale del perfil, que el backend
 * resuelve desde `organizaciones_miembros` (`obtener_perfil.py`), no del nombre
 * del rol que elija la persona.
 */
import { computed, onMounted } from 'vue'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Cargando from '@/components/Cargando.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import Panel from '@/components/Panel.vue'
import { useCatalogoStore } from '@/stores/catalogo'
import { useSesionStore } from '@/stores/sesion'

const catalogo = useCatalogoStore()
const sesion = useSesionStore()

onMounted(() => {
  void catalogo.cargar()
})

/** El rol que tiene la persona en esta organizacion. */
const rolActual = computed(() => sesion.perfil?.rol ?? '')

/**
 * Todos los permisos del catalogo: la union de los de cada rol.
 *
 * La matriz se lee por permiso y no por rol: comparar dos roles es comparar
 * dos columnas de la misma fila.
 */
const permisosDelCatalogo = computed(() => {
  const todos = new Set<string>()
  for (const rol of catalogo.roles) {
    for (const permiso of rol.permisos) {
      todos.add(permiso)
    }
  }
  return [...todos].sort()
})

/** Traduce las claves estables del permiso solo para mostrarlas en inglés. */
function nombrePermiso(clave: string): string {
  const nombres: Record<string, string> = {
    'documentos.ver': 'View documents and results',
    'documentos.analizar': 'Analyze documents',
    'documentos.borrar': 'Delete documents',
    'documentos.compartir': 'Share documents',
    'archivos.descargar': 'Download original files',
    'archivos.eliminar': 'Delete stored files',
    'analisis.ver_todos': 'View other users’ analyses',
    'plantillas.ver': 'View extraction templates',
    'plantillas.editar': 'Manage extraction templates',
    'configuracion.ver': 'View engine settings',
    'configuracion.editar': 'Edit engine settings',
    'usuarios.gestionar': 'Manage users',
    'organizacion.gestionar': 'Manage organization',
    'auditoria.ver': 'View the audit log',
    'riesgos.editar': 'Manage vulnerabilities',
  }
  return nombres[clave] ?? clave
}
</script>

<template>
  <div>
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        Roles and permissions
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Review catalog roles, their permissions, and the permissions granted to this session.
      </p>
    </header>

    <AvisoEnLinea
      v-if="catalogo.error !== null"
      class="mt-6"
      :mensaje="catalogo.error"
    />

    <Cargando
      v-else-if="catalogo.cargando || !catalogo.cargados"
      class="mt-6"
    />

    <template v-else>
      <Panel
        class="mt-6"
        titulo="Permissions of this session"
      >
        <p class="text-sm text-texto-3">
          Effective role:
          <span class="font-mono text-texto-2">{{ catalogo.roles.find((rol) => rol.clave === rolActual)?.nombre ?? rolActual }}</span>
        </p>

        <ul
          v-if="catalogo.permisosEfectivos.length > 0"
          class="mt-3 flex flex-wrap gap-x-4 gap-y-1"
        >
          <li
            v-for="permiso in catalogo.permisosEfectivos"
            :key="permiso"
            class="text-sm text-texto-2"
          >
            {{ nombrePermiso(permiso) }}
          </li>
        </ul>

        <EstadoVacio
          v-else
          titulo="This session has no granted permissions"
          texto="An organization administrator can grant them in the role matrix."
        />
      </Panel>

      <Panel
        class="mt-6"
        titulo="Role and permission matrix"
      >
        <EstadoVacio
          v-if="catalogo.roles.length === 0"
          titulo="The role catalog is empty"
          texto="There are no roles in this organization yet."
        />

        <table
          v-else
          class="w-full border-collapse text-sm"
        >
          <caption class="sr-only">
            Permissions for each catalog role
          </caption>
          <thead>
            <tr>
              <th
                scope="col"
                class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
              >
                <span class="text-xs uppercase tracking-wide text-texto-3">
                  Permission
                </span>
              </th>
              <th
                v-for="rol in catalogo.roles"
                :key="rol.clave"
                scope="col"
                class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
              >
                <span class="block font-semibold text-texto-2">
                  {{ rol.nombre }}
                </span>
                <span
                  v-if="rol.clave === rolActual"
                  class="block text-xs text-texto-3"
                >
                  (current role)
                </span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="permiso in permisosDelCatalogo"
              :key="permiso"
            >
              <th
                scope="row"
                class="border-b border-borde px-2 py-1.5 text-left text-sm font-normal text-texto-2"
              >
                {{ nombrePermiso(permiso) }}
              </th>
              <td
                v-for="rol in catalogo.roles"
                :key="rol.clave"
                class="border-b border-borde px-2 py-1.5 text-center"
                :class="rol.clave === rolActual ? 'bg-primario-tenue' : ''"
              >
                <span
                  v-if="rol.permisos.includes(permiso)"
                  class="text-primario-texto"
                >✓</span>
                <span
                  v-else
                  class="text-texto-4"
                >—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </Panel>
    </template>
  </div>
</template>
