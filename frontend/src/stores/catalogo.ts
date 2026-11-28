import { defineStore } from 'pinia'
import { ref } from 'vue'

import { cliente, ErrorApi, errorDeLaRespuesta } from '@/api/cliente'
import type { components } from '@/api/types'

export type Rol = components['schemas']['RolResource']

/**
 * El catalogo de roles y permisos.
 *
 * Lo entrega `GET /api/v1/roles`, que exige `organizacion.gestionar` (HU-02
 * 7.3). Trae dos cosas:
 *
 * 1. Los roles del catalogo, con los permisos que cada uno tiene concedidos.
 *    Es lo que la pantalla de la organizacion pinta.
 * 2. Los **permisos efectivos** de quien pregunta: lo que esa persona puede
 *    hacer hoy. No sale de la peticion ni de un header: sale de
 *    `organizaciones_miembros` (HU-02 CA-06).
 */
export const useCatalogoStore = defineStore('catalogo', () => {
  const roles = ref<Rol[]>([])
  const permisosEfectivos = ref<string[]>([])
  /** El catalogo ya se consulto: no hay que pedirlo otra vez. */
  const cargados = ref(false)
  const cargando = ref(false)
  const error = ref<string | null>(null)

  let enCurso: Promise<void> | null = null

  /**
   * Consulta el catalogo.
   *
   * **No se cachea entre visitas**: el catalogo lo editan otras personas de
   * la organizacion, y un permiso agregado a un rol tiene que verse de
   * inmediato (HU-02 EC-03). Solo se evita la peticion duplicada cuando ya
   * hay una en marcha.
   */
  async function cargar(): Promise<void> {
    if (enCurso !== null) {
      await enCurso
      return
    }

    cargando.value = true
    error.value = null

    const peticion = (async () => {
      try {
        const resultado = await cliente.GET('/api/v1/roles')
        if (!resultado.response.ok) {
          throw errorDeLaRespuesta(resultado.error, resultado.response.status)
        }
        roles.value = resultado.data?.data?.roles ?? []
        permisosEfectivos.value =
          resultado.data?.data?.permisos_efectivos ?? []
        cargados.value = true
      } catch (fallo) {
        roles.value = []
        permisosEfectivos.value = []
        error.value =
          fallo instanceof ErrorApi
            ? fallo.detalle
            : 'No se pudo consultar el catalogo de roles. Revise la conexion e intentelo de nuevo.'
      } finally {
        cargando.value = false
        enCurso = null
      }
    })()

    enCurso = peticion
    await peticion
  }

  function limpiar(): void {
    roles.value = []
    permisosEfectivos.value = []
    cargados.value = false
    cargando.value = false
    error.value = null
    enCurso = null
  }

  return {
    roles,
    permisosEfectivos,
    cargados,
    cargando,
    error,
    cargar,
    limpiar,
  }
})
