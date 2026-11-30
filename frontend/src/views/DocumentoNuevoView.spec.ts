import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * La pantalla de carga de documentos (HU-06).
 *
 * Aqui se comprueba lo que la pantalla **decide** y lo que **muestra**:
 *
 * - El documento se registra downloaded once: un fallo de subida deja el
 *   reintento a la vista y no crea otro documento (CA-10).
 * - Un duplicado no es un callejon: el error original se queda en la pantalla
 *   y se ofrece continuar con el documento que ya existe (SP-03).
 *
 * El servicio de carga va de mentira: lo que interesa es el flujo de la
 * pantalla, no el SDK de Storage.
 */
const servicio = vi.hoisted(() => ({
  validarYLeerPdf: vi.fn(),
  crearDocumento: vi.fn(),
  subirYConfirmarArchivo: vi.fn(),
}))

vi.mock('pdfjs-dist', () => ({
  getDocument: vi.fn(),
  GlobalWorkerOptions: { workerSrc: '' },
}))
vi.mock('pdfjs-dist/build/pdf.worker.min.mjs?url', () => ({ default: '/pdf.worker.js' }))
vi.mock('@/api/cliente', () => ({
  cliente: { POST: vi.fn() },
  errorDeLaRespuesta: vi.fn(),
}))
vi.mock('@/api/supabase', () => ({
  supabase: { storage: { from: vi.fn() } },
}))

// El error de duplicado es real: la vista lo reconoce con `instanceof`.
vi.mock('@/services/cargaDocumento', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/cargaDocumento')>()
  return {
    ...original,
    validarYLeerPdf: servicio.validarYLeerPdf,
    crearDocumento: servicio.crearDocumento,
    subirYConfirmarArchivo: servicio.subirYConfirmarArchivo,
  }
})

import { ErrorDocumentoDuplicado } from '@/services/cargaDocumento'
import DocumentoNuevoView from '@/views/DocumentoNuevoView.vue'

const METADATOS = {
  nombre: 'informe.pdf',
  tamanoBytes: 2048,
  hashSha256: 'a'.repeat(64),
  paginas: 3,
}

const FALLO_DE_SUBIDA = new Error(
  'The PDF could not be uploaded to storage. Check the connection and try again.',
)

async function montar() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'inicio', component: { template: '<p>inicio</p>' } },
      {
        path: '/documentos',
        name: 'documentos',
        component: { template: '<p>documentos</p>' },
      },
      {
        path: '/documentos/nuevo',
        name: 'documento-nuevo',
        component: DocumentoNuevoView,
      },
      {
        path: '/documentos/:id',
        name: 'documento-detalle',
        component: { template: '<p>detalle</p>' },
      },
    ],
  })
  await router.push('/documentos/nuevo')
  await router.isReady()
  const wrapper = mount(DocumentoNuevoView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

/** Elige un PDF en el campo de archivo, como si la persona lo seleccionara. */
async function elegirArchivo(wrapper: VueWrapper): Promise<void> {
  const campos = wrapper.findAll('input:not([type="file"])')
  await campos[0]!.setValue('Example service')
  await campos[1]!.setValue('1.0')
  await campos[2]!.setValue('Example report')
  await campos[3]!.setValue('Test Owner')
  await campos[4]!.setValue('owner@example.com')
  const entrada = wrapper.find('#archivo-pdf')
  const archivo = new File([new Uint8Array([1])], 'informe.pdf', {
    type: 'application/pdf',
  })
  Object.defineProperty(entrada.element, 'files', {
    value: [archivo],
    configurable: true,
  })
  await entrada.trigger('change')
  await flushPromises()
}

/** Pulsa el boton principal de la pantalla. */
async function archivar(wrapper: VueWrapper): Promise<void> {
  await wrapper.find('#archivar-pdf').trigger('click')
  await flushPromises()
}

describe('DocumentoNuevoView', () => {
  beforeEach(() => {
    servicio.validarYLeerPdf.mockReset()
    servicio.crearDocumento.mockReset()
    servicio.subirYConfirmarArchivo.mockReset()

    servicio.validarYLeerPdf.mockResolvedValue(METADATOS)
    servicio.crearDocumento.mockResolvedValue({
      documentoId: 'doc-1',
      ruta: 'org/user/doc-1.pdf',
    })
    servicio.subirYConfirmarArchivo.mockResolvedValue(undefined)
  })

  it('una subida fallida no vuelve a registrar el documento y el reintento vuelve a subir el archivo', async () => {
    // CA-10: la subida falla por red.
    servicio.subirYConfirmarArchivo.mockRejectedValueOnce(FALLO_DE_SUBIDA)

    const { wrapper } = await montar()
    await elegirArchivo(wrapper)
    await archivar(wrapper)

    // The document was registered downloaded once.
    expect(servicio.crearDocumento).toHaveBeenCalledTimes(1)
    expect(servicio.subirYConfirmarArchivo).toHaveBeenCalledTimes(1)
    // La pantalla lo dice y deja el reintento a la vista.
    expect(wrapper.text()).toContain('The document was registered')
    expect(wrapper.find('#archivar-pdf').text()).toBe('Retry upload')
    // El error de la subida se queda en la pantalla (seccion 12).
    expect(wrapper.find('[role="alert"]').text()).toContain('The PDF could not be uploaded to storage')

    await archivar(wrapper)

    // El segundo intento reintenta la subida: no crea otro documento.
    expect(servicio.crearDocumento).toHaveBeenCalledTimes(1)
    expect(servicio.subirYConfirmarArchivo).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('The PDF was archived privately.')
    expect(wrapper.find('#archivar-pdf').text()).toBe('Processing…')
  })

  it('una confirmacion fallida deja el reintento disponible sin crear otro documento', async () => {
    // La subida va bien, pero el servidor no confirma el archivado.
    servicio.subirYConfirmarArchivo.mockRejectedValue(
      new Error('La API no pudo archivar el archivo.'),
    )

    const { wrapper } = await montar()
    await elegirArchivo(wrapper)
    await archivar(wrapper)

    expect(servicio.crearDocumento).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('The document was registered')
    expect(wrapper.find('#archivar-pdf').text()).toBe('Retry upload')
    expect(wrapper.find('[role="alert"]').text()).toContain('La API no pudo archivar el archivo.')

    await archivar(wrapper)

    // Reintentar vuelve a subir y a confirmar, sin registrar otro documento.
    expect(servicio.crearDocumento).toHaveBeenCalledTimes(1)
    expect(servicio.subirYConfirmarArchivo).toHaveBeenCalledTimes(2)
  })

  it('un duplicado ofrece continuar con el documento que ya existe', async () => {
    // SP-03: el mismo archivo ya esta registrado por esta persona.
    servicio.crearDocumento.mockRejectedValue(
      new ErrorDocumentoDuplicado(
        'Ya existe un documento con el mismo contenido',
        'doc-existente',
      ),
    )

    const { wrapper, router } = await montar()
    await elegirArchivo(wrapper)
    await archivar(wrapper)

    // El error original no se pierde: se queda en la pantalla.
    expect(wrapper.find('[role="alert"]').text()).toContain(
      'Ya existe un documento con el mismo contenido',
    )
    // Y ademas ofrece continuar con el documento que ya existe.
    const continuar = wrapper.find('#continuar-documento-existente')
    expect(continuar.exists()).toBe(true)

    await continuar.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('documento-detalle')
    expect(router.currentRoute.value.params.id).toBe('doc-existente')
  })
})
