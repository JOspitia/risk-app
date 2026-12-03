import { describe, expect, it } from 'vitest'

import {
  MAX_TEMPLATE_FIELDS,
  RESERVED_FIELD_KEYS,
  createTemplateField,
  fieldsToSchema,
  fieldsToSchemaText,
  isFieldKey,
  schemaTextToFields,
  schemaToFields,
  validateTemplateFields,
  type TemplateField,
} from './templateFields'

const FIELD: TemplateField = {
  key: 'amount',
  type: 'number',
  description: 'Amount in the contract currency',
  required: true,
}

describe('fieldsToSchema', () => {
  it('builds the object schema the backend expects', () => {
    expect(fieldsToSchema([FIELD])).toEqual({
      type: 'object',
      properties: {
        amount: {
          type: 'number',
          description: 'Amount in the contract currency',
        },
      },
      required: ['amount'],
      additionalProperties: false,
    })
  })

  it('allows null in a field that is not required, as the seeded templates do', () => {
    const schema = fieldsToSchema([{ ...FIELD, required: false }])

    expect(schema['properties']).toEqual({
      amount: {
        type: ['number', 'null'],
        description: 'Amount in the contract currency',
      },
    })
    expect(schema['required']).toEqual([])
  })

  it('declares the items of a list of text', () => {
    const schema = fieldsToSchema([
      { key: 'clauses', type: 'text_list', description: '', required: true },
    ])

    expect(schema['properties']).toEqual({
      clauses: { type: 'array', items: { type: 'string' } },
    })
  })

  it('omits an empty description instead of sending an empty string', () => {
    const schema = fieldsToSchema([{ ...FIELD, description: '' }])

    expect(schema['properties']).toEqual({ amount: { type: 'number' } })
  })

  it('leaves out a row without a key, because the key names the field', () => {
    const schema = fieldsToSchema([createTemplateField(), FIELD])

    expect(schema['properties']).toEqual({ amount: { type: 'number', description: FIELD.description } })
  })

  it('writes the schema text the advanced mode displays', () => {
    expect(fieldsToSchemaText([])).toBe(
      '{\n  "type": "object",\n  "properties": {},\n  "required": [],\n  "additionalProperties": false\n}',
    )
  })
})

describe('schemaToFields', () => {
  it('reads the schema the seeded templates use', () => {
    const parsed = schemaToFields({
      type: 'object',
      properties: {
        risk_field_1: { type: ['string', 'null'], description: 'First risk field' },
        risk_field_2: { type: ['string', 'null'], description: 'Second risk field' },
      },
      required: [],
      additionalProperties: false,
    })

    expect(parsed).toEqual({
      ok: true,
      fields: [
        {
          key: 'risk_field_1',
          type: 'text',
          description: 'First risk field',
          required: false,
        },
        {
          key: 'risk_field_2',
          type: 'text',
          description: 'Second risk field',
          required: false,
        },
      ],
    })
  })

  it('reads a required field as a single type', () => {
    const parsed = schemaToFields({
      type: 'object',
      properties: { amount: { type: 'number' } },
      required: ['amount'],
      additionalProperties: false,
    })

    expect(parsed).toEqual({ ok: true, fields: [{ ...FIELD, description: '' }] })
  })

  it('reads a list of text', () => {
    const parsed = schemaToFields({
      type: 'object',
      properties: { clauses: { type: ['array', 'null'], items: { type: 'string' } } },
    })

    expect(parsed).toEqual({
      ok: true,
      fields: [{ key: 'clauses', type: 'text_list', description: '', required: false }],
    })
  })

  it('reads a schema without properties as a template with no fields', () => {
    expect(schemaToFields({ type: 'object' })).toEqual({ ok: true, fields: [] })
  })

  it.each([
    ['a value that is not an object', 42, 'must be a JSON object'],
    [
      'a construct the engine does not support',
      { type: 'object', properties: { amount: { oneOf: [{ type: 'number' }] } } },
      'oneOf',
    ],
    [
      'an unsupported key',
      { type: 'object', properties: { amount: { type: 'number', minimum: 0 } } },
      'minimum',
    ],
    [
      'a field with allowed values',
      { type: 'object', properties: { severity: { type: 'string', enum: ['low'] } } },
      'enum',
    ],
    [
      'a nested object',
      { type: 'object', properties: { holder: { type: 'object', properties: {} } } },
      '`properties` in `properties.holder`',
    ],
    [
      'a field without a type',
      { type: 'object', properties: { amount: {} } },
      'must declare `type`',
    ],
    [
      'a list whose items are not text',
      { type: 'object', properties: { clauses: { type: 'array', items: { type: 'number' } } } },
      'items',
    ],
    [
      'a required field that also allows null',
      {
        type: 'object',
        properties: { amount: { type: ['number', 'null'] } },
        required: ['amount'],
      },
      'required and also allows null',
    ],
    [
      'an optional field that does not allow null',
      { type: 'object', properties: { amount: { type: 'number' } } },
      'does not allow null',
    ],
    [
      'a required name that properties does not declare',
      { type: 'object', properties: {}, required: ['amount'] },
      'does not declare',
    ],
    [
      'a required name repeated',
      {
        type: 'object',
        properties: { amount: { type: 'number' } },
        required: ['amount', 'amount'],
      },
      'more than once',
    ],
    ['a schema that does not describe an object', { type: 'string' }, 'must describe an object'],
    [
      'a description of the object itself',
      { type: 'object', description: 'A risk', properties: {} },
      'does not keep',
    ],
    [
      'an additionalProperties value other than false',
      { type: 'object', properties: {}, additionalProperties: true },
      'must be `false`',
    ],
  ])('rejects %s instead of rewriting the schema', (_case, schema, message) => {
    const parsed = schemaToFields(schema)

    expect(parsed.ok).toBe(false)
    if (!parsed.ok) {
      expect(parsed.error).toContain(message)
    }
  })
})

