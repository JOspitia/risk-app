import { defineStore } from 'pinia'
import { ref } from 'vue'

import { cliente, ErrorApi, errorDeLaRespuesta } from '@/api/cliente'
import type { components } from '@/api/types'

export type Usuario = components['schemas']['UsuarioResource']

/**
 * Los datos del alta.
 *
 * **No hay contrasena**: la genera el servidor con un generador criptografico
 * y la manda por correo (CA-02 y CA-03). El administrador nunca la escribe ni
 * la ve.
 */
export type DatosAlta = {
  nombres: string
  apellido_1: string
  apellido_2: string
  correo: string
  rol: string
  organizacion_id: string
}

/**
 * El resultado de una accion.
 *
 * `codigo` es el identificador legible por maquina que devuelve la API
 * (`prohibido`, `correo_duplicado`, `rol_desconocido`,
 * `ultimo_administrador`, `cambio_de_rol_propio`, `notificacion_fallida`,
 * ...). **La vista decide con el, no con el texto**: el mensaje es para la
 * persona y el codigo es para la maquina.
 */
export type Resultado =
  | { ok: true; mensaje: string; usuario: Usuario | null }
  | { ok: false; codigo: string; estado: number; mensaje: string }

/** El mensaje de una falla que no tiene codigo propio. */
const MENSAJE_SIN_CODIGO =
  'No se pudo completar la operacion. Revise la conexion e intentelo de nuevo.'

/**
 * Traduce una falla en el resultado que la vista entiende.
 *
 * El `detalle` del backend ya es la explicacion para la persona, en espanol:
 * se respeta tal cual. Lo que se anade es el codigo, que es lo que permite
 * distinguir "el correo ya existe" de "el correo no pudo enviarse".
 */
function aResultado(fallo: unknown): Resultado {
  if (fallo instanceof ErrorApi) {
    return {
      ok: false,
      codigo: fallo.codigo,
      estado: fallo.estado,
      mensaje: fallo.detalle,
    }
  }
  return { ok: false, codigo: 'error_desconocido', estado: 0, mensaje: MENSAJE_SIN_CODIGO }
}

/**
 * Los usuarios de la organizacion (HU-03).
 *
 * La pantalla es `/usuarios` y la protege `usuarios.gestionar`. Los cuatro
 * endpoints que usa son los de la HU-03:
 *
 * - `GET /api/v1/usuarios`: el listado, con el rol y el estado de cada uno.
 * - `POST /api/v1/usuarios`: el alta. La contrasena la genera el servidor.
 * - `PATCH /api/v1/usuarios/{id}`: el rol o el estado.
 * - `POST /api/v1/usuarios/{id}/credencial`: el reenvio de la credencial.
 *
 * **El listado no pagina** (nota 11.5 de la HU-03): con ~200 usuarios por
 * organizacion la lista completa cabe de sobra.
 */
