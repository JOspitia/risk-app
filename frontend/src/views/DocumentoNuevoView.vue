<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Boton from '@/components/Boton.vue'
import Panel from '@/components/Panel.vue'
import {
  crearDocumento,
  ErrorDocumentoDuplicado,
  subirYConfirmarArchivo,
  validarYLeerPdf,
} from '@/services/cargaDocumento'
import type { MetadatosPdf } from '@/services/cargaDocumento'

const router = useRouter()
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
/** La fase de la operacion en curso, para decir que esta pasando. */
const fase = ref<'validando' | 'registrando' | 'archivando' | null>(null)

/**
 * El documento quedo registrado, pero su archivo no.
 *
 * El registro no se repite: el reintento vuelve a subir el archivo a la misma
 * ruta. Por eso la pantalla lo dice y deja el reintento a la vista (CA-10).
 */
const REGISTRO_SIN_ARCHIVAR =
  'El documento quedo registrado, pero su archivo no se pudo archivar. Puedes reintentar la subida: no se creara otro documento.'

/** El documento esta registrado y su archivo todavia no. */
const registradoSinArchivar = computed(
  () => documentoId.value !== null && !archivado.value,
)

const mensajeDeOcupacion = computed(() => {
  switch (fase.value) {
    case 'registrando':
      return 'Registrando el documento…'
    case 'archivando':
      return 'Subiendo el PDF directamente al almacenamiento privado…'
    case 'validando':
    default:
      return 'Validando el PDF en el navegador…'
  }
})

const tamanoLegible = computed(() => {
  if (!metadatos.value) return ''
  return `${(metadatos.value.tamanoBytes / (1024 * 1024)).toFixed(2)} MB`
})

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
    error.value = fallo instanceof Error ? fallo.message : 'No se pudo validar el archivo.'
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
      const registro = await crearDocumento(metadatos.value)
      documentoId.value = registro.documentoId
      rutaArchivo.value = registro.ruta
    }

    fase.value = 'archivando'
    await subirYConfirmarArchivo(documentoId.value, rutaArchivo.value, archivo.value)
    archivado.value = true
    mensaje.value = 'El PDF quedo archivado de forma privada.'
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'No se pudo archivar el PDF.'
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
  <div class="space-y-6">
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        Cargar documento
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        El PDF se valida en este navegador y se sube directamente al almacenamiento privado.
      </p>
    </header>

    <Panel titulo="Seleccionar un PDF">
      <div class="space-y-4">
        <p class="text-sm text-texto-2">
          Solo se aceptan archivos PDF digitales de hasta 50 MB. El contenido no pasa por la API.
        </p>
        <label
          class="block text-sm font-medium text-texto"
          for="archivo-pdf"
        >
          Archivo PDF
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
          Se verifica la firma PDF, se calcula SHA-256 y se cuentan las páginas en el navegador.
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
          Continuar con el documento existente
        </Boton>

        <dl
          v-if="metadatos"
          class="grid gap-2 border border-borde bg-superficie-2 p-3 text-sm sm:grid-cols-3"
        >
          <div>
            <dt class="text-texto-3">
              Nombre
            </dt>
            <dd class="break-all text-texto">
              {{ metadatos.nombre }}
            </dd>
          </div>
          <div>
            <dt class="text-texto-3">
              Tamaño
            </dt>
            <dd class="text-texto">
              {{ tamanoLegible }}
            </dd>
          </div>
          <div>
            <dt class="text-texto-3">
              Páginas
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
            :deshabilitado="!metadatos || ocupado || archivado"
            @click="archivar"
          >
            {{ archivado ? 'Archivado' : documentoId ? 'Reintentar subida' : 'Archivar PDF' }}
          </Boton>
          <Boton
            v-if="archivado && documentoId !== null"
            variante="secundario"
            :deshabilitado="ocupado"
            @click="router.push({ name: 'documento-analisis', params: { id: documentoId } })"
          >
            Analizar documento
          </Boton>
          <Boton
            :deshabilitado="ocupado"
            @click="router.push({ name: 'documentos' })"
          >
            Cancelar
          </Boton>
        </div>
      </div>
    </Panel>
  </div>
</template>
