import {
  createRouter,
  createWebHistory,
} from 'vue-router'
import type {
  RouteLocationNormalized,
  RouteLocationRaw,
  Router,
  RouterHistory,
} from 'vue-router'

import { registrarManejadorNoAutenticado } from '@/api/cliente'
import { usePermisosStore } from '@/stores/permisos'
import { useSesionStore } from '@/stores/sesion'

/*
 * Enrutado.
 *
 * Las guardas de permiso se resuelven contra los permisos efectivos que
 * entrega `GET /api/v1/permisos`. El router **no** es la autoridad: oculta
 * botones y rutas, pero el permiso se comprueba en el caso de uso del backend
 * (regla 2.2 de AGENTS.md). Un permiso ausente en el backend se deniega, aunque
 * la ruta exista en el frontend.
 */

declare module 'vue-router' {
  interface RouteMeta {
    /** La ruta se puede abrir sin sesion. */
    publico?: boolean
    /** El permiso que exige la ruta. Sin el, la ruta solo pide sesion. */
    permiso?: string
  }
}

/**
 * Guard de navegacion.
 *
 * El orden es el de HU-01: primero las rutas publicas, despues la sesion, el
 * cambio de credencial obligatorio (CA-12) y, al final, el permiso de la ruta.
 * Sin bucles: la pantalla de cambio de credencial no se redirige a si misma.
 *
 * **El cambio de credencial va antes que el permiso**: una pantalla que exige
 * un permiso no salta un cambio de credencial obligatorio (HU-01 CA-12).
 */
export async function guardDeSesion(
  to: RouteLocationNormalized,
): Promise<true | RouteLocationRaw> {
  const sesion = useSesionStore()

  // La sesion se restaura antes de decidir. Al recargar, el store todavia no
  // sabe si hay sesion: sin esto, el guard mandaria al acceso a alguien que
  // si la tiene.
  if (!sesion.restaurada) {
    await sesion.restaurar()
  }

  if (to.meta.publico === true) {
    return true
  }

  if (!sesion.autenticado) {
    return { name: 'login', query: { redireccion: to.fullPath } }
  }

  if (sesion.debeCambiarContrasena && to.name !== 'cambiar-contrasena') {
    return { name: 'cambiar-contrasena' }
  }

  const permiso = to.meta.permiso
  if (permiso !== undefined) {
    const permisos = usePermisosStore()
    await permisos.cargar()
    if (!permisos.tiene(permiso)) {
      // Sin el permiso, la ruta no se abre: la persona vuelve al inicio.
      return { name: 'inicio' }
    }
  }

  return true
}

export function crearRouter(
  historia: RouterHistory = createWebHistory(import.meta.env.BASE_URL),
): Router {
  const router = createRouter({
    history: historia,
    routes: [
      {
        path: '/',
        name: 'inicio',
        component: () => import('@/views/InicioView.vue'),
      },
      {
        path: '/login',
        name: 'login',
        component: () => import('@/views/LoginView.vue'),
        meta: { publico: true },
      },
      {
        path: '/cambiar-contrasena',
        name: 'cambiar-contrasena',
        component: () => import('@/views/CambiarContrasenaView.vue'),
      },
      {
        path: '/documentos',
        name: 'documentos',
        component: () => import('@/views/DocumentosView.vue'),
      },
      {
        path: '/resumen',
        name: 'resumen-riesgos',
        component: () => import('@/views/ResumenRiesgosView.vue'),
        meta: { permiso: 'documentos.ver' },
      },
      {
        path: '/riesgos',
        name: 'riesgos',
        component: () => import('@/views/RiesgosView.vue'),
        meta: { permiso: 'documentos.ver' },
      },
      {
        path: '/seguimientos',
        name: 'seguimientos-riesgo',
        component: () => import('@/views/SeguimientosView.vue'),
        meta: { permiso: 'documentos.ver' },
      },
      {
        path: '/aceptaciones',
        name: 'aceptaciones-riesgo',
        component: () => import('@/views/AceptacionesView.vue'),
        meta: { permiso: 'documentos.ver' },
      },
      {
        path: '/reportes',
        name: 'reportes-riesgo',
        component: () => import('@/views/ReportesView.vue'),
        meta: { permiso: 'documentos.ver' },
      },
      {
        path: '/trabajos',
        name: 'trabajos',
        component: () => import('@/views/TrabajosView.vue'),
        meta: { permiso: 'documentos.ver' },
      },
      {
        path: '/documentos/nuevo',
        name: 'documento-nuevo',
        component: () => import('@/views/DocumentoNuevoView.vue'),
        meta: { permiso: 'documentos.analizar' },
      },
      {
        // Antes de `/documentos/:id`: Vue Router resuelve los segmentos en
        // orden, y esta ruta tiene mas segmentos que el detalle.
        path: '/documentos/:id/analisis',
        name: 'documento-analisis',
        component: () => import('@/views/DocumentoAnalisisView.vue'),
        meta: { permiso: 'documentos.analizar' },
      },
      {
        // El reanálisis (HU-10) va junto al análisis: es el mismo flujo con
        // la plantilla vigente, y tambien tiene mas segmentos que el detalle.
        path: '/documentos/:id/reanalisis',
        name: 'documento-reanalisis',
        component: () => import('@/views/DocumentoAnalisisView.vue'),
        meta: { permiso: 'documentos.analizar' },
      },
      {
        path: '/documentos/:id',
        name: 'documento-detalle',
        component: () => import('@/views/DocumentoDetalleView.vue'),
      },
      {
        path: '/motor',
        name: 'motor-config',
        component: () => import('@/views/MotorConfigView.vue'),
        meta: { permiso: 'configuracion.ver' },
      },
      {
        // HU-11: el listado de plantillas. Lo ven los tres roles.
        path: '/plantillas',
        name: 'plantillas',
        component: () => import('@/views/PlantillasView.vue'),
        meta: { permiso: 'plantillas.ver' },
      },
      {
        // HU-11: el editor de plantilla. La creacion es la misma ruta con el
        // identificador `nueva`.
        //
        // `/plantillas` y `/plantillas/:id` no se pisan: el editor tiene un
        // segmento mas. El orden se deja como el del mapa de pantallas.
        path: '/plantillas/:id',
        name: 'plantilla-editar',
        component: () => import('@/views/PlantillaEditorView.vue'),
        meta: { permiso: 'plantillas.editar' },
      },
      {
        path: '/organizacion',
        name: 'organizacion',
        component: () => import('@/views/OrganizacionView.vue'),
        meta: { permiso: 'organizacion.gestionar' },
      },
      {
        path: '/usuarios',
        name: 'usuarios',
        component: () => import('@/views/UsuariosView.vue'),
        meta: { permiso: 'usuarios.gestionar' },
      },
    ],
  })

  router.beforeEach(guardDeSesion)

  // El backend responde 401 cuando el token ya no sirve. La sesion se limpia
  // y se vuelve a la pantalla de acceso, **una sola vez**: el cliente HTTP no
  // repite el aviso hasta que haya una sesion nueva.
  registrarManejadorNoAutenticado(async () => {
    const sesion = useSesionStore()
    sesion.limpiar()
    if (router.currentRoute.value.name !== 'login') {
      await router.push({ name: 'login' })
    }
  })

  return router
}

export const router = crearRouter()