export const useUsuariosStore = defineStore('usuarios', () => {
  const usuarios = ref<Usuario[]>([])
  /** El listado ya se consulto: no hay que pedirlo otra vez. */
  const cargados = ref(false)
  const cargando = ref(false)
  /** El mensaje de la API, si la consulta fallo. Vive en la pantalla. */
  const error = ref<string | null>(null)

  let enCurso: Promise<void> | null = null

  /**
   * Consulta el listado.
   *
   * **No se cachea entre visitas**: los usuarios los editan otras personas de
   * la organizacion, y un cambio de rol tiene que verse de inmediato
   * (CA-12). Solo se evita la peticion duplicada cuando ya hay una en marcha.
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
        const resultado = await cliente.GET('/api/v1/usuarios')
        if (!resultado.response.ok) {
          throw errorDeLaRespuesta(resultado.error, resultado.response.status)
        }
        usuarios.value = resultado.data?.data ?? []
        cargados.value = true
      } catch (fallo) {
        // El listado anterior se queda: es mejor una lista que puede estar
        // desactualizada que una pantalla vacia sin explicacion.
        error.value =
          fallo instanceof ErrorApi
            ? fallo.detalle
            : 'No se pudo consultar el listado de usuarios. Revise la conexion e intentelo de nuevo.'
      } finally {
        cargando.value = false
        enCurso = null
      }
    })()

    enCurso = peticion
    await peticion
  }

  /**
   * Crea un usuario y le manda la credencial por correo.
   *
   * La respuesta **no lleva la credencial** (CA-02): el servidor la descarta
   * despues de enviarla. Si el correo no pudo enviarse, la cuenta **si** queda
   * creada y la respuesta es un 500 `notificacion_fallida` (SP-08): por eso
   * el resultado lleva el codigo, para que la vista lo distinga.
   */
  async function crear(datos: DatosAlta): Promise<Resultado> {
    try {
      const resultado = await cliente.POST('/api/v1/usuarios', {
        body: {
          nombres: datos.nombres,
          apellido_1: datos.apellido_1,
          apellido_2: datos.apellido_2 === '' ? null : datos.apellido_2,
          correo: datos.correo,
          rol: datos.rol,
          organizacion_id: datos.organizacion_id,
        },
      })
      if (!resultado.response.ok) {
        throw errorDeLaRespuesta(resultado.error, resultado.response.status)
      }
      return {
        ok: true,
        mensaje: resultado.data?.message ?? 'Usuario creado',
        usuario: resultado.data?.data ?? null,
      }
    } catch (fallo) {
      return aResultado(fallo)
    }
  }

  /** Cambia el rol de un usuario. Lo que no viene, se queda. */
  async function cambiarRol(usuario_id: string, rol: string): Promise<Resultado> {
    try {
      const resultado = await cliente.PATCH('/api/v1/usuarios/{usuario_id}', {
        params: { path: { usuario_id: usuario_id } },
        body: { rol: rol },
      })
      if (!resultado.response.ok) {
        throw errorDeLaRespuesta(resultado.error, resultado.response.status)
      }
      return {
        ok: true,
        mensaje: resultado.data?.message ?? 'Usuario modificado',
        usuario: resultado.data?.data ?? null,
      }
    } catch (fallo) {
      return aResultado(fallo)
    }
  }

  /** Desactiva o reactiva una cuenta. */
  async function cambiarEstado(usuario_id: string, activo: boolean): Promise<Resultado> {
    try {
      const resultado = await cliente.PATCH('/api/v1/usuarios/{usuario_id}', {
        params: { path: { usuario_id: usuario_id } },
        body: { activo: activo },
      })
      if (!resultado.response.ok) {
        throw errorDeLaRespuesta(resultado.error, resultado.response.status)
      }
      return {
        ok: true,
        mensaje: resultado.data?.message ?? 'Usuario modificado',
        usuario: resultado.data?.data ?? null,
      }
    } catch (fallo) {
      return aResultado(fallo)
    }
  }

  /**
   * Reenvia la credencial temporal.
   *
   * Es el remedio de SP-08 (el correo no pudo enviarse) y de SP-14 (el
   * correo ya existia). La credencial anterior deja de servir.
   */
  async function reenviarCredencial(usuario_id: string): Promise<Resultado> {
    try {
      const resultado = await cliente.POST('/api/v1/usuarios/{usuario_id}/credencial', {
        params: { path: { usuario_id: usuario_id } },
      })
      if (!resultado.response.ok) {
        throw errorDeLaRespuesta(resultado.error, resultado.response.status)
      }
      return {
        ok: true,
        mensaje: resultado.data?.message ?? 'Credencial reenviada',
        usuario: resultado.data?.data ?? null,
      }
    } catch (fallo) {
      return aResultado(fallo)
    }
  }

  /** Reemplaza un usuario del listado con el que devuelve la API. */
  function reemplazar(usuario: Usuario): void {
    usuarios.value = usuarios.value.map((otro) =>
      otro.id === usuario.id ? usuario : otro,
    )
  }

  function limpiar(): void {
    usuarios.value = []
    cargados.value = false
    cargando.value = false
    error.value = null
    enCurso = null
  }

  return {
    usuarios,
    cargados,
    cargando,
    error,
    cargar,
    crear,
    cambiarRol,
    cambiarEstado,
    reenviarCredencial,
    reemplazar,
    limpiar,
  }
})
