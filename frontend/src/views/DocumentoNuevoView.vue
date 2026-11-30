<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import Boton from '@/components/Boton.vue'
import Dialogo from '@/components/Dialogo.vue'
import {
  crearDocumento,
  ErrorDocumentoDuplicado,
  subirYConfirmarArchivo,
  validarYLeerPdf,
} from '@/services/cargaDocumento'
import type { MetadatosPdf } from '@/services/cargaDocumento'

const router = useRouter()
const route = useRoute()
const entrada = ref<HTMLInputElement | null>(null)
const archivo = ref<File | null>(null)
const metadatos = ref<MetadatosPdf | null>(null)
const documentoId = ref<string | null>(null)
const rutaArchivo = ref<string | null>(null)
/** El documento que ya existe, cuando el hash sale duplicado (SP-03). */
const documentoExistenteId = ref<string | null>(null)
const ocupado = ref(false)
const archivado = ref(false)
const error = ref<string | null>(null)
const mensaje = ref<string | null>(null)
const pentest = ref({
  servicio: '',
  versionServicio: '',
  nombreEvaluacion: '',
  ownerDefectoNombre: '',
  ownerDefectoEmail: '',
  fechaReporte: '',
  fechaVencimiento: '',
  pentestOrigenId: null as string | null,
})
const cargandoOrigen = ref(false)
/** La fase de la operacion en curso, para decir que esta pasando. */
const fase = ref<'validando' | 'registrando' | 'archivando' | null>(null)

/**
 * El documento quedo registrado, pero su archivo no.
 *
 * El registro no se repite: el reintento vuelve a subir el archivo a la misma
 * ruta. Por eso la pantalla lo dice y deja el reintento a la vista (CA-10).
 */
const REGISTRO_SIN_ARCHIVAR =
  'The document was registered, but its file could not be archived. You can retry the upload: no other document will be created.'

/** El documento esta registrado y su archivo todavia no. */
const registradoSinArchivar = computed(
  () => documentoId.value !== null && !archivado.value,
)

const mensajeDeOcupacion = computed(() => {
  switch (fase.value) {
    case 'registrando':
      return 'Registering the document…'
    case 'archivando':
      return 'Uploading the PDF directly to private storage…'
    case 'validando':
    default:
      return 'Validating the PDF in the browser…'
  }
})

const tamanoLegible = computed(() => {
  if (!metadatos.value) return ''
  return `${(metadatos.value.tamanoBytes / (1024 * 1024)).toFixed(2)} MB`
})

const metadatosCompletos = computed(() =>
  pentest.value.servicio.trim() !== ''
  && pentest.value.versionServicio.trim() !== ''
  && pentest.value.nombreEvaluacion.trim() !== ''
  && pentest.value.ownerDefectoNombre.trim() !== ''
  && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(pentest.value.ownerDefectoEmail.trim()),
)

function siguienteVersion(version: string): string {
  const partes = version.split('.')
  const ultimo = partes.at(-1) ?? ''
  if (!/^\d+$/.test(ultimo)) return version
  partes[partes.length - 1] = String(Number(ultimo) + 1)
  return partes.join('.')
}

onMounted(() => {
  const origen = typeof route.query.clonar === 'string' ? route.query.clonar : null
  if (origen) void cargarPentestOrigen(origen)
})

async function cargarPentestOrigen(origen: string): Promise<void> {
  cargandoOrigen.value = true
  try {
    const respuesta = await cliente.GET('/api/v1/documentos/{documento_id}', {
      params: { path: { documento_id: origen } },
    })
    if (!respuesta.response.ok) throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    const datos = respuesta.data?.data
    if (!datos) throw new Error('The source report could not be loaded.')
    pentest.value = {
      servicio: datos.servicio ?? '',
      versionServicio: siguienteVersion(datos.version_servicio ?? ''),
      nombreEvaluacion: datos.nombre_evaluacion ?? '',
      ownerDefectoNombre: datos.owner_defecto_nombre ?? '',
      ownerDefectoEmail: datos.owner_defecto_email ?? '',
      fechaReporte: '',
      fechaVencimiento: '',
      pentestOrigenId: origen,
    }
    mensaje.value = 'A new report was started from the selected pentest. Findings are not copied.'
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'The source report could not be loaded.'
  } finally {
    cargandoOrigen.value = false
  }
}