describe('schemaTextToFields', () => {
  it('reports text that is not JSON', () => {
    const parsed = schemaTextToFields('{this is not json')

    expect(parsed.ok).toBe(false)
    if (!parsed.ok) {
      expect(parsed.error).toContain('not valid JSON')
    }
  })
})

describe('the round trip between the two modes', () => {
  it('returns the same fields after generating and parsing the schema', () => {
    const fields: TemplateField[] = [
      FIELD,
      { key: 'holder_name', type: 'text', description: '', required: false },
      { key: 'is_guaranteed', type: 'boolean', description: 'Whether there is a guarantee', required: true },
      { key: 'affected_clauses', type: 'text_list', description: '', required: false },
      { key: 'term_months', type: 'integer', description: '', required: false },
    ]

    const parsed = schemaTextToFields(fieldsToSchemaText(fields))

    expect(parsed).toEqual({ ok: true, fields: fields })
  })
})

describe('isFieldKey', () => {
  it.each(['amount', 'risk_field_2', 'a'])('accepts %s', (key) => {
    expect(isFieldKey(key)).toBe(true)
  })

  it.each(['Amount', 'risk field', 'risk__field', '_amount', 'risk_field_', '1_amount', ''])(
    'rejects %s',
    (key) => {
      expect(isFieldKey(key)).toBe(false)
    },
  )
})

describe('validateTemplateFields', () => {
  it('accepts a list of unique snake_case keys', () => {
    expect(validateTemplateFields([FIELD, { ...FIELD, key: 'holder_name' }])).toEqual({
      keyErrors: {},
      error: null,
    })
  })

  it('asks for the name of a row that has none', () => {
    expect(validateTemplateFields([createTemplateField()]).keyErrors).toEqual({
      0: 'Enter a field name.',
    })
  })

  it('explains the format of a key that is not snake_case', () => {
    expect(validateTemplateFields([{ ...FIELD, key: 'Holder Name' }]).keyErrors[0]).toContain(
      'lowercase letters',
    )
  })

  it('marks the second row that repeats a key', () => {
    expect(validateTemplateFields([FIELD, FIELD]).keyErrors).toEqual({
      1: 'The field name `amount` is already used.',
    })
  })

  it('refuses every name a finding already carries', () => {
    expect(RESERVED_FIELD_KEYS).toEqual(['key', 'title', 'description', 'evidence', 'confidence'])

    for (const reserved of RESERVED_FIELD_KEYS) {
      const validation = validateTemplateFields([{ ...FIELD, key: reserved }])

      expect(validation.keyErrors[0]).toContain(`already carries \`${reserved}\``)
    }
  })

  it('accepts a name that only contains a reserved word', () => {
    expect(validateTemplateFields([{ ...FIELD, key: 'finding_title' }]).keyErrors).toEqual({})
  })

  it('reports the field limit on the list', () => {
    const fields = Array.from({ length: MAX_TEMPLATE_FIELDS + 1 }, (_unused, index) => ({
      ...FIELD,
      key: `field_${index}`,
    }))

    const validation = validateTemplateFields(fields)

    expect(validation.error).toContain(`at most ${MAX_TEMPLATE_FIELDS} fields`)
    expect(validation.keyErrors).toEqual({})
  })
})
