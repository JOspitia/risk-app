import { defineStore } from 'pinia'
import { ref } from 'vue'

import { cliente, ErrorApi, errorDeLaRespuesta } from '@/api/cliente'
import type { components } from '@/api/types'

export type ConfiguracionMotor = components['schemas']['ConfiguracionMotorResource']
export type ModeloMotor = components['schemas']['ModeloMotorResource']

/**
 * El ambito de la configuracion.
 *
 * `usuario` es la preferencia personal; `organizacion` es la politica del
 * equipo, y la edita quien tenga `configuracion.editar` (HU-04, SP-01).
 */
export type Ambito = 'usuario' | 'organizacion'

/** Lo que se guarda. */
export type DatosGuardado = {
  ambito: Ambito
  modelo: string
  ventana_contexto: number
  overlap_paginas: number
  temperatura: number
}

/**
 * El resultado de una accion.
 *
 * `codigo` es el identificador legible por maquina que devuelve la API
 * (`prohibido`, `modelo_desconocido`, `ventana_de_contexto_invalida`,
 * `temperatura_fuera_de_rango`, `solapamiento_invalido`,
 * `modo_ejecucion_invalido`, ...). **La vista decide con el, no con el
 * texto**: el mensaje es para la persona y el codigo es para la maquina.
 */
export type Resultado =
  | { ok: true; mensaje: string; configuracion: ConfiguracionMotor | null }
  | { ok: false; codigo: string; estado: number; mensaje: string }

/** El mensaje de una falla que no tiene codigo propio. */
const MENSAJE_SIN_CODIGO =
  'No se pudo completar la operacion. Revise la conexion e intentelo de nuevo.'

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
 * La configuracion del motor IA (HU-04).
 *
 * La pantalla es `/motor` y la protege `configuracion.ver`. Los tres
 * endpoints que usa son:
 *
 * - `GET /api/v1/configuracion/motor`: la configuracion **efectiva**, con el
 *   origen de cada valor (`usuario`, `organizacion` o `default`).
 * - `GET /api/v1/configuracion/motor/modelos`: el catalogo de modelos, con
 *   la VRAM estimada de cada uno. Lo valida el backend y lo muestra el
 *   navegador.
 * - `PUT /api/v1/configuracion/motor`: guarda. El tamano de bloque lo
 *   **deriva** el backend: si el cliente lo manda, se ignora.
 *
 * El estado del formulario (el modelo que se esta eligiendo, los deslizadores)
 * **no vive aqui**: es de la pantalla. Aqui vive lo que viene del servidor.
 */
export const useMotorStore = defineStore('motor', () => {
  /** La configuracion efectiva: la personal, o la de la organizacion, o los defaults. */
  const configuracion = ref<ConfiguracionMotor | null>(null)
  /** La configuracion de la organizacion, cuando se pide su ambito. */
  const configuracionDeOrganizacion = ref<ConfiguracionMotor | null>(null)
  /** El catalogo de modelos. */
  const modelos = ref<ModeloMotor[]>([])
  /** La configuracion ya se consulto: no hay que pedirla otra vez. */
  const cargados = ref(false)
  const cargando = ref(false)
  /** El mensaje de la API, si la consulta fallo. Vive en la pantalla. */
  const error = ref<string | null>(null)

  let enCurso: Promise<void> | null = null

  /**
   * Consulta la configuracion efectiva y el catalogo de modelos.
   *
   * **No se cachea entre visitas**: la configuracion del equipo cambia sin
   * aviso, y el analisis siguiente tiene que usar los valores nuevos
   * (CA-09). Solo se evita la peticion duplicada cuando ya hay una en
   * marcha.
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
        const [configuracionActual, catalogo] = await Promise.all([
          cliente.GET('/api/v1/configuracion/motor'),
          cliente.GET('/api/v1/configuracion/motor/modelos'),
        ])
        if (!configuracionActual.response.ok) {
          throw errorDeLaRespuesta(
            configuracionActual.error,
            configuracionActual.response.status,
          )
        }
        if (!catalogo.response.ok) {
          throw errorDeLaRespuesta(catalogo.error, catalogo.response.status)
        }
        configuracion.value = configuracionActual.data?.data ?? null
        modelos.value = catalogo.data?.data ?? []
        cargados.value = true
      } catch (fallo) {
        error.value =
          fallo instanceof ErrorApi
            ? fallo.detalle
            : 'No se pudo consultar la configuracion del motor. Revise la conexion e intentelo de nuevo.'
      } finally {
        cargando.value = false
        enCurso = null
      }
    })()

    enCurso = peticion
    await peticion
  }

  /**
   * Consulta la configuracion **de la organizacion**.
   *
   * La pantalla la pide cuando la persona elige el ambito de la
   * organizacion: sin esto, el panel mostraria en la pestana del equipo los
   * valores personales de quien lo esta mirando.
   */
  async function cargarDeOrganizacion(): Promise<void> {
    try {
      const resultado = await cliente.GET('/api/v1/configuracion/motor', {
        params: { query: { ambito: 'organizacion' } },
      })
      if (!resultado.response.ok) {
        throw errorDeLaRespuesta(resultado.error, resultado.response.status)
      }
      configuracionDeOrganizacion.value = resultado.data?.data ?? null
    } catch (fallo) {
      configuracionDeOrganizacion.value = null
      error.value =
        fallo instanceof ErrorApi
          ? fallo.detalle
          : 'No se pudo consultar la configuracion de la organizacion. Revise la conexion e intentelo de nuevo.'
    }
  }

  /** Guarda la configuracion en el ambito pedido. */
  async function guardar(datos: DatosGuardado): Promise<Resultado> {
    try {
      const resultado = await cliente.PUT('/api/v1/configuracion/motor', {
        body: {
          ambito: datos.ambito,
          modelo: datos.modelo,
          modo_ejecucion: 'navegador_local',
          ventana_contexto: datos.ventana_contexto,
          overlap_paginas: datos.overlap_paginas,
          temperatura: datos.temperatura,
        },
      })
      if (!resultado.response.ok) {
        throw errorDeLaRespuesta(resultado.error, resultado.response.status)
      }
      const guardada = resultado.data?.data ?? null
      configuracion.value = guardada
      if (datos.ambito === 'organizacion') {
        configuracionDeOrganizacion.value = guardada
      }
      return {
        ok: true,
        mensaje: resultado.data?.message ?? 'Configuracion guardada',
        configuracion: guardada,
      }
    } catch (fallo) {
      return aResultado(fallo)
    }
  }

  /**
   * Borra la configuracion personal.
   *
   * El borrado es explicito: al borrar, vuelve a aplicar la de la
   * organizacion (CA-04).
   */
  async function borrarPersonal(): Promise<Resultado> {
    try {
      const resultado = await cliente.DELETE('/api/v1/configuracion/motor')
      if (!resultado.response.ok) {
        throw errorDeLaRespuesta(resultado.error, resultado.response.status)
      }
      configuracion.value = resultado.data?.data ?? null
      return {
        ok: true,
        mensaje: resultado.data?.message ?? 'Configuracion personal borrada',
        configuracion: configuracion.value,
      }
    } catch (fallo) {
      return aResultado(fallo)
    }
  }

  function limpiar(): void {
    configuracion.value = null
    configuracionDeOrganizacion.value = null
    modelos.value = []
    cargados.value = false
    cargando.value = false
    error.value = null
    enCurso = null
  }

  return {
    configuracion,
    configuracionDeOrganizacion,
    modelos,
    cargados,
    cargando,
    error,
    cargar,
    cargarDeOrganizacion,
    guardar,
    borrarPersonal,
    limpiar,
  }
})