async function seleccionar(evento: Event): Promise<void> {
  const seleccionado = (evento.target as HTMLInputElement).files?.[0] ?? null
  archivo.value = seleccionado
  metadatos.value = null
  documentoId.value = null
  rutaArchivo.value = null
  documentoExistenteId.value = null
  archivado.value = false
  error.value = null
  mensaje.value = null
  if (!seleccionado) return

  ocupado.value = true
  fase.value = 'validando'
  try {
    metadatos.value = await validarYLeerPdf(seleccionado)
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'The file could not be validated.'
    archivo.value = null
  } finally {
    ocupado.value = false
    fase.value = null
    if (entrada.value) entrada.value.value = ''
  }
}

async function archivar(): Promise<void> {
  if (!archivo.value || !metadatos.value || ocupado.value) return
  ocupado.value = true
  error.value = null
  mensaje.value = null
  documentoExistenteId.value = null
  try {
    if (documentoId.value === null || rutaArchivo.value === null) {
      // El documento se registra **una sola vez**. El reintento de la subida
      // vuelve a subir el archivo a la misma ruta: no crea otro documento
      // (CA-10).
      fase.value = 'registrando'
      const registro = await crearDocumento(metadatos.value, {
        ...pentest.value,
        fechaReporte: pentest.value.fechaReporte || null,
        fechaVencimiento: pentest.value.fechaVencimiento || null,
      })
      documentoId.value = registro.documentoId
      rutaArchivo.value = registro.ruta
    }

    fase.value = 'archivando'
    await subirYConfirmarArchivo(documentoId.value, rutaArchivo.value, archivo.value)
    archivado.value = true
    mensaje.value = 'The PDF was archived privately.'
    await router.push({ name: 'documento-analisis', params: { id: documentoId.value } })
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'The PDF could not be archived.'
    // El hash repetido no es un callejon: la persona puede seguir con el
    // documento que ya existe (SP-03).
    if (fallo instanceof ErrorDocumentoDuplicado) {
      documentoExistenteId.value = fallo.documentoExistenteId
    }
  } finally {
    ocupado.value = false
    fase.value = null
  }
}

/** Continuar con el documento que ya tiene el mismo contenido (SP-03). */
async function continuarConElDocumentoExistente(): Promise<void> {
  if (documentoExistenteId.value === null) return
  await router.push({
    name: 'documento-detalle',
    params: { id: documentoExistenteId.value },
  })
}
</script>

