import { cliente, errorDeLaRespuesta } from '@/api/cliente'

/**
 * El servicio de las plantillas de extraccion (HU-11).
 *
 * Habla con los seis endpoints de la plantilla y **lee la respuesta en la
 * frontera**: el cliente HTTP no es una frontera de confianza. Una respuesta
 * con una forma que no es la esperada no rompe la pantalla: devuelve el valor
 * por defecto (una lista vacia, `null`) y la pantalla sigue viva.
 *
 * Los endpoints (S12):
 *
 * - `GET /api/v1/plantillas`: el listado de las plantillas visibles.
 * - `POST /api/v1/plantillas`: crea una plantilla (version 1, activa).
 * - `GET /api/v1/plantillas/{plantilla_id}`: el detalle y sus versiones.
 * - `PUT /api/v1/plantillas/{plantilla_id}`: edita creando una version nueva.
 * - `PUT /api/v1/plantillas/{plantilla_id}/versiones/{version}/activar`.
 * - `PUT /api/v1/plantillas/{plantilla_id}/versiones/{version}/desactivar`.
 *
 * **Editar no manda el nombre**: la identidad de una plantilla es el par
 * (organizacion, nombre) y el nombre no se puede cambiar (S2).
 */

/**
 * El identificador de la plantilla que todavia no existe.
 *
 * La ruta de creacion es `/plantillas/nueva`: el editor decide con esto si el
 * nombre se puede escribir (crear) o si se muestra como texto (editar).
 */
export const ID_PLANTILLA_NUEVA = 'nueva'

/** Una plantilla del listado. */
export type Plantilla = {
  plantilla_id: string
  nombre: string
  version: number
  activa: boolean
  organizacion_id: string | null
  es_del_sistema: boolean
  instruccion: string
  esquema: Record<string, unknown>
}

/** Una version que existe en analisis vigentes o en su historial. */
export type OpcionFiltroPlantilla = {
  plantilla_id: string
  nombre: string
  version: number
  activa: boolean
  es_del_sistema: boolean
  analisis: number
}

/** Una version del historial de una plantilla. */
export type VersionPlantilla = {
  version: number
  activa: boolean
  instruccion: string
  esquema: Record<string, unknown>
  creado_en: string | null
  /** Cuantos analisis usaron esta version. */
  analisis: number
}

/** El detalle de una plantilla, con su historial de versiones. */
export type PlantillaDetalle = {
  plantilla_id: string
  nombre: string
  organizacion_id: string | null
  es_del_sistema: boolean
  version_activa: number | null
  instruccion: string
  esquema: Record<string, unknown>
  /** De la mas nueva a la mas vieja. */
  versiones: VersionPlantilla[]
}

/** Los datos de una plantilla nueva. */
export type DatosPlantilla = {
  nombre: string
  instruccion: string
  esquema: Record<string, unknown>
}

/** Los datos de una edicion. El nombre no viaja: no se puede cambiar. */
export type DatosEdicion = {
  instruccion: string
  esquema: Record<string, unknown>
}

// ---------------------------------------------------------------------------
// La lectura de la respuesta
// ---------------------------------------------------------------------------

/** Un valor es un objeto que se puede leer por clave. */
function esRegistro(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === 'object' && valor !== null && !Array.isArray(valor)
}

function esTexto(valor: unknown): valor is string {
  return typeof valor === 'string'
}

function esNumero(valor: unknown): valor is number {
  return typeof valor === 'number' && Number.isFinite(valor)
}

function esBooleano(valor: unknown): valor is boolean {
  return typeof valor === 'boolean'
}

/**
 * El recurso que viaja en el `data` del envelope.
 *
 * El envelope es el de siempre (`SKILL.md` 1.9): `data` lleva el recurso y
 * `errors` lleva el detalle del error.
 */
function recursoDe(resultado: { data?: unknown }): unknown {
  const cuerpo: unknown = resultado.data
  if (!esRegistro(cuerpo)) {
    return null
  }
  return cuerpo['data'] ?? null
}

/** El identificador de la organizacion: `null` cuando es del sistema. */
function organizacionDe(valor: unknown): string | null {
  return esTexto(valor) ? valor : null
}

/**
 * Una plantilla del listado.
 *
 * Se construye el objeto con los campos leidos, no se convierte el que
 * llega: si a la respuesta le falta un campo, la plantilla no es valida.
 */
