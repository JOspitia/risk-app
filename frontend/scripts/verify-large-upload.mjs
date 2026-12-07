/**
 * Verifies the upload of a real, large PDF (Gate 3.4 and Gate 11).
 *
 * The gate "a 100-page PDF uploads successfully" demands a real file of the
 * real size: a 100 KB fixture proves nothing about the 50 MB limit. This
 * script performs **the same calls the browser performs**, in the same
 * order:
 *
 * 1. It reads the file, counts its pages with `pdfjs-dist`, and hashes it.
 * 2. It creates a local user with a profile and signs it in.
 * 3. It registers the metadata of the document through the API.
 * 4. It uploads the file to the private bucket with the token of the user.
 * 5. It confirms the archived file through the API.
 *
 * Every call goes through the public interface, so the storage policies and
 * the size limit of the bucket are the ones the product meets.
 *
 * Usage from `frontend/`:
 *
 *     node scripts/make-large-pdf.mjs --pages 100 --size-mb 30 --out ../tmp/report.pdf
 *     node scripts/verify-large-upload.mjs --pdf ../tmp/report.pdf \
 *         --supabase-url http://127.0.0.1:54321 --anon-key <key> --service-role-key <key>
 *
 * The exit code is 0 when the document is registered, archived, and readable
 * again through the API, and 1 otherwise.
 */

import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { basename } from 'node:path'
import { randomUUID } from 'node:crypto'

import { createClient } from '@supabase/supabase-js'
import { getDocument } from 'pdfjs-dist/legacy/build/pdf.mjs'

const DOCUMENTS_BUCKET = 'documents'

function parseArguments(argv) {
  const options = {
    pdf: '',
    supabaseUrl: '',
    anonKey: '',
    serviceRoleKey: '',
    apiUrl: 'http://127.0.0.1:8000',
    expectedPages: 100,
  }
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index]
    const value = argv[index + 1]
    if (argument === '--pdf') {
      options.pdf = value
      index += 1
    } else if (argument === '--supabase-url') {
      options.supabaseUrl = value
      index += 1
    } else if (argument === '--anon-key') {
      options.anonKey = value
      index += 1
    } else if (argument === '--service-role-key') {
      options.serviceRoleKey = value
      index += 1
    } else if (argument === '--api-url') {
      options.apiUrl = value
      index += 1
    } else if (argument === '--expected-pages') {
      options.expectedPages = Number(value)
      index += 1
    }
  }
  return options
}

function fail(message) {
  console.error(`\nresult: fail\n${message}`)
  process.exit(1)
}

/** Counts the pages of the PDF, so the file is proven to be a real document. */
async function countPages(bytes) {
  const loadingTask = getDocument({ data: bytes })
  const document_ = await loadingTask.promise
  const pages = document_.numPages
  await loadingTask.destroy()
  return pages
}

