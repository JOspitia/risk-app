/**
 * Conversion between the guided field list and the template JSON Schema.
 *
 * A template schema describes the `data` object of one risk: the pipeline wraps
 * it in a fixed envelope (`services/analysisPipeline.ts`), so a template can
 * only declare fields. It cannot change `key`, `title`, `description`,
 * `evidence` or `confidence`.
 *
 * The backend accepts a subset of JSON Schema
 * (`backend/app/domain/services/template_schema_validation.py`): the keys
 * `type`, `properties`, `required`, `items`, `enum`, `additionalProperties`
 * and `description`. The guided form covers the part of that subset a person
 * can fill in without writing JSON: flat fields with a type, a description, and
 * whether they are required.
 *
 * **Conversion is lossless in both directions, or it fails.** A schema the
 * guided form cannot represent — an `enum`, a nested object, a field that is
 * required and also allows null, an optional field that does not allow null —
 * is rejected with a message instead of being rewritten: while the advanced
 * mode is open, the raw JSON is the source of truth.
 *
 * A field that is not required allows null, which is what the templates seeded
 * in `supabase/migrations/021_document_analysis.sql` do.
 */

/** The types the guided form offers. */
export type TemplateFieldType = 'text' | 'number' | 'integer' | 'boolean' | 'text_list'

/** One field requested from the model. */
export type TemplateField = {
  /** Machine key, in snake_case. The results screen humanizes it as the label. */
  key: string
  /** Type offered by the guided form. */
  type: TemplateFieldType
  /** What the model should extract. Empty when the author writes nothing. */
  description: string
  /** Whether the model must always return the field. */
  required: boolean
}

/** Result of parsing a schema into fields. */
export type TemplateFieldsParse =
  | { ok: true; fields: TemplateField[] }
  | { ok: false; error: string }

/** Result of validating a field list. */
export type TemplateFieldsValidation = {
  /** Message for the key of each row, by index. */
  keyErrors: Record<number, string>
  /** Message for the list as a whole, or `null` when the list is valid. */
  error: string | null
}

/** The type options, in the order the form offers them. */
export const TEMPLATE_FIELD_TYPE_OPTIONS: { value: TemplateFieldType; text: string }[] = [
  { value: 'text', text: 'Text' },
  { value: 'number', text: 'Number' },
  { value: 'integer', text: 'Whole number' },
  { value: 'boolean', text: 'Yes/no' },
  { value: 'text_list', text: 'List of text' },
]

/**
 * Maximum number of fields a template can declare.
 *
 * The limit is enforced by the backend as a domain constant
 * (`MAX_TEMPLATE_FIELDS`). The client repeats it so the author sees the limit
 * on the field instead of a 422 after saving.
 */
export const MAX_TEMPLATE_FIELDS = 30

/** Maximum length of a template name (`adapters/http/schemas/templates.py`). */
export const MAX_TEMPLATE_NAME_LENGTH = 120

/**
 * Maximum length of a template instruction.
 *
 * Enforced by the backend (`MAX_TEMPLATE_INSTRUCTION_LENGTH`); repeated here for
 * the same reason as the field limit.
 */
export const MAX_TEMPLATE_INSTRUCTION_LENGTH = 4000

/** A field key is snake_case: lowercase letters, digits, and single underscores. */
const FIELD_KEY_PATTERN = /^[a-z][a-z0-9]*(_[a-z0-9]+)*$/

/**
 * Names every finding already carries.
 *
 * The pipeline wraps the template schema as the `data` object of a risk inside
 * a fixed envelope, so a field with one of these names asks the model for
 * something the response already has. The model then returns an empty `data`
 * and the analysis extracts nothing: that is how the sample templates of the
 * first seeder failed. The guided form refuses the name instead of saving a
 * template that cannot be analyzed. Advanced mode stays the escape hatch for
 * whoever needs the raw schema.
 */
export const RESERVED_FIELD_KEYS = ['key', 'title', 'description', 'evidence', 'confidence']

/** The JSON Schema type name of each type the guided form offers. */
const TYPE_NAME_BY_FIELD_TYPE: Record<TemplateFieldType, string> = {
  text: 'string',
  number: 'number',
  integer: 'integer',
  boolean: 'boolean',
  text_list: 'array',
}

/** The reverse map. A type name the guided form does not offer is absent. */
const FIELD_TYPE_BY_TYPE_NAME: Record<string, TemplateFieldType | undefined> = {
  string: 'text',
  number: 'number',
  integer: 'integer',
  boolean: 'boolean',
  array: 'text_list',
}

/** Keys the backend interprets; anything else is rejected on save. */
const SUPPORTED_SCHEMA_KEYS = new Set([
  'type',
  'properties',
  'required',
  'items',
  'enum',
  'additionalProperties',
  'description',
])