function aPlantilla(valor: unknown): Plantilla | null {
  if (!esRegistro(valor)) {
    return null
  }
  const id = valor['plantilla_id']
  const nombre = valor['nombre']
  const version = valor['version']
  const activa = valor['activa']
  const delSistema = valor['es_del_sistema']
  const instruccion = valor['instruccion']
  const esquema = valor['esquema']
  if (
    !esTexto(id) ||
    !esTexto(nombre) ||
    !esNumero(version) ||
    !esBooleano(activa) ||
    !esBooleano(delSistema) ||
    !esTexto(instruccion) ||
    !esRegistro(esquema)
  ) {
    return null
  }
  return {
    plantilla_id: id,
    nombre: nombre,
    version: version,
    activa: activa,
    organizacion_id: organizacionDe(valor['organizacion_id']),
    es_del_sistema: delSistema,
    instruccion,
    esquema,
  }
}

/** Una version del historial. */
function aVersion(valor: unknown): VersionPlantilla | null {
  if (!esRegistro(valor)) {
    return null
  }
  const version = valor['version']
  const activa = valor['activa']
  const instruccion = valor['instruccion']
  const esquema = valor['esquema']
  const analisis = valor['analisis']
  if (
    !esNumero(version) ||
    !esBooleano(activa) ||
    !esTexto(instruccion) ||
    !esRegistro(esquema) ||
    !esNumero(analisis)
  ) {
    return null
  }
  const creadoEn = valor['creado_en']
  return {
    version: version,
    activa: activa,
    instruccion: instruccion,
    esquema: esquema,
    creado_en: esTexto(creadoEn) ? creadoEn : null,
    analisis: analisis,
  }
}

/** El detalle de una plantilla, con su historial. */
function aDetalle(valor: unknown): PlantillaDetalle | null {
  if (!esRegistro(valor)) {
    return null
  }
  const id = valor['plantilla_id']
  const nombre = valor['nombre']
  const delSistema = valor['es_del_sistema']
  if (!esTexto(id) || !esTexto(nombre) || !esBooleano(delSistema)) {
    return null
  }

  // El historial es una lista: si no llega como lista, se queda vacia. Un
  // historial vacio es un valor por defecto, no una pantalla rota.
  const versiones: VersionPlantilla[] = []
  const lista = valor['versiones']
  if (Array.isArray(lista)) {
    for (const item of lista) {
      const version = aVersion(item)
      if (version !== null) {
        versiones.push(version)
      }
    }
  }

  // La version activa: el backend puede mandarla suelta (`version_activa`) o
  // solo deducirse del historial. Las dos formas valen.
  const versionActivaCruda = valor['version_activa']
  const activa = versiones.find((version) => version.activa)
  let versionActiva: number | null
  if (versionActivaCruda === undefined) {
    versionActiva = activa?.version ?? null
  } else if (versionActivaCruda === null) {
    versionActiva = null
  } else if (esNumero(versionActivaCruda)) {
    versionActiva = versionActivaCruda
  } else {
    return null
  }

  // La instruccion y el esquema siempre se muestran, incluso cuando no hay
  // version activa. El backend identifica la version representativa (activa
  // o, en su defecto, la mas reciente) en `version`.
  const instruccionCruda = valor['instruccion']
  const esquemaCrudo = valor['esquema']
  const versionRepresentativa = versiones.find((version) => version.version === valor['version'])
    ?? activa
    ?? versiones[0]
  const instruccion = esTexto(instruccionCruda)
    ? instruccionCruda
    : (versionRepresentativa?.instruccion ?? '')
  const esquema = esRegistro(esquemaCrudo)
    ? esquemaCrudo
    : (versionRepresentativa?.esquema ?? {})

  return {
    plantilla_id: id,
    nombre: nombre,
    organizacion_id: organizacionDe(valor['organizacion_id']),
    es_del_sistema: delSistema,
    version_activa: versionActiva,
    instruccion: instruccion,
    esquema: esquema,
    versiones: versiones,
  }
}

// ---------------------------------------------------------------------------
// Los seis endpoints
// ---------------------------------------------------------------------------

/**
 * Las plantillas visibles para la organizacion.
 *
 * Las de la organizacion y las del sistema, cada una con su version y si
 * esta activa (7.1). Las que no tengan la forma esperada no entran en la
 * lista: una fila a medias no es una plantilla.
 */
