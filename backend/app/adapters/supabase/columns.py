"""Shared column projections for database tables.

When a model gains a field, **all** projections, `RETURNING` clauses, and row
mappers must change. A mismatch otherwise surfaces as a runtime failure far
from the edit that caused it (`SKILL.md` 4.4 and 12.9).

Duplicating projections across queries guarantees they will drift apart.
"""

from __future__ import annotations

# `profiles`: the user's business data. Do not request `deleted_at` or
# `created_at`: these are internal table columns, not domain concepts.
PROFILE_COLUMNS = (
    "id, first_name, last_name, second_last_name, display_name, email, role, "
    "organization_id, must_change_password, active"
)

# `profiles`: the only column written by the backend when confirming a
# credential change. It lives here so writes are not scattered across the code:
# if the column name changes, it changes in one place.
PASSWORD_CHANGE_CONFIRMATION_COLUMN = "must_change_password"

# `profiles`: columns written by user administration (HU-03). The name has a
# suffix because `ROLE_COLUMNS` projects the `roles` table: duplicate constant
# names would silently overwrite one another.
PROFILE_ROLE_COLUMN = "role"
PROFILE_ACTIVE_COLUMN = "active"

# `public.health`: the public view that confirms the schema has been applied.
HEALTH_COLUMNS = "roles_loaded, permissions_loaded"

# `organization_members`: membership that defines isolation (ADR-33).
# `user_id` is included because membership lists the members; without it,
# a membership row would not identify its user.
MEMBERSHIP_COLUMNS = "organization_id, user_id, role"

# `revoked_sessions`: only `session_id` is stored, never the token (ADR-31).
REVOKED_SESSION_COLUMNS = "session_id, user_id, revoked_at, expires_at"

# `audit_log`: the audit trail. The database sets `created_at`.
AUDIT_COLUMNS = "user_id,organization_id,actor,action,entity,entity_id,details,ip,user_agent"

# `roles`: the role catalog. `is_system` indicates a built-in role that cannot
# be changed by the application.
ROLE_COLUMNS = "key, name, description, is_system"

# `permissions`: the permission catalog.
PERMISSION_COLUMNS = "key, name, description"

# `role_permissions`: the matrix. It lives in data: adding a permission is an
# `insert`, not a deployment (ADR-12).
ROLE_PERMISSION_COLUMNS = "role, permission"

# `model_configurations`: model settings, scoped to a user or organization
# (HU-04). Do not request `deleted_at`: it is an internal column, and queries
# filter on it.
MODEL_CONFIGURATION_COLUMNS = (
    "user_id, organization_id, scope, model, execution_mode, "
    "chunk_size_pages, overlap_pages, context_window, temperature"
)

# `documents`: the reanalysis projection (HU-10). It is shorter than the full
# document record: only the owner, organization, status, and archived file path
# are needed here.
REANALYSIS_DOCUMENT_COLUMNS = "id,user_id,organization_id,status,file_path"

# `documents`: fields returned by the HU-09 list and detail queries.
DOCUMENT_QUERY_COLUMNS = (
    "id,user_id,organization_id,file_name,sha256_hash,total_pages,"
    "size_bytes,file_path,mime_type,archived_at,status,error_message,"
    "created_at,updated_at,service,service_version,evaluation_name,"
    "default_owner_name,default_owner_email,report_date,due_date,source_pentest_id"
)

# `document_analyses`: the fields exposed through the analysis response DTO,
# plus `template_id` and `created_at`, which are read only to resolve the
# template name and the analysis timestamp and are **not** exposed by the API.
DOCUMENT_ANALYSIS_QUERY_COLUMNS = (
    "document_id,total_chunks,executive_summary,risks,summaries,"
    "template_version,template_id,created_at"
)

# `extraction_templates`: the minimum projection needed to name the template
# that produced an analysis. RLS decides which rows the actor can see.
TEMPLATE_NAME_COLUMNS = "id,name"

CHUNK_QUERY_COLUMNS = "chunk_index,start_page,end_page,summary,structured_data"
JOB_DOCUMENT_QUERY_COLUMNS = (
    "id,status,progress,current_step,duration_ms,error_message,started_at,finished_at"
)

# `document_analyses` and `analysis_history`: the analysis projection used for
# comparison (HU-10). The same constant works for both tables: current and prior
# analyses are read the same way, and `risks` is what is compared (CA-12).
ANALYSIS_COLUMNS = "id,document_id,template_id,template_version,risks"

# `extraction_templates`: columns for a template version (HU-11). `active` is
# needed because the list shows whether each template has an active version;
# `created_at` is needed to sort the history.
TEMPLATE_COLUMNS = "id,organization_id,name,version,schema,instruction,active,created_at"