/** A field with nothing filled in yet. */
export function createTemplateField(): TemplateField {
  return { key: '', type: 'text', description: '', required: false }
}

/** Whether a value is a key-readable object. */
function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

/** Whether a key is written in snake_case. */
export function isFieldKey(value: string): boolean {
  return FIELD_KEY_PATTERN.test(value)
}

/** The `type` of a schema node as a list of names, or `null` when it is not one. */
function typeNames(value: unknown): string[] | null {
  if (typeof value === 'string') return [value]
  if (Array.isArray(value) && value.every((entry) => typeof entry === 'string')) {
    return value as string[]
  }
  return null
}

/** The schema of one field. */
function propertySchema(field: TemplateField): Record<string, unknown> {
  const typeName = TYPE_NAME_BY_FIELD_TYPE[field.type]
  const schema: Record<string, unknown> = {
    type: field.required ? typeName : [typeName, 'null'],
  }
  if (field.type === 'text_list') {
    schema['items'] = { type: 'string' }
  }
  if (field.description !== '') {
    schema['description'] = field.description
  }
  return schema
}

/**
 * Build the schema object the API expects from a list of fields.
 *
 * A row without a key is left out: the key is what names the field, and the
 * form blocks the save until every row has one.
 */
export function fieldsToSchema(fields: TemplateField[]): Record<string, unknown> {
  const properties: Record<string, unknown> = {}
  const required: string[] = []
  for (const field of fields) {
    const key = field.key.trim()
    if (key === '') continue
    properties[key] = propertySchema(field)
    if (field.required) {
      required.push(key)
    }
  }
  return {
    type: 'object',
    properties: properties,
    required: required,
    additionalProperties: false,
  }
}

/** Build the schema text the advanced mode displays. */
export function fieldsToSchemaText(fields: TemplateField[]): string {
  return JSON.stringify(fieldsToSchema(fields), null, 2)
}

/** The message for a key the guided form cannot represent. */
function unsupportedKey(key: string, where: string): string {
  const location = where === '' ? '' : ` in \`${where}\``
  return `The schema uses \`${key}\`${location}, which the guided form does not support. Edit the schema in advanced mode.`
}

/** Whether the root `type` describes an object. */
function rootTypeError(value: unknown): string | null {
  if (value === undefined) return null
  const names = typeNames(value)
  if (names === null || !names.includes('object') || names.some((name) => name !== 'object' && name !== 'null')) {
    return 'The schema must describe an object. Edit the schema in advanced mode.'
  }
  return null
}

/** Result of parsing one field declared in `properties`. */
type ParsedField = { ok: true; field: TemplateField } | { ok: false; error: string }

/** Parse one field declared in `properties`. */
function parseField(key: string, node: unknown, isRequired: boolean): ParsedField {
  const where = `properties.${key}`
  if (!isRecord(node)) {
    return { ok: false, error: `The field \`${key}\` is not a JSON object. Edit the schema in advanced mode.` }
  }
  for (const nodeKey of Object.keys(node)) {
    if (nodeKey === 'type' || nodeKey === 'description' || nodeKey === 'items') continue
    return { ok: false, error: unsupportedKey(nodeKey, where) }
  }

  const description = node['description']
  if (description !== undefined && typeof description !== 'string') {
    return {
      ok: false,
      error: `The description of \`${key}\` must be text. Edit the schema in advanced mode.`,
    }
  }

  const names = typeNames(node['type'])
  if (names === null || names.length === 0) {
    return {
      ok: false,
      error: `The field \`${key}\` must declare \`type\` as text or a list of type names. Edit the schema in advanced mode.`,
    }
  }
  const nullable = names.includes('null')
  const declared = names.filter((name) => name !== 'null')
  const declaredName = declared.length === 1 ? declared[0] : undefined
  const fieldType = declaredName === undefined ? undefined : FIELD_TYPE_BY_TYPE_NAME[declaredName]
  if (fieldType === undefined) {
    return {
      ok: false,
      error: `The field \`${key}\` declares \`${names.join(', ')}\`, which the guided form does not offer. Edit the schema in advanced mode.`,
    }
  }

  const items = node['items']
  if (fieldType === 'text_list') {
    const isTextList =
      isRecord(items) && Object.keys(items).length === 1 && items['type'] === 'string'
    if (!isTextList) {
      return {
        ok: false,
        error: `The list \`${key}\` must declare \`items\` with \`type: "string"\`. Edit the schema in advanced mode.`,
      }
    }
  } else if (items !== undefined) {
    return { ok: false, error: unsupportedKey('items', where) }
  }

  if (isRequired && nullable) {
    return {
      ok: false,
      error: `The field \`${key}\` is required and also allows null, which the guided form cannot represent. Edit the schema in advanced mode.`,
    }
  }
  if (!isRequired && !nullable) {
    return {
      ok: false,
      error: `The field \`${key}\` is optional and does not allow null; the guided form makes every optional field nullable. Edit the schema in advanced mode.`,
    }
  }

  return {
    ok: true,
    field: {
      key: key,
      type: fieldType,
      description: description ?? '',
      required: isRequired,
    },
  }
}

