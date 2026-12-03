-- =============================================================================
-- seed — Initial system data
--
-- Applied automatically by `supabase db reset` (and the first `supabase start`).
-- Idempotent: it can be reapplied without duplicating rows.
--
-- Contents:
-- - The v1 seed template (a system template visible to everyone).
--
-- It does NOT create users or organizations: the first administrator is created by
-- `backend/scripts/bootstrap_admin.py`, which uses the Supabase administration API
-- (`service_role`). Inserting the first admin into `auth.users` is fragile: Supabase
-- expects coordinated rows in `auth.users` and `auth.identities`, with an internal
-- format that can change between versions (ARCHITECTURE.md section 5.6).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- V1 seed template
--
-- `[DECIDIDO]` Seeded so the system can be tested end to end from the first migration,
-- without waiting for the client to define its fields (PP-13).
--
-- The schema uses JSON Schema, not a custom format: this is what the engine understands
-- and what Pydantic validates in the backend (HU-11 section 4).
--
-- A null `organization_id` means this is a system template: everyone can view it, but
-- only an organization administrator can edit it.
-- -----------------------------------------------------------------------------

insert into extraction_templates (
  organization_id, name, version, schema, instruction, active
)
values (
  null,
  'Generic v1',
  1,
  '{
    "type": "object",
    "properties": {
      "risk_field_1": {
        "type": ["string", "null"],
        "description": "First risk field"
      },
      "risk_field_2": {
        "type": ["string", "null"],
        "description": "Second risk field"
      }
    },
    "required": [],
    "additionalProperties": false
  }'::jsonb,
  'Extract the risk fields from the document. If a field does not appear, leave it null. Do not invent values.',
  true
)
on conflict do nothing;
