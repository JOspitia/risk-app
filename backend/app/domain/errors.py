"""Domain errors.

Each error carries **its own HTTP semantics**: the status code and
machine-readable code belong to the error, not to a decision made by the input
adapter. The global `adapters/http` handler only needs to read
`exc.http_status` and `exc.code`.

**Domain errors must not be rewrapped.** Catching one and re-raising it as
`RuntimeError` destroys its type, prevents the handler from recognizing it,
and turns every business error into a 500. This rule from `SKILL.md` 12.6 has
no exceptions: add required context to the error instead of wrapping it.

This module imports nothing: it is the innermost layer of the core and knows
nothing about FastAPI, Pydantic, or Supabase.
"""

from __future__ import annotations


class DomainError(Exception):
    """Base class for domain errors.

    Domain errors are *unchecked*: callers do not need to catch them, and the
    global handler translates them into API responses.
    """

    code: str = "unexpected_error"
    http_status: int = 500
    message: str = "Unexpected error"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.message
        super().__init__(self.message)


class DomainValidationError(DomainError):
    """The request violates a business or formatting rule."""

    code = "validation_error"
    http_status = 400
    message = "The request is not valid"


class UnauthenticatedError(DomainError):
    """No valid credential is present: it is missing, expired, or invalid."""

    code = "unauthenticated"
    http_status = 401
    message = "Not authenticated"


class ForbiddenError(DomainError):
    """The actor is authenticated but not allowed to perform the action."""

    code = "forbidden"
    http_status = 403
    message = "Operation not allowed"


class ProfileNotFoundError(DomainError):
    """The user is authenticated but has no row in `profiles`.

    This is not 404: the missing resource is the actor's **own** profile, and
    the error says exactly that. See `SP-07` in HU-01.
    """

    code = "profile_not_found"
    http_status = 403
    message = "The authenticated user has no profile"


class NotFoundError(DomainError):
    """The resource does not exist, or RLS filtered out the row."""

    code = "not_found"
    http_status = 404
    message = "Resource not found"


class ConflictError(DomainError):
    """The operation conflicts with the resource's current state."""

    code = "conflict"
    http_status = 409
    message = "The operation conflicts with the current state"


class DuplicateDocumentError(ConflictError):
    """The user already registered a non-deleted document with the same hash."""

    code = "duplicate_document"
    message = "A document with the same content already exists"

    def __init__(self, existing_document_id: str) -> None:
        super().__init__(self.message)
        self.existing_document_id = existing_document_id


class FileSizeLimitExceededError(DomainError):
    """The file exceeds the configured limit before it is registered."""

    code = "file_too_large"
    http_status = 413
    message = "The file exceeds the 50 MB limit"


class UnsupportedFileTypeError(DomainError):
    """The declared file type is not allowed in the private bucket."""

    code = "unsupported_file_type"
    http_status = 415
    message = "Only PDF files can be archived"


class SystemRoleError(DomainError):
    """A built-in system role is being changed.

    Roles marked `is_system` cannot be modified or deleted by the application.
    Change them through a migration, not a user action (CA-09, SP-05, and SP-06
    in HU-02).

    This is not 403: the actor **does** have permission to manage the catalog.
    Changing a system role is prohibited by a catalog rule, not a permission
    denial.
    """

    code = "system_role"
    http_status = 422
    message = "The role belongs to the system and cannot be modified"

    def __init__(self, message: str | None = None, role_key: str | None = None) -> None:
        if message is None and role_key is not None:
            message = f"The role '{role_key}' belongs to the system and cannot be modified"
        super().__init__(message)
        self.role_key = role_key


class DuplicateRoleError(DomainError):
    """A role with this key already exists (SP-07 in HU-02)."""

    code = "duplicate_role"
    http_status = 409
    message = "The role already exists"

    def __init__(self, message: str | None = None, role_key: str | None = None) -> None:
        if message is None and role_key is not None:
            message = f"The role '{role_key}' already exists"
        super().__init__(message)
        self.role_key = role_key


