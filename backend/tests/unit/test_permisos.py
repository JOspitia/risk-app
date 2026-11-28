"""Pruebas del conjunto de permisos efectivos y de su comprobacion.

El permiso se comprueba **en el caso de uso** (`SKILL.md` 9.1) y la
comprobacion produce `ProhibidoError`: 403 con el codigo `prohibido`.

Tres reglas:

1. **Deny by default**: un permiso que no esta en el conjunto no esta
   concedido (CA-02). No hay ninguna rama que conceda por ausencia.
2. Un permiso que **no existe en el catalogo** se deniega igual que uno que
   existe pero no esta concedido (SP-09).
3. Un usuario **sin organizacion** no tiene permisos de organizacion, y el
   mensaje lo dice (SP-02).
"""

from __future__ import annotations

from uuid import UUID

import pytest

from app.application.audit.contexto import AuditContext
from app.domain.errors import ProhibidoError
from app.domain.services.permisos import Permisos

pytestmark = pytest.mark.unit

USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")


class TestPermisos:
    """El conjunto, y lo que pasa cuando el permiso no esta."""

    def test_el_permiso_ausente_se_deniega(self) -> None:
        """CA-02 y SP-01: sin permiso, `ProhibidoError` (403)."""
        permisos = Permisos({"documentos.ver"})

        # El que esta concedido, pasa.
        permisos.exige("documentos.ver")

        # El que no esta, se deniega.
        with pytest.raises(ProhibidoError) as excepcion:
            permisos.exige("usuarios.gestionar")

        assert excepcion.value.status_http == 403
        assert excepcion.value.codigo == "prohibido"

    def test_un_permiso_inexistente_no_se_concede(self) -> None:
        """SP-09: un permiso que no existe en el catalogo se deniega.

        Nunca se concede por ausencia: da igual que la clave no exista en el
        catalogo o que exista y no este en la matriz.
        """
        permisos = Permisos({"documentos.ver"})

        with pytest.raises(ProhibidoError):
            permisos.exige("inventado.permitido")

        assert permisos.permite("inventado.permitido") is False


class TestContexto:
    """La comprobacion, con el contexto de la peticion."""

    def test_sin_organizacion_el_mensaje_dice_que_no_hay_organizacion(self) -> None:
        """SP-02: sin organizacion, 403 con el motivo.

        Un "falta el permiso" no explicaria nada: el problema es que el
        usuario no pertenece a ninguna organizacion.
        """
        contexto = AuditContext(usuario_id=USUARIO_ID, permisos=Permisos({"documentos.ver"}))

        with pytest.raises(ProhibidoError) as excepcion:
            contexto.exige("documentos.ver")

        assert excepcion.value.status_http == 403
        assert "organizacion" in str(excepcion.value)
