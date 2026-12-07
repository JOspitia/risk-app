/**
 * Generates a real PDF of a given size and page count, for the upload gate.
 *
 * The gate "a 100-page PDF uploads successfully" demands a real file of the
 * real size: a 100 KB fixture proves nothing about the 50 MB limit. This
 * script writes a valid PDF whose pages carry an incompressible image each,
 * so the file reaches the requested size and `pdfjs-dist` reads the pages.
 *
 * Usage from `frontend/`:
 *
 *     node scripts/make-large-pdf.mjs --pages 100 --size-mb 30 --out ../tmp/report.pdf
 *
 * The file is a fixture for a manual verification, so it is written outside
 * the repository by default.
 */

import { randomBytes } from 'node:crypto'
import { deflateSync } from 'node:zlib'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'

function parseArguments(argv) {
  const options = { pages: 100, sizeMb: 30, out: 'large-report.pdf' }
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index]
    const value = argv[index + 1]
    if (argument === '--pages') {
      options.pages = Number(value)
      index += 1
    } else if (argument === '--size-mb') {
      options.sizeMb = Number(value)
      index += 1
    } else if (argument === '--out') {
      options.out = value
      index += 1
    }
  }
  return options
}

function buildPdf(pages, sizeMb) {
  const targetBytes = Math.round(sizeMb * 1024 * 1024)
  const perPage = Math.max(1, Math.floor(targetBytes / pages))
  const objects = []
  const push = (body) => {
    objects.push(body)
    return objects.length // the object number, starting at 1
  }

  const catalogNumber = push(null) // reserved, filled at the end
  const pagesNumber = push(null) // reserved
  const pageNumbers = []
  const imageNumbers = []
  for (let index = 0; index < pages; index += 1) {
    imageNumbers.push(push(null)) // reserved
    pageNumbers.push(push(null)) // reserved
  }

  const imageData = randomBytes(perPage)
  const compressed = deflateSync(imageData)
  const width = 64
  const height = Math.max(1, Math.ceil(perPage / width))

  for (let index = 0; index < pages; index += 1) {
    const imageNumber = imageNumbers[index]
    objects[imageNumber - 1] = Buffer.concat([
      Buffer.from(
        `<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} ` +
          `/ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /FlateDecode /Length ${compressed.length} >>\nstream\n`,
      ),
      compressed,
      Buffer.from('\nendstream'),
    ])

    const pageNumber = pageNumbers[index]
    const content = Buffer.from(
      `q ${width} 0 0 ${height} 0 0 cm /Im0 Do Q\n`,
      'latin1',
    )
    const compressedContent = deflateSync(content)
    const contentNumber = push(
      Buffer.concat([
        Buffer.from(
          `<< /Length ${compressedContent.length} /Filter /FlateDecode >>\nstream\n`,
        ),
        compressedContent,
        Buffer.from('\nendstream'),
      ]),
    )
    objects[pageNumber - 1] = Buffer.from(
      `<< /Type /Page /Parent ${pagesNumber} 0 R /MediaBox [0 0 612 792] ` +
        `/Resources << /XObject << /Im0 ${imageNumber} 0 R >> >> /Contents ${contentNumber} 0 R >>`,
    )
  }

  objects[catalogNumber - 1] = Buffer.from(
    `<< /Type /Catalog /Pages ${pagesNumber} 0 R >>`,
  )
  objects[pagesNumber - 1] = Buffer.from(
    `<< /Type /Pages /Count ${pages} /Kids [${pageNumbers
      .map((number) => `${number} 0 R`)
      .join(' ')}] >>`,
  )

  const chunks = []
  let offset = 0
  const pushChunk = (buffer) => {
    chunks.push(buffer)
    offset += buffer.length
  }
  pushChunk(Buffer.from('%PDF-1.7\n%\xe2\xe3\xcf\xd3\n'))
  const offsets = []
  for (let index = 0; index < objects.length; index += 1) {
    offsets.push(offset)
    pushChunk(Buffer.from(`${index + 1} 0 obj\n`))
    pushChunk(objects[index])
    pushChunk(Buffer.from('\nendobj\n'))
  }
  const xrefOffset = offset
  let xref = `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`
  for (const entry of offsets) {
    xref += `${String(entry).padStart(10, '0')} 00000 n \n`
  }
  pushChunk(Buffer.from(xref))
  pushChunk(
    Buffer.from(
      `trailer\n<< /Size ${objects.length + 1} /Root ${catalogNumber} 0 R >>\n` +
        `startxref\n${xrefOffset}\n%%EOF\n`,
    ),
  )
  return Buffer.concat(chunks)
}

const options = parseArguments(process.argv.slice(2))
const pdf = buildPdf(options.pages, options.sizeMb)
const target = resolve(process.cwd(), options.out)
mkdirSync(dirname(target), { recursive: true })
writeFileSync(target, pdf)
console.log(
  `${target}: ${options.pages} pages, ${(pdf.length / 1024 / 1024).toFixed(2)} MiB`,
)
