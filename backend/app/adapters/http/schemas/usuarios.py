"""Recursos y peticiones de la administracion de usuarios.

El Resource es **la frontera de seguridad**: decide que campos salen. La
contrasena temporal **no** esta aqui, y no puede estar: la API responde sin
ella, siempre (CA-02 y CE-08 de la HU-03).

Las peticiones son las de entrada: `extra = "forbid"` es una decision
consciente del proyecto (`SKILL.md` 1.3). Un cliente que manda una clave
desconocida recibe 422 en vez de un 400 silencioso. Por eso un `activo` o un
`debe_cambiar_contrasena` en el alta son 422: esas dos cosas las pone el
sistema, no el cliente (CE-03 y CE-04).
"""

from __future__ import annotations

import re
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.application.dto.usuario import UsuarioDTO

# El patron de un correo: lo bastante estricto para rechazar lo que no es un
# correo, sin exigir la forma canonica de RFC 5322 (que es mas laxa que la
# gente: "Ana@X.com" es un correo valido).
PATRON_CORREO = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

# El tamano maximo de un nombre o un apellido (CE-07: 5000 caracteres es un
# 422 de validacion por longitud).
MAXIMO_TEXTO = 120


class UsuarioResource(BaseModel):
    """Lo que el cliente ve de un usuario de la organizacion.

    No expone `auth.users`, ni el hash de la contrasena, ni la credencial
    temporal, ni la llave de servicio.
    """

    id: UUID = Field(description="Identificador del usuario")
    nombres: str
    apellido_1: str
    apellido_2: str | None = None
    display_name: str | None = None
    correo: str
    rol: str = Field(description="Rol efectivo del usuario en la organizacion")
    organizacion_id: UUID | None = Field(
        default=None,
        description="Organizacion efectiva del usuario. Nula si no pertenece a ninguna.",
    )
    debe_cambiar_contrasena: bool = False
    activo: bool = Field(default=True, description="False = la cuenta esta desactivada")

    @classmethod
    def from_model(cls, usuario: UsuarioDTO) -> UsuarioResource:
        return cls(
            id=usuario.id,
            nombres=usuario.nombres,
            apellido_1=usuario.apellido_1,
            apellido_2=usuario.apellido_2,
            display_name=usuario.display_name,
            correo=usuario.correo,
            rol=usuario.rol,
            organizacion_id=usuario.organizacion_id,
            debe_cambiar_contrasena=usuario.debe_cambiar_contrasena,
            activo=usuario.activo,
        )


class CrearUsuarioRequest(BaseModel):
    """El alta de un usuario de la organizacion."""

    nombres: str = Field(min_length=1, max_length=MAXIMO_TEXTO)
    apellido_1: str = Field(min_length=1, max_length=MAXIMO_TEXTO)
    apellido_2: str | None = Field(default=None, max_length=MAXIMO_TEXTO)
    correo: str = Field(max_length=254)
    rol: str = Field(min_length=1, max_length=60)
    organizacion_id: UUID = Field(
        description="Organizacion del usuario. Tiene que ser la del administrador.",
    )

    model_config = {"extra": "forbid"}

    @field_validator("nombres", "apellido_1", "apellido_2", mode="before")
    @classmethod
    def _recortar(cls, valor: object) -> object:
        """Recorta los espacios sobrantes de los nombres."""
        if isinstance(valor, str):
            return valor.strip()
        return valor

    @field_validator("correo", mode="before")
    @classmethod
    def _correo_canonico(cls, valor: object) -> object:
        """El correo en su forma canonica, y solo si tiene formato valido.

        `Ana@X.com` y `ana@x.com` son la misma persona (EC-01), y los
        espacios sobrantes se recortan (EC-02). Un correo sin formato es un
        422 (SP-05).
        """
        if not isinstance(valor, str):
            return valor
        correo = valor.strip().lower()
        if not re.match(PATRON_CORREO, correo):
            raise ValueError("El correo no tiene un formato valido")
        return correo


class ModificarUsuarioRequest(BaseModel):
    """El cambio de rol, de organizacion o de estado de un usuario.

    Lo que no viene, se queda. `rol` cambia el rol efectivo, `organizacion_id`
    tiene que ser la del administrador (la organizacion la determina el
    actor, no el cuerpo) y `activo` desactiva o reactiva la cuenta.
    """

    rol: str | None = Field(default=None, min_length=1, max_length=60)
    organizacion_id: UUID | None = None
    activo: bool | None = None

    model_config = {"extra": "forbid"}
