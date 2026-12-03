"""Tests for the user administration use cases.

These tests cover the use case **rules**, not SQL:

1. The permission is checked **in the use case** and **before** any query:
   without `users.manage`, the response is 403 and nothing is created
   (CA-06, SP-01).
2. A role missing from the matrix returns 422 and **the user is not created**
   (SP-06).
3. If the email provider fails, the account **remains created** and the response
   reports the failure (SP-08, CA-14).
4. A deactivated user cannot be edited without reactivation (SP-12), an
   administrator cannot revoke their own permissions (SP-10), and the
   organization cannot be left without an active administrator (SP-09).
5. A user from **another** organization receives 403, not 404: the account
   exists, but does not belong to this team (SP-11, CA-09).

The **full name** and **canonical email** rules live in the domain; actual SQL
is tested against local Supabase in `tests/integration/test_user_administration.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.application.audit.context import AuditContext
from app.application.dto.user import (
    CrearUsuarioCommand,
    ModificarUsuarioCommand,
)
from app.application.use_cases.create_user import CrearUsuario
from app.application.use_cases.update_user import ModificarUsuario
from app.domain.entities.audit import EventoAuditoria
from app.domain.entities.profile import Membership, Profile
from app.domain.entities.role import Role
from app.domain.errors import (
    DeactivatedUserError,
    ForbiddenError,
    LastAdministratorError,
    NotificationFailedError,
    OwnRoleChangeError,
    UnknownRoleError,
)
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

USUARIO_ADMIN = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
USUARIO_ANALISTA = UUID("5c1b2a30-11bb-4c44-9a11-0f1e2d3c4b5a")
USUARIO_EXTERNO = UUID("7e2c3b41-22cc-4d55-8b22-1a2b3c4d5e6f")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")

PERMISOS_ADMIN = ("users.manage", "documents.view", "documents.analyze")
PERMISOS_ANALISTA = ("documents.view", "documents.analyze")

CATALOGO = (
    Role(
        key="admin",
        name="Administrator",
        description=None,
        is_system=True,
        permissions=PERMISOS_ADMIN,
    ),
    Role(
        key="analyst",
        name="Analyst",
        description=None,
        is_system=True,
        permissions=PERMISOS_ANALISTA,
    ),
)


def _perfil(
    user_id: UUID = USUARIO_ANALISTA,
    role: str = "analyst",
    active: bool = True,
) -> Profile:
    return Profile(
        id=user_id,
        first_names="Ana",
        last_name="Test",
        second_last_name=None,
        display_name="Ana Restrepo",
        email=f"{user_id.hex[:6]}@example.co",
        role=role,
        organization_id=ORGANIZACION_ID,
        must_change_password=False,
        active=active,
    )


class PerfilesEnMemoria:
    """In-memory profile port."""

    def __init__(self, profiles: Sequence[Profile] = ()) -> None:
        self.profiles: dict[UUID, Profile] = {profile.id: profile for profile in profiles}

    async def get(self, user_id: UUID) -> Profile | None:
        return self.profiles.get(user_id)

    async def membresia_actual(self, user_id: UUID) -> Membership | None:
        return None

    async def confirmar_cambio_de_contrasena(self, user_id: UUID) -> None:
        return None

    async def list(self, usuario_ids: Sequence[UUID]) -> Sequence[Profile]:
        return [
            self.profiles[user_id] for user_id in usuario_ids if user_id in self.profiles
        ]

    async def register(self, profile: Profile) -> None:
        self.profiles[profile.id] = profile

    async def cambiar_rol(self, user_id: UUID, role: str) -> None:
        self.profiles[user_id] = replace(self.profiles[user_id], role=role)

    async def cambiar_estado(self, user_id: UUID, active: bool) -> None:
        self.profiles[user_id] = replace(self.profiles[user_id], active=active)

    async def marcar_debe_cambiar_contrasena(self, user_id: UUID) -> None:
        return None


class MembresiasEnMemoria:
    """In-memory membership port."""

    def __init__(self, memberships: Sequence[Membership] = ()) -> None:
        self.memberships: list[Membership] = list(memberships)

    async def register(self, organization_id: UUID, user_id: UUID, role: str) -> None:
        self.memberships.append(
            Membership(organization_id=organization_id, user_id=user_id, role=role),
        )

    async def cambiar_rol(
        self,
        organization_id: UUID,
        user_id: UUID,
        role: str,
    ) -> None:
        for indice, membership in enumerate(self.memberships):
            if membership.organization_id == organization_id and membership.user_id == user_id:
                self.memberships[indice] = Membership(
                    organization_id=organization_id,
                    user_id=user_id,
                    role=role,
                )

    async def find(
        self,
        organization_id: UUID,
        user_id: UUID,
    ) -> Membership | None:
        for membership in self.memberships:
            if membership.organization_id == organization_id and membership.user_id == user_id:
                return membership
        return None

    async def list(self, organization_id: UUID) -> Sequence[Membership]:
        return [
            membership
            for membership in self.memberships
            if membership.organization_id == organization_id
        ]


class CatalogoEnMemoria:
    """In-memory role catalog port."""

    def __init__(self, roles: Sequence[Role] = CATALOGO) -> None:
        self.roles: dict[str, Role] = {role.key: role for role in roles}

    async def list(self) -> Sequence[Role]:
        return list(self.roles.values())

    async def get(self, clave: str) -> Role | None:
        return self.roles.get(clave)


class InMemoryUserAdministrator:
    """In-memory provisioning port. Records calls."""

    def __init__(self, existentes: Sequence[UUID] = ()) -> None:
        self.llamadas: list[str] = []
        self.creados: list[tuple[str, str]] = []
        self.existentes: set[UUID] = set(existentes)

    async def create_account(self, email: str, contrasena_temporal: str) -> UUID:
        self.llamadas.append("crear")
        self.creados.append((email, contrasena_temporal))
        return USUARIO_ANALISTA

    async def account_exists(self, user_id: UUID) -> bool:
        self.llamadas.append("existe")
        return user_id in self.existentes

    async def generate_confirmation_link(self, email: str) -> str:
        self.llamadas.append("enlace")
        return f"https://ejemplo.co/confirmar?correo={email}"

    async def set_password(self, user_id: UUID, password: str) -> None:
        self.llamadas.append("establecer_contrasena")

    async def deactivate_account(self, user_id: UUID) -> None:
        self.llamadas.append("desactivar")

    async def reactivate_account(self, user_id: UUID) -> None:
        self.llamadas.append("reactivar")

    async def delete_account(self, user_id: UUID) -> None:
        self.llamadas.append("eliminar")


class NotificadorEnMemoria:
    """In-memory email port. It can fail like the real provider."""

    def __init__(self, falla: bool = False) -> None:
        self.falla = falla
        self.enviados: list[tuple[str, str, str]] = []

    async def send_temporary_credential(
        self,
        email: str,
        contrasena_temporal: str,
        enlace_confirmacion: str,
    ) -> None:
        if self.falla:
            raise RuntimeError("The email provider is unavailable")
        self.enviados.append((email, contrasena_temporal, enlace_confirmacion))


class AuditoriaEnMemoria:
    """In-memory audit log port."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def register(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _contexto(con_permiso: bool = True, user_id: UUID = USUARIO_ADMIN) -> AuditContext:
    """The actor's context."""
    return AuditContext(
        user_id=user_id,
        name="Ana Prueba",
        organization_id=ORGANIZACION_ID,
        permissions=Permissions({"users.manage"}) if con_permiso else Permissions(),
    )