class InvalidOperationError(DomainError):
    """The operation is not allowed in the resource's current state.

    Return 422, not 400: the request is well-formed, but the **state** does not
    allow the operation. A role missing from the matrix, an attempt to change a
    deactivated user's role, and an organization left without an administrator
    are all this type of problem.
    """

    code = "invalid_operation"
    http_status = 422
    message = "The operation is not valid in the current state"


class UnknownRoleError(InvalidOperationError):
    """The submitted role does not exist in the catalog (SP-06 in HU-03).

    Do not create the user: validate the role **before** creating anything.
    """

    code = "unknown_role"
    message = "The role does not exist in the catalog"

    def __init__(self, message: str | None = None, role_key: str | None = None) -> None:
        if message is None and role_key is not None:
            message = f"The role '{role_key}' does not exist in the catalog"
        super().__init__(message)
        self.role_key = role_key


class LastAdministratorError(InvalidOperationError):
    """The organization would have no active administrator left (SP-09).

    Return 422: the request is valid, but it would leave the organization
    without anyone to administer it.
    """

    code = "last_administrator"
    message = "The organization cannot be left without an active administrator"


class OwnRoleChangeError(InvalidOperationError):
    """An administrator cannot remove their own permissions (SP-10).

    The use case checks the permission, and the new role must include **all**
    permissions in the current role; otherwise, it would reduce the actor's
    permissions.
    """

    code = "self_role_change"
    message = "An administrator cannot change their own role to one with fewer permissions"


class DeactivatedUserError(InvalidOperationError):
    """A deactivated user cannot be edited without reactivating them (SP-12)."""

    code = "user_deactivated"
    message = "The user is deactivated: reactivate them before changing their role"


class DuplicateEmailError(ConflictError):
    """The email address is already in use (SP-02, SP-03, and SP-14 in HU-03).

    Use the **same message** in all three cases: saying that the email belongs
    to another organization would confirm the address exists and expose the
    user directory (SP-03).
    """

    code = "duplicate_email"
    http_status = 409
    message = "A user with that email already exists"


class NotificationFailedError(DomainError):
    """The email provider failed (SP-08 in HU-03).

    This is a 500, not a business error: the account **was** created, but
    sending the email failed. The message explains this so an administrator can
    resend the credential.
    """

    code = "notification_failed"
    http_status = 500
    message = (
        "The user account was created, but the credential email could not be "
        "sent. Resend the credential to the user."
    )


class InvalidConfigurationError(InvalidOperationError):
    """The engine configuration is not valid.

    Return 422: the request is well-formed, but its **values** do not describe a
    valid configuration. All engine-configuration errors inherit from this so
    clients can distinguish them by code rather than message text (HU-04,
    SP-02, and SP-04 through SP-06).
    """

    code = "invalid_configuration"
    message = "The engine configuration is not valid"


class UnknownModelError(InvalidConfigurationError):
    """The model is not in the current catalog (SP-02 and SP-08).

    Nothing is saved: validate the model **before** writing, against a closed
    list. A model removed from the catalog is also rejected on save, but an
    existing saved configuration remains readable (SP-08).
    """

    code = "unknown_model"
    message = "The model does not exist in the catalog"

    def __init__(self, message: str | None = None, model_key: str | None = None) -> None:
        if message is None and model_key is not None:
            message = f"The model '{model_key}' does not exist in the catalog"
        super().__init__(message)
        self.model_key = model_key


class InvalidExecutionModeError(InvalidConfigurationError):
    """The execution mode is not supported in version 1 (CA-11, CE-08).

    In version 1, the engine runs in the browser; there is no model server
    (ADR-06, ADR-19). A server-side Python mode is not available and is
    therefore rejected.
    """

    code = "invalid_execution_mode"
    message = "The execution mode is not valid"

    def __init__(self, message: str | None = None, execution_mode: str | None = None) -> None:
        if message is None and execution_mode is not None:
            message = f"The execution mode '{execution_mode}' does not exist in this version"
        super().__init__(message)
        self.execution_mode = execution_mode


