"""Authentication router.

**There is no login endpoint.** The backend does not issue tokens; the browser
uses Supabase SDK's `signInWithPassword`. `POST /api/v1/auth/login` does not
exist, and adding it to a router would be an error (`SKILL.md` 5.2).

Available endpoints:

- `GET /api/v1/auth/me`: the authenticated user's profile.
- `POST /api/v1/auth/logout`: revoke the authenticated user's session.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.adapters.http.deps import (
    confirm_password_change_use_case,
    get_active_organization_name_use_case,
    password_change_context,
    require_authenticated,
    require_profile,
    sign_out_context,
    sign_out_use_case,
)
from app.adapters.http.responses import ApiResponse
from app.adapters.http.schemas.auth import (
    PasswordChangeConfirmationResource,
    SessionProfileResource,
    SessionSignOutResource,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.change_password import ConfirmPasswordChange
from app.application.use_cases.get_active_organization_name import GetActiveOrganizationName
from app.application.use_cases.sign_out import SignOut
from app.domain.entities.credential import SessionCredential

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.get("/me", response_model=ApiResponse[SessionProfileResource])
async def get_current_profile(
    profile: ProfileDTO = Depends(require_profile),
    organization_name: GetActiveOrganizationName = Depends(get_active_organization_name_use_case),
) -> ApiResponse[SessionProfileResource]:
    """Return the authenticated user's profile.

    Return 200 with the profile in the response envelope. Return 401 when no
    valid credential is present and 403 with code `profile_not_found` when the
    user is authenticated but has no profile.
    """
    return ApiResponse.ok(
        data=SessionProfileResource.from_profile(profile, await organization_name.execute(profile)),
        message="Profile retrieved",
    )


@router.post("/logout", response_model=ApiResponse[SessionSignOutResource])
async def sign_out(
    credential: SessionCredential = Depends(require_authenticated),
    ctx: AuditContext = Depends(sign_out_context),
    use_case: SignOut = Depends(sign_out_use_case),
) -> ApiResponse[SessionSignOutResource]:
    """Sign out the authenticated user.

    Revoke the token's `session_id` so the token stops working immediately,
    without waiting for its natural expiration (ADR-31). No request body is
    needed; the revoked session is the one identified by the token.
    """
    result = await use_case.execute(credential, ctx)
    return ApiResponse.ok(
        data=SessionSignOutResource.from_model(result),
        message="Session closed",
    )


@router.post("/change-password", response_model=ApiResponse[PasswordChangeConfirmationResource])
async def confirm_password_change(
    profile: ProfileDTO = Depends(require_profile),
    credential: SessionCredential = Depends(require_authenticated),
    ctx: AuditContext = Depends(password_change_context),
    use_case: ConfirmPasswordChange = Depends(confirm_password_change_use_case),
) -> ApiResponse[PasswordChangeConfirmationResource]:
    """Confirm the authenticated user's password change.

    **This does not change the password.** Supabase Auth owns the credential
    (ADR-05): the frontend changes it with `supabase.auth.updateUser` and then
    calls this route to confirm. The backend never sees, verifies, or stores the
    password.

    This clears `profiles.must_change_password` for the user and records the
    event in the audit log. Without clearing the flag, the user would be asked
    to change the credential at every sign-in, even after changing it.

    No request body is needed; the updated row is identified by the token.
    """
    result = await use_case.execute(credential, ctx)
    return ApiResponse.ok(
        data=PasswordChangeConfirmationResource.from_model(result),
        message="Credentials confirmed",
    )