<template>
  <Dialogo
    :abierto="true"
    titulo="New pentest / Upload report"
    ancho="amplio"
    @cerrar="router.push({ name: 'documentos' })"
  >
    <div class="space-y-4">
      <p class="text-sm text-texto-3">
        Add report details, then extract findings locally in this browser.
      </p>
      <div class="space-y-4">
        <div class="grid gap-4 sm:grid-cols-2">
          <label class="space-y-1 text-sm text-texto"><span>Service *</span><input
            v-model="pentest.servicio"
            class="w-full border border-borde-control bg-superficie-2 p-2"
            placeholder="E.g. 360 Risk Control"
            maxlength="255"
            required
          ></label>
          <label class="space-y-1 text-sm text-texto"><span>Service version *</span><input
            v-model="pentest.versionServicio"
            class="w-full border border-borde-control bg-superficie-2 p-2"
            placeholder="E.g. 1.1 or 2.0"
            maxlength="100"
            required
          ></label>
          <label class="space-y-1 text-sm text-texto"><span>Pentest / report name *</span><input
            v-model="pentest.nombreEvaluacion"
            class="w-full border border-borde-control bg-superficie-2 p-2"
            placeholder="E.g. Pentest September 2026"
            maxlength="255"
            required
          ></label>
          <label class="space-y-1 text-sm text-texto"><span>Primary vulnerability owner *</span><input
            v-model="pentest.ownerDefectoNombre"
            class="w-full border border-borde-control bg-superficie-2 p-2"
            placeholder="Owner name"
            maxlength="255"
            required
          ></label>
          <label class="space-y-1 text-sm text-texto"><span>Owner email *</span><input
            v-model="pentest.ownerDefectoEmail"
            class="w-full border border-borde-control bg-superficie-2 p-2"
            type="email"
            placeholder="name@example.com"
            maxlength="255"
            required
          ></label>
          <label class="space-y-1 text-sm text-texto"><span>Report date</span><input
            v-model="pentest.fechaReporte"
            class="w-full border border-borde-control bg-superficie-2 p-2"
            type="date"
          ></label>
          <label class="space-y-1 text-sm text-texto"><span>Expiration date</span><input
            v-model="pentest.fechaVencimiento"
            class="w-full border border-borde-control bg-superficie-2 p-2"
            type="date"
          ></label>
        </div>
        <div
          class="border border-borde bg-superficie-2 p-3 text-sm text-texto-2"
          role="note"
        >
          The owner is assigned as the initial owner of findings from this report and can be changed for each vulnerability. Analysis runs locally on this device; the PDF is archived in private storage.
        </div>
        <p class="text-sm text-texto-2">
          Only digital PDF files up to 50 MB are accepted. The PDF content is never sent to the API.
        </p>
        <p class="text-sm text-texto-2">
          The PDF is validated in this browser and uploaded directly to private storage.
        </p>
        <label
          class="block text-sm font-medium text-texto"
          for="archivo-pdf"
        >
          PDF file
        </label>
        <input
          id="archivo-pdf"
          ref="entrada"
          class="block w-full border border-borde-control bg-superficie-2 p-2 text-sm text-texto focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primario"
          type="file"
          accept="application/pdf,.pdf"
          :disabled="ocupado"
          aria-describedby="ayuda-archivo"
          @change="seleccionar"
        >
        <p
          id="ayuda-archivo"
          class="text-xs text-texto-3"
        >
          The PDF signature is verified, SHA-256 is computed and the pages are counted in the browser.
        </p>

        <AvisoEnLinea
          v-if="error"
          :mensaje="error"
          tono="error"
        />
        <AvisoEnLinea
          v-if="registradoSinArchivar && !ocupado"
          :mensaje="REGISTRO_SIN_ARCHIVAR"
          tono="alerta"
        />
        <AvisoEnLinea
          v-if="mensaje"
          :mensaje="mensaje"
          tono="exito"
        />
        <Boton
          v-if="documentoExistenteId"
          id="continuar-documento-existente"
          variante="secundario"
          @click="continuarConElDocumentoExistente"
        >
          Continue with the existing document
        </Boton>

        <dl
          v-if="metadatos"
          class="grid gap-2 border border-borde bg-superficie-2 p-3 text-sm sm:grid-cols-3"
        >
          <div>
            <dt class="text-texto-3">
              File name
            </dt>
            <dd class="break-all text-texto">
              {{ metadatos.nombre }}
            </dd>
          </div>
          <div>
            <dt class="text-texto-3">
              Size
            </dt>
            <dd class="text-texto">
              {{ tamanoLegible }}
            </dd>
          </div>
          <div>
            <dt class="text-texto-3">
              Pages
            </dt>
            <dd class="text-texto">
              {{ metadatos.paginas }}
            </dd>
          </div>
        </dl>

        <div
          v-if="ocupado"
          class="space-y-2"
        >
          <p
            class="text-sm text-texto-2"
            role="status"
          >
            {{ mensajeDeOcupacion }}
          </p>
        </div>

        <div class="flex flex-wrap gap-2">
          <Boton
            id="archivar-pdf"
            variante="primario"
            :deshabilitado="!metadatos || !metadatosCompletos || ocupado || archivado || cargandoOrigen"
            @click="archivar"
          >
            {{ archivado ? 'Processing…' : documentoId ? 'Retry upload' : 'Save and extract findings' }}
          </Boton>
          <Boton
            :deshabilitado="ocupado"
            @click="router.push({ name: 'documentos' })"
          >
            Cancel
          </Boton>
        </div>
      </div>
    </div>
  </Dialogo>
</template>
