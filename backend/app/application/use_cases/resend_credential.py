"""Use case for resending an existing user's temporary credential.

This is the use case for `POST /api/v1/usuarios/{usuario_id}/credencial`. It
handles two HU-03 scenarios:

- **SP-08**: the email provider failed and the account was created without
  the user receiving their credential.
- **SP-14**: the email already existed in `auth.users`, so the administrator
  resends the credential instead of creating a duplicate account.

The key rule is that **the previous credential becomes invalid**: generate a
new one, set it on the account, and set the password-change flag again (EC-06).
This makes the one-time credential safe: the emailed value is not stored
anywhere, so resending is the only way to recover access.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from app.application.audit.context import AuditContext
from app.application.dto.user import ReenviarCredencialCommand, UsuarioDTO, usuario_a_dto
from app.application.use_cases.user_administration import (
    PERMISO_GESTIONAR_USUARIOS,
    organizacion_del_actor,
)
from app.domain.entities.audit import AuditEvent
from app.domain.errors import ForbiddenError, NotFoundError, NotificationFailedError
from app.domain.ports.audit import AuditRepository
from app.domain.ports.memberships import MembresiaRepository
from app.domain.ports.notifier import NotificadorCorreo
from app.domain.ports.profiles import PerfilRepository
from app.domain.ports.user_administration import UserAdministrator
from app.domain.services.credentials import generate_temporary_password

ACCION_CREDENCIAL_REENVIADA = "user.credential_resent"


@dataclass(frozen=True)
class ReenviarCredencial:
    """Generate a new credential and send it again."""

    profiles: PerfilRepository
    memberships: MembresiaRepository
    administrador: UserAdministrator
    notificador: NotificadorCorreo
    audit: AuditRepository

    async def execute(
        self,
        cmd: ReenviarCredencialCommand,
        ctx: AuditContext,
    ) -> UsuarioDTO:
        """Return the user with the new credential.

        Return 403 without permission or for a user in another organization;
        return 404 if the user does not exist.
        """
        ctx.require(PERMISO_GESTIONAR_USUARIOS)
        organization_id = organizacion_del_actor(ctx)

        membership = await self.memberships.find(organization_id, cmd.user_id)
        if membership is None:
            if await self.administrador.account_exists(cmd.user_id):
                raise ForbiddenError("The user belongs to another organization")
            raise NotFoundError("The user does not exist in this organization")

        profile = await self.profiles.get(cmd.user_id)
        if profile is None:
            raise NotFoundError("The user does not exist in this organization")

        # The new credential invalidates the previous one (EC-06).
        temporary_password = generate_temporary_password()
        await self.administrador.set_password(cmd.user_id, temporary_password)
        await self.profiles.marcar_debe_cambiar_contrasena(cmd.user_id)

        link = await self.administrador.generate_confirmation_link(profile.email)
        try:
            await self.notificador.send_temporary_credential(
                profile.email,
                temporary_password,
                link,
            )
        except Exception as exc:
            raise NotificationFailedError() from exc

        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action=ctx.action or ACCION_CREDENCIAL_REENVIADA,
                entity="usuario",
                user_id=ctx.user_id,
                entidad_id=cmd.user_id,
                organization_id=ctx.organization_id,
                details={"correo": profile.email},
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )

        return usuario_a_dto(
            replace(profile, must_change_password=True),
            membership,
        )