class TemperatureOutOfRangeError(InvalidConfigurationError):
    """The temperature is outside the permitted range (SP-04)."""

    code = "temperature_out_of_range"
    message = "The temperature is out of range"


class InvalidContextWindowError(InvalidConfigurationError):
    """The context window is not compatible with the model (SP-06, EC-02).

    The context window **belongs to the model**: a 4K model cannot be given a
    200,000-token context window.
    """

    code = "invalid_context_window"
    message = "The context window is not compatible with the model"


class InvalidOverlapError(InvalidConfigurationError):
    """The overlap prevents the document from being split (SP-05, CE-07).

    Overlap must be smaller than the derived block size; otherwise, the
    chunker cannot advance and chunking fails at runtime.
    """

    code = "invalid_overlap"
    message = "The overlap is not valid for the derived block size"


class InvalidAnalysisError(InvalidOperationError):
    """The analysis result does not meet the contract.

    Return 422, not 400: the request is well-formed, but **its contents** are
    not a valid analysis. Reject the entire result; do not persist partial
    blocks (HU-07, CA-04, CA-05, and SP-06 through SP-13).
    """

    code = "invalid_analysis"
    message = "The analysis result does not meet the contract"


class InvalidAnalysisSchemaError(InvalidAnalysisError):
    """A block or risk does not match the template schema (CA-04).

    This covers EC-08: a field not defined by the template is not silently
    accepted.
    """

    code = "invalid_analysis_schema"
    message = "The result does not meet the active template schema"


class InvalidAnalysisBlocksError(InvalidAnalysisError):
    """The blocks do not match the expected chunking (SP-06 and SP-07).

    Blocks are extra, missing, or have page ranges that do not match the
    domain's chunking function.
    """

    code = "invalid_analysis_chunks"
    message = "The blocks do not match the expected chunking"


class InvalidAnalysisRiskError(InvalidAnalysisError):
    """The risk does not match the contract envelope (CA-13, SP-11 through SP-13)."""

    code = "invalid_analysis_risk"
    message = "The risk does not meet the result contract"


class InactiveTemplateError(InvalidAnalysisError):
    """The result's template is not the organization's active template.

    SP-08 and CE-05: the client does not choose an arbitrary template. The
    template is either not active or is a version that is no longer active.
    """

    code = "template_inactive"
    message = "The template is not the active one of the organization"


class ActiveTemplateNotFoundError(NotFoundError):
    """The organization has no active template.

    Return 404, not 422: the missing resource is the template, and there is no
    template to return (HU-07, 7.3).
    """

    code = "active_template_not_found"
    message = "The organization has no active template"


class TemplateWithoutActiveVersionError(InvalidOperationError):
    """The template exists, but none of its versions is active (SP-11).

    Return 422, not 404: the resource **does** exist; it simply cannot be used.
    The message says that an active version is missing so the caller knows to
    activate a version rather than assume the template was deleted (CA-08,
    EC-06).

    An organization template **takes precedence** over the system template. If
    the organization has a template but none of its versions is active, analysis
    fails with this error and does **not** silently fall back to the system
    template.
    """

    code = "template_without_active_version"
    message = "The template has no active version"


class DuplicateTemplateError(ConflictError):
    """A template with that name already exists in the organization (SP-09).

    A template is identified by the pair **(organization, name)**: two templates
    in the same organization cannot have the same name. The system template is
    excluded because it belongs to another organization (EC-02).
    """

    code = "duplicate_template"
    message = "A template with that name already exists in the organization"

    def __init__(self, template_name: str | None = None) -> None:
        if template_name is not None:
            self.message = f"A template named '{template_name}' already exists in the organization"
        super().__init__(self.message)


