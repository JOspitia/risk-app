-- =============================================================================
-- 037 — The seeded data in English
--
-- The seed data is what the interface shows: the template's name, its
-- extraction instruction and the description of its fields.
--
-- The migration that seeded it (021) is already applied and is not touched:
-- the rows are updated here instead. The same rows exist in every
-- organization, because the seed copied the system template to each one.
--
-- The **keys** use English identifiers (`risk_field_1`, `risk_field_2`): they are the identifiers
-- that the stored analyses already carry in `data`, and the validation of a
-- result compares them against the schema of the template. What changes is the
-- prose that a person reads.
--
-- Refs: ADR-60
-- =============================================================================

update public.extraction_templates
   set name = 'Generic v1',
       instruction = 'Extract the risk fields from the document. If a field does not appear, leave it null. Do not invent values.',
       schema = jsonb_set(
         jsonb_set(
           schema,
            '{properties,risk_field_1,description}',
           '"First risk field"'::jsonb
         ),
          '{properties,risk_field_2,description}',
         '"Second risk field"'::jsonb
       )
 where name = 'Generic v1'
   and deleted_at is null;