export async function listarPlantillas(): Promise<Plantilla[]> {
  const resultado = await cliente.GET('/api/v1/plantillas')
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  const recurso = recursoDe(resultado)
  if (!Array.isArray(recurso)) {
    return []
  }
  const plantillas: Plantilla[] = []
  for (const item of recurso) {
    const plantilla = aPlantilla(item)
    if (plantilla !== null) {
      plantillas.push(plantilla)
    }
  }
  return plantillas
}

/** Versiones visibles de plantilla para filtrar documentos analizados. */
export async function listarOpcionesFiltroPlantillas(): Promise<OpcionFiltroPlantilla[]> {
  const resultado = await cliente.GET('/api/v1/plantillas/opciones-filtro')
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  const recurso = recursoDe(resultado)
  if (!Array.isArray(recurso)) return []

  return recurso.flatMap((item): OpcionFiltroPlantilla[] => {
    if (!esRegistro(item)) return []
    const id = item['plantilla_id']
    const nombre = item['nombre']
    const version = item['version']
    const activa = item['activa']
    const esDelSistema = item['es_del_sistema']
    const analisis = item['analisis']
    if (
      !esTexto(id) ||
      !esTexto(nombre) ||
      !esNumero(version) ||
      !esBooleano(activa) ||
      !esBooleano(esDelSistema) ||
      !esNumero(analisis)
    ) {
      return []
    }
    return [{
      plantilla_id: id,
      nombre,
      version,
      activa,
      es_del_sistema: esDelSistema,
      analisis,
    }]
  })
}

/** El detalle de una plantilla, con su historial de versiones. */
export async function obtenerPlantilla(
  plantilla_id: string,
): Promise<PlantillaDetalle | null> {
  const resultado = await cliente.GET('/api/v1/plantillas/{plantilla_id}', {
    params: { path: { plantilla_id: plantilla_id } },
  })
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return aDetalle(recursoDe(resultado))
}

/** Crea una plantilla. La version y la activa las asigna el servidor (CE-01). */
export async function crearPlantilla(
  cuerpo: DatosPlantilla,
): Promise<Plantilla | null> {
  const resultado = await cliente.POST('/api/v1/plantillas', {
    body: {
      nombre: cuerpo.nombre,
      instruccion: cuerpo.instruccion,
      esquema: cuerpo.esquema,
    },
  })
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return aPlantilla(recursoDe(resultado))
}

/**
 * Edita una plantilla creando una version nueva.
 *
 * **No se manda el nombre**: el nombre identifica la plantilla y no cambia
 * (S2). La version anterior queda intacta (CA-01).
 */
export async function editarPlantilla(
  plantilla_id: string,
  cuerpo: DatosEdicion,
): Promise<Plantilla | null> {
  const resultado = await cliente.PUT('/api/v1/plantillas/{plantilla_id}', {
    params: { path: { plantilla_id: plantilla_id } },
    body: {
      instruccion: cuerpo.instruccion,
      esquema: cuerpo.esquema,
    },
  })
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return aPlantilla(recursoDe(resultado))
}

/** Activa una version anterior (7.4). */
export async function activarVersion(
  plantilla_id: string,
  version: number,
): Promise<Plantilla | null> {
  const resultado = await cliente.PUT(
    '/api/v1/plantillas/{plantilla_id}/versiones/{version}/activar',
    {
      params: { path: { plantilla_id: plantilla_id, version: version } },
    },
  )
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return aPlantilla(recursoDe(resultado))
}

/**
 * Desactiva una version.
 *
 * La plantilla se queda sin version activa: los analisis nuevos fallan con
 * 422 hasta que se active una (SP-12). Los analisis que ya la usaron siguen
 * consultables (CA-07).
 */
export async function desactivarVersion(
  plantilla_id: string,
  version: number,
): Promise<Plantilla | null> {
  const resultado = await cliente.PUT(
    '/api/v1/plantillas/{plantilla_id}/versiones/{version}/desactivar',
    {
      params: { path: { plantilla_id: plantilla_id, version: version } },
    },
  )
  if (!resultado.response.ok) {
    throw errorDeLaRespuesta(resultado.error, resultado.response.status)
  }
  return aPlantilla(recursoDe(resultado))
}