/**
 * Parse a schema object into the guided field list.
 *
 * Fails, with a message that names what cannot be represented, whenever the
 * conversion would have to change the schema.
 */
export function schemaToFields(schema: unknown): TemplateFieldsParse {
  if (!isRecord(schema)) {
    return { ok: false, error: 'The schema must be a JSON object. Edit it in advanced mode.' }
  }
  for (const key of Object.keys(schema)) {
    if (!SUPPORTED_SCHEMA_KEYS.has(key)) {
      return { ok: false, error: unsupportedKey(key, '') }
    }
  }
  const typeError = rootTypeError(schema['type'])
  if (typeError !== null) {
    return { ok: false, error: typeError }
  }
  if (schema['items'] !== undefined) {
    return { ok: false, error: unsupportedKey('items', '') }
  }
  if (schema['enum'] !== undefined) {
    return { ok: false, error: unsupportedKey('enum', '') }
  }
  if (schema['description'] !== undefined) {
    return {
      ok: false,
      error: 'The schema describes the object itself with `description`, which the guided form does not keep. Edit the schema in advanced mode.',
    }
  }
  const additionalProperties = schema['additionalProperties']
  if (additionalProperties !== undefined && additionalProperties !== false) {
    return {
      ok: false,
      error: 'The value of `additionalProperties` must be `false`. Edit the schema in advanced mode.',
    }
  }

  const rawProperties = schema['properties']
  if (rawProperties !== undefined && !isRecord(rawProperties)) {
    return {
      ok: false,
      error: '`properties` must be a JSON object. Edit the schema in advanced mode.',
    }
  }
  const properties = isRecord(rawProperties) ? rawProperties : {}

  const requiredNames: string[] = []
  const rawRequired = schema['required']
  if (rawRequired !== undefined) {
    if (!Array.isArray(rawRequired) || !rawRequired.every((name) => typeof name === 'string')) {
      return {
        ok: false,
        error: '`required` must be a list of field names. Edit the schema in advanced mode.',
      }
    }
    for (const name of rawRequired as string[]) {
      if (!(name in properties)) {
        return {
          ok: false,
          error: `\`required\` names the field \`${name}\`, which \`properties\` does not declare. Edit the schema in advanced mode.`,
        }
      }
      if (requiredNames.includes(name)) {
        return {
          ok: false,
          error: `\`required\` names the field \`${name}\` more than once. Edit the schema in advanced mode.`,
        }
      }
      requiredNames.push(name)
    }
  }

  const fields: TemplateField[] = []
  for (const [key, node] of Object.entries(properties)) {
    const parsed = parseField(key, node, requiredNames.includes(key))
    if (!parsed.ok) {
      return parsed
    }
    fields.push(parsed.field)
  }
  return { ok: true, fields: fields }
}

/** Parse schema text into the guided field list. */
export function schemaTextToFields(text: string): TemplateFieldsParse {
  let value: unknown
  try {
    value = JSON.parse(text)
  } catch {
    return { ok: false, error: 'The schema is not valid JSON. Correct it in advanced mode.' }
  }
  return schemaToFields(value)
}

/**
 * Validate the field list before saving.
 *
 * The limits are the ones the backend applies, so the author sees them on the
 * field that caused them instead of a 422 after saving.
 */
export function validateTemplateFields(fields: TemplateField[]): TemplateFieldsValidation {
  const keyErrors: Record<number, string> = {}
  const seen: string[] = []
  fields.forEach((field, index) => {
    const key = field.key.trim()
    if (key === '') {
      keyErrors[index] = 'Enter a field name.'
      return
    }
    if (!isFieldKey(key)) {
      keyErrors[index] = 'Use lowercase letters, digits, and underscores, starting with a letter.'
      return
    }
    if (RESERVED_FIELD_KEYS.includes(key)) {
      keyErrors[index] =
        `Every finding already carries \`${key}\`; a field cannot repeat it. ` +
        'Choose another name.'
      return
    }
    if (seen.includes(key)) {
      keyErrors[index] = `The field name \`${key}\` is already used.`
      return
    }
    seen.push(key)
  })

  const error =
    fields.length > MAX_TEMPLATE_FIELDS
      ? `A template can define at most ${MAX_TEMPLATE_FIELDS} fields; it defines ${fields.length}. Remove a field before saving.`
      : null

  return { keyErrors: keyErrors, error: error }
}
