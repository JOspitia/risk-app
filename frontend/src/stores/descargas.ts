import { defineStore } from 'pinia'
import { ref } from 'vue'

import { pedirPersistencia } from '@/services/almacenamiento'
import {
  borrarModeloDeCache,
  descargarModelo,
  ErrorMotor,
  modeloEnCache,
  TIMEOUT_DESCARGA_MS,
} from '@/services/motorNavegador'

/**
 * El estado de un modelo en el equipo.
 *
 * - `ausente`: no esta en la cache. Hay que descargarlo.
 * - `descargando`: se esta descargando ahora.
 * - `descargado`: esta en la cache y se puede usar sin conexion (CA-07).
 * - `error`: la ultima vez fallo. El mensaje dice por que y que hacer.
 */
export type EstadoDeUnModelo = 'ausente' | 'descargando' | 'descargado' | 'error'

/** Lo que se sabe de un modelo en este equipo. */
export type EstadoModelo = {
  /** En que estado esta. */
  estado: EstadoDeUnModelo
  /** El porcentaje de la ultima descarga. */
  porcentaje: number
  /** Los bytes que se han descargado. */
  bytesDescargados: number
  /** Los bytes que se esperan en total. */
  bytesTotales: number
  /** Los segundos que faltaban en la ultima lectura del progreso. */
  segundosRestantes: number | null
  /** La ultima falla, con su codigo. */
  error: { codigo: string; mensaje: string } | null
  /**
   * El navegador no conceded almacenamiento persistente.
   *
   * El modelo se descarga igual, pero no se garantiza que sobreviva al
   * cerrar el navegador (SP-05).
   */
  persistenciaDenegada: boolean
}

/** El estado vacio de un modelo. */
function estadoVacio(): EstadoModelo {
  return {
    estado: 'ausente',
    porcentaje: 0,
    bytesDescargados: 0,
    bytesTotales: 0,
    segundosRestantes: null,
    error: null,
    persistenciaDenegada: false,
  }
}

/** Traduce una falla a algo que la interfaz pueda mostrar. */
function aError(fallo: unknown): { codigo: string; mensaje: string } {
  if (fallo instanceof ErrorMotor) {
    return { codigo: fallo.codigo, mensaje: fallo.message }
  }
  return {
    codigo: 'desconocido',
    mensaje:
      'No se pudo preparar el modelo en este equipo. Revise la conexion e intentelo de nuevo.',
  }
}

/**
 * La descarga de los modelos (HU-05).
 *
 * El estado de la descarga vive **en el navegador**, no en la base de datos:
 * es informacion del equipo de la persona, no del proyecto (HU-05,
 * seccion 6).
 *
 * Los pesos van a la **Cache API** (CA-06). Las cookies tienen un limite de
 * 4 KB, y un modelo son gigabytes.
 */
export const useDescargasStore = defineStore('descargas', () => {
  /** El estado de cada modelo, por identificador. */
  const estados = ref<Record<string, EstadoModelo>>({})

  /**
   * El estado de un modelo.
   *
   * Si el modelo todavia no se ha mirado, se crea su estado vacio: un modelo
   * que no se ha comprobado **no esta descargado**, porque no se sabe.
   */
  function estadoDe(modeloId: string): EstadoModelo {
    const existente = estados.value[modeloId]
    if (existente !== undefined) {
      return existente
    }
    const nuevo = estadoVacio()
    estados.value[modeloId] = nuevo
    return nuevo
  }

  /**
   * Mira si el modelo esta en la cache.
   *
   * Es una operacion **local**: no usa la red. Por eso la segunda visita no
   * descarga nada y la aplicacion funciona sin conexion (CA-07, CA-11).
   */
  async function comprobar(modeloId: string): Promise<void> {
    const enCache = await modeloEnCache(modeloId)
    const estado = estadoDe(modeloId)

    // Una descarga en curso no se pisa, y un error no se borra solo: el
    // mensaje se queda hasta que se resuelve (seccion 12 del sistema de
    // diseno).
    if (estado.estado === 'descargando' || estado.estado === 'error') {
      return
    }

    estado.estado = enCache ? 'descargado' : 'ausente'
  }

  /**
   * Descarga el modelo y lo deja listo en este equipo.
   *
   * **La persistencia se pide aqui, y no al cargar la pagina** (CA-04): el
   * navegador solo concede el almacenamiento persistente cuando la llamada
   * sale de un manejador de evento, y esta funcion se llama desde el
   * manejador del boton de descarga.
   *
   * Ante una falla, el estado queda en `error` con el mensaje y el codigo.
   * La cache parcial ya la limpio el motor (SP-03, CA-08).
   *
   * `timeoutMs` es el tiempo maximo de la descarga. Por defecto es el de la
   * HU (10 minutos).
   */
  async function descargar(
    modeloId: string,
    bytesTotales: number,
    timeoutMs: number = TIMEOUT_DESCARGA_MS,
    espacioLibreMb?: number,
  ): Promise<void> {
    const estado = estadoDe(modeloId)

    // Ce-01: el boton se deshabilita mientras descarga, y aqui tambien se
    // avisa: dos descargas a la vez no son una descarga.
    if (estado.estado === 'descargando') {
      return
    }

    estado.estado = 'descargando'
    estado.porcentaje = 0
    estado.bytesDescargados = 0
    estado.bytesTotales = bytesTotales
    estado.segundosRestantes = null
    estado.error = null

    // La llamada sale del manejador del clic: es lo que el navegador exige
    // para conceder el almacenamiento persistente (CA-04).
    const persistido = await pedirPersistencia()
    estado.persistenciaDenegada = !persistido

    try {
      const opciones = {
        bytesTotales,
        timeoutMs,
        ...(espacioLibreMb === undefined ? {} : { espacioLibreMb }),
        alProgresar: (progreso: {
          porcentaje: number
          bytesDescargados: number
          segundosRestantes: number | null
        }) => {
          estado.porcentaje = progreso.porcentaje
          estado.bytesDescargados = progreso.bytesDescargados
          estado.segundosRestantes = progreso.segundosRestantes
        },
      }
      await descargarModelo(modeloId, opciones)

      estado.estado = 'descargado'
      estado.porcentaje = 100
      estado.bytesDescargados = bytesTotales
      estado.segundosRestantes = null
    } catch (fallo) {
      estado.estado = 'error'
      estado.error = aError(fallo)
    }
  }

  /**
   * Borra el modelo del equipo y libera el espacio (CA-10).
   *
   * El borrado borra la cache del navegador: los pesos, el tokenizador y el
   * wasm. La proxima vez habra que descargarlo otra vez, y eso es lo
   * correcto (SP-09).
   */
  async function borrar(modeloId: string): Promise<void> {
    await borrarModeloDeCache(modeloId)

    const estado = estadoDe(modeloId)
    estado.estado = 'ausente'
    estado.porcentaje = 0
    estado.bytesDescargados = 0
    estado.segundosRestantes = null
    estado.error = null
  }

  function limpiar(): void {
    estados.value = {}
  }

  return {
    estados,
    estadoDe,
    comprobar,
    descargar,
    borrar,
    limpiar,
  }
})