def _alta(role: str = "analyst") -> CrearUsuarioCommand:
    return CrearUsuarioCommand(
        nombres="Luis",
        apellido_1="Ramirez",
        apellido_2="Osorio",
        email="Luis@Ejemplo.co",
        role=role,
        organization_id=ORGANIZACION_ID,
    )


class TestPermission:
    """CA-06 and SP-01: nothing is created without `users.manage`."""

    async def test_user_is_not_created_without_permission(self) -> None:
        administrador = InMemoryUserAdministrator()
        caso = CrearUsuario(
            profiles=PerfilesEnMemoria(),
            memberships=MembresiasEnMemoria(),
            catalog=CatalogoEnMemoria(),
            administrador=administrador,
            notificador=NotificadorEnMemoria(),
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(ForbiddenError) as excepcion:
            await caso.execute(_alta(), _contexto(con_permiso=False))

        assert excepcion.value.http_status == 403
        assert excepcion.value.code == "forbidden"
        assert administrador.llamadas == []


class TestUnknownRole:
    """SP-06: an unknown role returns 422 and the user is not created."""

    async def test_unknown_role_does_not_create_user(self) -> None:
        administrador = InMemoryUserAdministrator()
        caso = CrearUsuario(
            profiles=PerfilesEnMemoria(),
            memberships=MembresiasEnMemoria(),
            catalog=CatalogoEnMemoria(),
            administrador=administrador,
            notificador=NotificadorEnMemoria(),
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(UnknownRoleError) as excepcion:
            await caso.execute(_alta(role="superadmin"), _contexto())

        assert excepcion.value.http_status == 422
        assert excepcion.value.code == "unknown_role"
        assert administrador.llamadas == []


class TestEmailFailure:
    """SP-08 and CA-14: the account remains created and the response reports it."""

    async def test_email_failure_leaves_account_created(self) -> None:
        administrador = InMemoryUserAdministrator()
        audit = AuditoriaEnMemoria()
        caso = CrearUsuario(
            profiles=PerfilesEnMemoria(),
            memberships=MembresiasEnMemoria(),
            catalog=CatalogoEnMemoria(),
            administrador=administrador,
            notificador=NotificadorEnMemoria(falla=True),
            audit=audit,
        )

        with pytest.raises(NotificationFailedError) as excepcion:
            await caso.execute(_alta(), _contexto())

        assert excepcion.value.http_status == 500
        assert excepcion.value.code == "notification_failed"
        # The account was created and is **not deleted**: resend the credential.
        assert len(administrador.creados) == 1
        assert "eliminar" not in administrador.llamadas
        assert "resend" in str(excepcion.value).lower()
        # The creation is also recorded in the audit log: it happened.
        assert [evento.action for evento in audit.eventos] == ["user.created"]


class TestLastAdministrator:
    """SP-09 and CA-10: the organization cannot be left without an administrator."""

    async def test_last_administrator_cannot_be_deactivated(self) -> None:
        profiles = PerfilesEnMemoria([_perfil(USUARIO_ADMIN, role="admin")])
        memberships = MembresiasEnMemoria(
            [Membership(organization_id=ORGANIZACION_ID, user_id=USUARIO_ADMIN, role="admin")],
        )
        administrador = InMemoryUserAdministrator()
        caso = ModificarUsuario(
            profiles=profiles,
            memberships=memberships,
            catalog=CatalogoEnMemoria(),
            administrador=administrador,
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(LastAdministratorError) as excepcion:
            await caso.execute(
                ModificarUsuarioCommand(user_id=USUARIO_ADMIN, active=False),
                _contexto(),
            )

        assert excepcion.value.http_status == 422
        assert excepcion.value.code == "last_administrator"
        assert "desactivar" not in administrador.llamadas


class TestSelfRoleChange:
    """SP-10: an administrator cannot revoke their own permissions."""

    async def test_cannot_assign_self_a_role_with_fewer_permissions(self) -> None:
        profiles = PerfilesEnMemoria([_perfil(USUARIO_ADMIN, role="admin")])
        memberships = MembresiasEnMemoria(
            [Membership(organization_id=ORGANIZACION_ID, user_id=USUARIO_ADMIN, role="admin")],
        )
        caso = ModificarUsuario(
            profiles=profiles,
            memberships=memberships,
            catalog=CatalogoEnMemoria(),
            administrador=InMemoryUserAdministrator(),
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(OwnRoleChangeError) as excepcion:
            await caso.execute(
                ModificarUsuarioCommand(user_id=USUARIO_ADMIN, role="analyst"),
                _contexto(),
            )

        assert excepcion.value.http_status == 422
        assert excepcion.value.code == "self_role_change"


class TestDeactivatedUser:
    """SP-12: a deactivated user cannot be edited without reactivation."""

    async def test_deactivated_users_role_is_not_changed(self) -> None:
        profiles = PerfilesEnMemoria([_perfil(USUARIO_ANALISTA, active=False)])
        memberships = MembresiasEnMemoria(
            [
                Membership(
                    organization_id=ORGANIZACION_ID,
                    user_id=USUARIO_ANALISTA,
                    role="analyst",
                ),
            ],
        )
        caso = ModificarUsuario(
            profiles=profiles,
            memberships=memberships,
            catalog=CatalogoEnMemoria(),
            administrador=InMemoryUserAdministrator(),
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(DeactivatedUserError) as excepcion:
            await caso.execute(
                ModificarUsuarioCommand(user_id=USUARIO_ANALISTA, role="admin"),
                _contexto(),
            )

        assert excepcion.value.http_status == 422
        assert excepcion.value.code == "user_deactivated"


class TestOrganizationIsolation:
    """SP-11 and CA-09: a user from another organization receives 403."""

    async def test_user_from_another_organization_gets_403(self) -> None:
        administrador = InMemoryUserAdministrator(existentes=[USUARIO_EXTERNO])
        caso = ModificarUsuario(
            profiles=PerfilesEnMemoria(),
            memberships=MembresiasEnMemoria(),
            catalog=CatalogoEnMemoria(),
            administrador=administrador,
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(ForbiddenError) as excepcion:
            await caso.execute(
                ModificarUsuarioCommand(user_id=USUARIO_EXTERNO, role="analyst"),
                _contexto(),
            )

        assert excepcion.value.http_status == 403
        assert excepcion.value.code == "forbidden"


class TestRequestValidation:
    """SP-04 and SP-05: the request is validated before anything is changed."""

    def test_missing_required_field_returns_422(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        response = cliente.post(
            "/api/v1/users",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
            json={
                "last_name": "Ramirez",
                "email": "luis@ejemplo.co",
                "role": "analyst",
                "organization_id": str(ORGANIZACION_ID),
            },
        )

        assert response.status_code == 422
        assert response.json()["errors"][0]["codigo"] == "request_validation_error"

    def test_invalid_email_format_returns_422(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        response = cliente.post(
            "/api/v1/users",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
            json={
                "first_name": "Luis",
                "last_name": "Ramirez",
                "email": "esto-no-es-un-correo",
                "role": "analyst",
                "organization_id": str(ORGANIZACION_ID),
            },
        )

        assert response.status_code == 422
        assert response.json()["errors"][0]["codigo"] == "request_validation_error"


class TestTemporaryPassword:
    """CA-03: the system generates the password with `secrets`."""

    def test_temporary_password_uses_cryptographic_randomness(self) -> None:
        from app.domain.services import credentials

        first = credentials.generate_temporary_password()
        second = credentials.generate_temporary_password()

        assert len(first) == 20
        assert first != second
        # The generator is cryptographic: `secrets`, not `random`.
        source = Path(credentials.__file__).read_text(encoding="utf-8")
        assert "secrets.choice" in source
        assert "import random" not in source


class TestServiceRole:
    """CA-08: the service-role key stays within the administration adapter."""

    async def test_service_role_only_calls_identity_api(self) -> None:
        import httpx

        from app.adapters.supabase.admin import SupabaseUserAdministrator
        from app.config import Config

        peticiones: list[httpx.Request] = []

        def manejar(peticion: httpx.Request) -> httpx.Response:
            peticiones.append(peticion)
            return httpx.Response(200, json={"id": str(USUARIO_ANALISTA)})

        config = Config(
            supabase_url="https://ejemplo.supabase.co",
            supabase_anon_key="pub",
            supabase_service_role_key="llave-de-servicio",
        )
        http = httpx.AsyncClient(transport=httpx.MockTransport(manejar))
        adaptador = SupabaseUserAdministrator(http, config)

        await adaptador.create_account("luis@ejemplo.co", "ClaveTemporal1")

        assert peticiones
        for peticion in peticiones:
            # The service key does not reach business data: the adapter only
            # communicates with the Auth Admin API.
            assert "/rest/v1/" not in str(peticion.url)
            assert peticion.headers["apikey"] == "llave-de-servicio"

    def test_service_role_is_not_named_in_any_other_module(self) -> None:
        import app

        raiz = Path(app.__file__).parent
        con_llave = {
            path
            for path in raiz.rglob("*.py")
            if "supabase_service_role_key" in path.read_text(encoding="utf-8")
        }

        # Exactly three locations: where the variable is declared, where it
        # reports whether it is configured (the health probe does not send it) and
        # is sent (the administration adapter).
        assert con_llave <= {
            raiz / "config.py",
            raiz / "adapters" / "http" / "health.py",
            raiz / "adapters" / "supabase" / "admin.py",
        }