class InvalidTemplateSchemaError(InvalidOperationError):
    """The template schema is outside the engine's supported subset (SP-03).

    Return 422: the request is well-formed, but the schema **does not describe
    something the engine can use**. A schema containing `oneOf` is not a later
    runtime failure; it is a template that cannot be saved.

    The message **names the unsupported construct** and its location (for
    example, "construct `oneOf` is not supported at `properties.amount`"). A
    422 that only says "invalid" does not explain what to fix. The detail is
    stored in `detail`, which the global handler reads.
    """

    code = "invalid_template_schema"
    message = "The template schema is not valid"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class InvalidTemplateInstructionError(InvalidOperationError):
    """The template instruction is too long (SP-05).

    Return 422: the request is well-formed, but the value does not describe a
    valid instruction. The instruction is included in every prompt, so its
    length limit is a hard constraint, not a preference.
    """

    code = "invalid_template_instruction"
    message = "The template instruction is too long"

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail)
        self.detail = detail or self.message


class InsufficientContextWindowError(InvalidConfigurationError):
    """The context window does not allow even one page per block (EC-05).

    This is a **configuration** error, not a document error: with a context
    window that is too small, the chunker cannot advance and analysis cannot
    start (CE-05 in HU-07).
    """

    code = "insufficient_context_window"
    message = "The context window does not allow even one page per block"


class ServiceUnavailableError(DomainError):
    """The service cannot handle requests at this time.

    The availability check raises this when the database does not respond or
    the schema has not been applied yet. Return 503, not 500, because **the
    process itself has not failed**; `/health` still returns 200.
    """

    code = "service_unavailable"
    http_status = 503
    message = "The service is not available"


class UnexpectedError(DomainError):
    """A failure without specific business semantics.

    Use this when no more precise domain error applies. Preserve the original
    message in `detail` so debugging information is not lost.
    """

    code = "unexpected_error"
    http_status = 500
    message = "Unexpected error"

    def __init__(self, message: str | None = None, detail: str | None = None) -> None:
        super().__init__(message)
        self.detail = detail


class SessionNotRevocableError(DomainError):
    """The session being revoked does not belong to the authenticated user."""

    code = "session_not_revocable"
    http_status = 403
    message = "The session does not belong to the authenticated user"


class DocumentNotArchivedError(ConflictError):
    """The document's file is missing from private storage (SP-01).

    Reanalysis requires the file in the bucket because the browser reads the
    PDF again. Return 409 because the document's current state conflicts with
    the operation.

    The message explains what to do (upload the file again), because the user
    cannot resolve this using only the error code.
    """

    code = "document_not_archived"
    http_status = 409
    message = "The document is not archived: the file has to be uploaded again to re-analyze it"


class UnchangedTemplateError(ConflictError):
    """The active template is unchanged from the previous analysis (SP-02).

    If the template has not changed, there is nothing to update; reanalysis
    would repeat the same analysis as the same job. Return 409.
    """

    code = "template_unchanged"
    http_status = 409
    message = "The template did not change since the previous analysis: there is nothing to update"


class DocumentInProgressError(ConflictError):
    """The document is currently being analyzed (SP-03).

    Do not reanalyze a document with an active job; that could read a partial
    result. Return 409.
    """

    code = "document_in_progress"
    http_status = 409
    message = "The document is being analyzed: it cannot be re-analyzed right now"


class CrossDocumentComparisonError(InvalidOperationError):
    """An attempt was made to compare risks from two different documents (CA-13).

    A risk `key` is **opaque**: the pipeline generates it, and it only has
    meaning within the analysis that produced it. Matching keys across
    analyses of different documents would compare unrelated items. Return 422:
    the request is valid, but the comparison is not meaningful.
    """

    code = "cross_document_comparison"
    http_status = 422
    message = "The analysis of two different documents cannot be compared"
