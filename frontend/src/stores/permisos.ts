import { defineStore } from 'pinia'
import { ref } from 'vue'

import { cliente, ErrorApi, errorDeLaRespuesta } from '@/api/cliente'

/**
 * Los permisos efectivos de la sesion.
 *
 * Los resuelve el backend en `GET /api/v1/permisos`: son los del rol que la
 * persona tiene **en su organizacion activa**. El frontend no los deduce del
 * nombre del rol ni de lo que la interfaz esconde: **lo que se puede hacer lo
 * decide el backend** (ADR-12, ADR-17, HU-02 CA-06).
 *
 * La tienda existe por dos razones:
 *
 * 1. El router los necesita **antes** de dejar entrar a una pantalla con
 *    permiso, y ese permiso se comprueba en el caso de uso, no en el router.
 * 2. La pantalla de inicio los muestra, sin que la persona sea administradora.
 *
 * Los permisos son de la sesion: cuando la sesion se cierra, se van con ella.
 */
export const usePermisosStore = defineStore('permisos', () => {
  const permisos = ref<string[]>([])
  /** Los permisos ya se consultaron: no hay que pedirlos otra vez. */
  const cargados = ref(false)
  const cargando = ref(false)
  /** El mensaje de la API, si la consulta fallo. Vive en la pantalla. */
  const error = ref<string | null>(null)

  let enCurso: Promise<void> | null = null

  async function cargar(): Promise<void> {
    if (cargados.value) {
      return
    }
    if (enCurso !== null) {
      await enCurso
      return
    }

    cargando.value = true
    error.value = null

    const peticion = (async () => {
      try {
        const resultado = await cliente.GET('/api/v1/permisos')
        if (!resultado.response.ok) {
          throw errorDeLaRespuesta(resultado.error, resultado.response.status)
        }
        permisos.value = resultado.data?.data?.permisos ?? []
        cargados.value = true
      } catch (fallo) {
        // Sin permisos no se concede nada: un permiso ausente se deniega.
        error.value =
          fallo instanceof ErrorApi
            ? fallo.detalle
            : 'No se pudieron consultar los permisos. Revise la conexion e intentelo de nuevo.'
      } finally {
        cargando.value = false
        enCurso = null
      }
    })()

    enCurso = peticion
    await peticion
  }

  /** El permiso esta concedido. */
  function tiene(permiso: string): boolean {
    return permisos.value.includes(permiso)
  }

  /** Olvida los permisos: son de la sesion que se acaba de cerrar. */
  function limpiar(): void {
    permisos.value = []
    cargados.value = false
    cargando.value = false
    error.value = null
    enCurso = null
  }

  return { permisos, cargados, cargando, error, cargar, tiene, limpiar }
})
