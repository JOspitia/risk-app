"""Use case for creating an organization user.

This is the use case for `POST /api/v1/users`. Its defining rule is the
**operation order**, which prevents orphaned accounts (HU-03 SP-08):

1. **Check permission first**: without `users.manage`, return 403 and create
   nothing (CA-06, SP-01).
2. **The actor determines the organization**: the organization in the body is
   checked, not trusted (SP-07, CE-02).
3. **Validate the role against the matrix before creating anything**: an
   unknown role returns 422 and the user is **not** created (SP-06).
4. **Generate the temporary password with `secrets`**: the system chooses it,
   never the administrator (CA-03).
5. **Create the account in Supabase Auth**; if the email is already in use,
   return 409 without creating anything (CA-07, SP-02, SP-03, SP-14).
6. **Register the profile and membership** with the actor's credential: RLS
   authorizes the write, after the permission check.
7. **Send the email**. If delivery fails, the account **remains created** and
   the response explains that the administrator must resend the credential
   (SP-08, CA-14).

**The password never leaves the server.** It is discarded after the email is
sent and is not included in the response (CA-02).
"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.user import CrearUsuarioCommand, UsuarioDTO, usuario_a_dto
from app.application.use_cases.user_administration import (
    PERMISO_GESTIONAR_USUARIOS,
    organizacion_del_actor,
)
from app.domain.entities.audit import AuditEvent
from app.domain.entities.profile import Profile
from app.domain.errors import (
    ForbiddenError,
    NotificationFailedError,
    UnknownRoleError,
)
from app.domain.ports.audit import AuditRepository
from app.domain.ports.memberships import MembresiaRepository
from app.domain.ports.notifier import NotificadorCorreo
from app.domain.ports.profiles import PerfilRepository
from app.domain.ports.role_catalog import CatalogoRolesRepository
from app.domain.ports.user_administration import UserAdministrator
from app.domain.services.credentials import generate_temporary_password
from app.domain.services.users import compose_full_name, normalize_email

ACCION_USUARIO_CREADO = "user.created"


@dataclass(frozen=True)
class CrearUsuario:
    """Create the account, profile, membership, and send the credential."""

    profiles: PerfilRepository
    memberships: MembresiaRepository
    catalogo: CatalogoRolesRepository
    administrador: UserAdministrator
    notificador: NotificadorCorreo
    audit: AuditRepository

    async def execute(self, cmd: CrearUsuarioCommand, ctx: AuditContext) -> UsuarioDTO:
        """The created user.

        403 if permission is missing, 422 if the role does not exist, 409 if
        the email is already in use, and 500 if the email could not be sent
        (the account remains created).
        """
        ctx.require(PERMISO_GESTIONAR_USUARIOS)
        organization_id = organizacion_del_actor(ctx)

        # 1. The actor determines the organization, not the request body.
        if cmd.organization_id != organization_id:
            raise ForbiddenError(
                "Users can only be created in the administrator's organization",
            )

        # 2. The role must exist in the matrix. Check it **before** creating
        #    anything: an unknown role must not leave a partially created account (SP-06).
        role = await self.catalogo.get(cmd.role)
        if role is None:
            raise UnknownRoleError(role_key=cmd.role)

        email = normalize_email(cmd.email)

        # 3. The system generates the one-time credential (CA-03).
        temporary_password = generate_temporary_password()

        # 4. Create the identity-provider account. If the email is already in
        #    use, the adapter raises `DuplicateEmailError` (409).
        user_id = await self.administrador.create_account(email, temporary_password)

        # 5. Create the profile and membership. If this fails, delete the
        #    account: an account without a profile cannot do anything, and
        #    leaving it behind would create an orphan account.
        profile = Profile(
            id=user_id,
            first_names=cmd.first_names,
            last_name=cmd.last_name,
            second_last_name=cmd.second_last_name,
            display_name=compose_full_name(
                cmd.first_names,
                cmd.last_name,
                cmd.second_last_name,
            ),
            email=email,
            role=role.key,
            organization_id=organization_id,
            must_change_password=True,
            active=True,
        )
        try:
            await self.profiles.record(profile)
            await self.memberships.record(organization_id, user_id, role.key)
        except Exception:
            await self._discard_account(user_id)
            raise

        # 6. Generate the link the user uses to confirm their password.
        link = await self.administrador.generate_confirmation_link(email)

        # 7. Send the email. If this fails, the account **remains created** (SP-08).
        try:
            await self.notificador.send_temporary_credential(
                email,
                temporary_password,
                link,
            )
        except Exception as exc:
            await self._record_user_creation(profile, role.key, ctx)
            raise NotificationFailedError() from exc

        await self._record_user_creation(profile, role.key, ctx)

        return usuario_a_dto(profile, None)

    async def _discard_account(self, user_id: UUID) -> None:
        """Delete the account created without a profile.

        A cleanup failure must not hide the original error, so it is
        suppressed and the original error continues to propagate.
        """
        with suppress(Exception):
            await self.administrador.delete_account(user_id)

    async def _record_user_creation(self, profile: Profile, role: str, ctx: AuditContext) -> None:
        """Record the user creation in the audit log with the actor and affected user.

        The audit entry records **who** created **whom**: the actor is stored
        in `usuario_id` and the affected user in `entidad_id` (CA-13).
        """
        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action=ctx.action or ACCION_USUARIO_CREADO,
                entity="user",
                user_id=ctx.user_id,
                entidad_id=profile.id,
                organization_id=ctx.organization_id,
                details={"email": profile.email, "role": role},
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