async function main() {
  const options = parseArguments(process.argv.slice(2))
  if (!options.pdf) fail('The path of the PDF is required (--pdf).')
  if (!options.supabaseUrl || !options.anonKey || !options.serviceRoleKey) {
    fail(
      'The Supabase URL, the anon key and the service role key are required ' +
        '(--supabase-url, --anon-key, --service-role-key).',
    )
  }

  const bytes = new Uint8Array(await readFile(options.pdf))
  const sizeBytes = bytes.length
  const sha256 = createHash('sha256').update(bytes).digest('hex')
  console.log(`file: ${basename(options.pdf)}`)
  console.log(`size: ${sizeBytes} bytes (${(sizeBytes / 1024 / 1024).toFixed(2)} MB)`)
  console.log(`sha256: ${sha256}`)

  // `pdfjs-dist` takes the ownership of the buffer it receives, so it reads
  // a copy: the bytes of the upload stay intact.
  const pages = await countPages(bytes.slice())
  console.log(`pages: ${pages}`)
  if (pages !== options.expectedPages) {
    fail(`The file has ${pages} pages and the gate names ${options.expectedPages}.`)
  }

  const email = `upload-verify-${randomUUID().slice(0, 12)}@example.com`
  const password = `${randomUUID().replace(/-/g, '')}Aa1!`

  // 1. The user, its profile and its membership, through the admin API and
  //    the REST API of the platform, exactly as the seeding scripts do.
  const admin = createClient(options.supabaseUrl, options.serviceRoleKey, {
    auth: { persistSession: false, autoRefreshToken: false },
  })
  const created = await admin.auth.admin.createUser({
    email,
    password,
    email_confirm: true,
  })
  if (created.error) fail(`The user could not be created: ${created.error.message}`)
  const userId = created.data.user.id

  const rest = `${options.supabaseUrl}/rest/v1`
  const serviceHeaders = {
    apikey: options.serviceRoleKey,
    Authorization: `Bearer ${options.serviceRoleKey}`,
    'Content-Type': 'application/json',
    Prefer: 'return=representation',
  }
  const organizations = await fetch(`${rest}/organizations?select=id&limit=1`, {
    headers: serviceHeaders,
  })
  let organizationId = (await organizations.json())?.[0]?.id
  if (!organizationId) {
    const organization = await fetch(`${rest}/organizations`, {
      method: 'POST',
      headers: serviceHeaders,
      body: JSON.stringify({ name: 'Upload Verify', slug: `upload-${randomUUID().slice(0, 8)}` }),
    })
    organizationId = (await organization.json())[0].id
  }
  await fetch(`${rest}/profiles`, {
    method: 'POST',
    headers: serviceHeaders,
    body: JSON.stringify({
      id: userId,
      organization_id: organizationId,
      role: 'analyst',
      first_name: 'Upload',
      last_name: 'Verify',
      email,
      must_change_password: false,
      active: true,
    }),
  })
  await fetch(`${rest}/organization_members`, {
    method: 'POST',
    headers: serviceHeaders,
    body: JSON.stringify({
      organization_id: organizationId,
      user_id: userId,
      role: 'analyst',
    }),
  })

  // 2. The session of the user, with the public key.
  const session = await createClient(options.supabaseUrl, options.anonKey, {
    auth: { persistSession: false, autoRefreshToken: false },
  }).auth.signInWithPassword({ email, password })
  if (session.error) fail(`The sign-in failed: ${session.error.message}`)
  const token = session.data.session.access_token
  const authHeaders = { Authorization: `Bearer ${token}` }

  // 3. The registration of the metadata, through the API.
  const registration = await fetch(`${options.apiUrl}/api/v1/documents`, {
    method: 'POST',
    headers: { ...authHeaders, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      file_name: basename(options.pdf),
      sha256,
      total_pages: pages,
      size_bytes: sizeBytes,
      mime_type: 'application/pdf',
      service: 'Upload verification',
      service_version: '1.0',
      evaluation_name: 'Upload verification',
      default_owner_name: 'Upload Verify',
      default_owner_email: email,
    }),
  })
  const registered = await registration.json()
  if (!registration.ok) {
    fail(`The document was not registered: ${JSON.stringify(registered)}`)
  }
  const documentId = registered.data.document_id
  const path = registered.data.path
  console.log(`registered: ${documentId}`)
  console.log(`path: ${path}`)

  // 4. The upload of the file to the private bucket, with the token of the
  //    user: the storage policies decide, as they do in the browser.
  const upload = await createClient(options.supabaseUrl, options.anonKey, {
    auth: { persistSession: false, autoRefreshToken: false },
    global: { headers: authHeaders },
  }).storage.from(DOCUMENTS_BUCKET).upload(path, bytes, {
    contentType: 'application/pdf',
    upsert: true,
  })
  if (upload.error) fail(`The file was not uploaded: ${upload.error.message}`)
  console.log('uploaded: yes')

  // 5. The confirmation of the archived file, through the API.
  const confirmation = await fetch(`${options.apiUrl}/api/v1/documents/${documentId}/file`, {
    method: 'POST',
    headers: authHeaders,
  })
  const confirmed = await confirmation.json()
  if (!confirmation.ok) {
    fail(`The file was not confirmed: ${JSON.stringify(confirmed)}`)
  }
  console.log('confirmed: yes')

  // 6. The file comes back through the API, with a signed URL.
  const download = await fetch(`${options.apiUrl}/api/v1/documents/${documentId}/download`, {
    headers: authHeaders,
  })
  if (!download.ok) fail('The archived file could not be read again.')
  console.log('download: the signed URL was issued')

  console.log('\nresult: pass')
}

main().catch((error) => {
  fail(error instanceof Error ? error.message : String(error))
})
