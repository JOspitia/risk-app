import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ModelDownloadDialog from '@/components/ModelDownloadDialog.vue'

const MODEL = 'Llama 3.2 3B'
const BYTES = 2200 * 1024 * 1024

describe('ModelDownloadDialog', () => {
  it('asks for consent and explains the download size, duration, and one-time download', async () => {
    // CA-03: the dialog explains the size, estimated time, and that this is a
    // one-time download; downloading does not start until the button is clicked.
    const wrapper = mount(ModelDownloadDialog, {
      props: {
        open: true,
        modelName: MODEL,
        totalBytes: BYTES,
      },
    })

    const text = wrapper.text()
    expect(text).toContain(MODEL)
    expect(text).toContain('2.2 GB')
    expect(text).toContain('downloaded once')
    expect(text).toContain('minutes')
    expect(text).toContain('Analysis runs locally')
    expect(text).toContain('archived in private project storage')
    expect(text).toContain('Document text is not sent to public AI services')

    // Nothing is downloaded until the button is clicked.
    expect(wrapper.emitted('download')).toBeUndefined()
    await wrapper.find('#confirm-download').trigger('click')
    expect(wrapper.emitted('download')).toHaveLength(1)
  })
})
