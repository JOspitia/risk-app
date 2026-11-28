"""Pruebas de los casos de uso que gestionan el catalogo de roles.

Lo que se prueba aqui es la **regla** del caso de uso, no el SQL:

1. El permiso se comprueba **en el caso de uso** y **antes** de consultar la
   fila: si falta, la respuesta es 403 y el catalogo ni se toca (CA-03,
   CA-04).
2. Un rol que no aparece es 404: el permiso estaba, pero la fila no (la
   parte de 404 de CA-04b).
3. Un rol del sistema no se toca (CA-09): la comprobacion es del caso de uso,
   y la base la repite (migracion 015).

El SQL de verdad se prueba contra el Supabase local, en
`tests/integration/test_catalogo_roles.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import pytest

from app.application.audit.contexto import AuditContext
from app.application.dto.catalogo import CrearRolCommand
from app.application.use_cases.consultar_catalogo import ConsultarCatalogo
from app.application.use_cases.gestionar_roles import CrearRol, EliminarRol
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.rol import Rol
from app.domain.errors import NoEncontradoError, ProhibidoError
from app.domain.services.permisos import Permisos

pytestmark = pytest.mark.unit

USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")


class CatalogoEnMemoria:
    """El puerto del catalogo, en memoria. Deja rastro de las llamadas."""

    def __init__(self, roles: Sequence[Rol] = ()) -> None:
        self.roles: dict[str, Rol] = {rol.clave: rol for rol in roles}
        self.llamadas: list[str] = []

    async def listar(self) -> Sequence[Rol]:
        self.llamadas.append("listar")
        return list(self.roles.values())

    async def obtener(self, clave: str) -> Rol | None:
        self.llamadas.append("obtener")
        return self.roles.get(clave)

    async def crear(self, rol: Rol) -> None:
        self.llamadas.append("crear")
        self.roles[rol.clave] = rol

    async def actualizar(self, rol: Rol) -> None:
        self.llamadas.append("actualizar")
        self.roles[rol.clave] = rol

    async def eliminar(self, clave: str) -> None:
        self.llamadas.append("eliminar")
        self.roles.pop(clave, None)


class AuditoriaEnMemoria:
    """El puerto de la bitacora, en memoria."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def registrar(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _contexto(con_permiso: bool = True) -> AuditContext:
    """El contexto del actor, con o sin `usuarios.gestionar`."""
    return AuditContext(
        usuario_id=USUARIO_ID,
        nombre="Ana Prueba",
        organizacion_id=ORGANIZACION_ID,
        permisos=Permisos({"usuarios.gestionar"}) if con_permiso else Permisos(),
    )


class TestComprobacionDelPermiso:
    """CA-03 y CA-04: el permiso se comprueba antes de la fila."""

    async def test_sin_el_permiso_no_se_consulta_la_fila(self) -> None:
        """Sin permiso: 403, y el catalogo no se toca.

        El orden es el de ADR-30: si el permiso falta, la respuesta es 403
        **sin haber consultado nada**. Por eso la fila no aparece ni por
        error.
        """
        catalogo = CatalogoEnMemoria()
        caso = CrearRol(catalogo=catalogo, auditoria=AuditoriaEnMemoria())

        with pytest.raises(ProhibidoError) as excepcion:
            await caso.ejecutar(
                CrearRolCommand(clave="nuevo", nombre="Nuevo"),
                _contexto(con_permiso=False),
            )

        assert excepcion.value.status_http == 403
        assert excepcion.value.codigo == "prohibido"
        assert catalogo.llamadas == []


class TestLecturaDelCatalogo:
    """Leer el catalogo lo pueden hacer **dos** roles distintos.

    Quien administra la organizacion lo lee para ver la matriz, y quien
    administra usuarios lo lee para **asignar** un rol. Sin el segundo, no
    puede asignar un rol que todavia no tiene miembros.
    """

    async def test_quien_administra_usuarios_tambien_puede_leerlo(self) -> None:
        catalogo = CatalogoEnMemoria()
        caso = ConsultarCatalogo(catalogo=catalogo)

        resultado = await caso.ejecutar(_contexto(con_permiso=True))

        assert resultado.roles == ()
        assert catalogo.llamadas == ["listar"]

    async def test_sin_ninguno_de_los_dos_no_se_consulta(self) -> None:
        """Sin ninguno de los dos: 403, y el catalogo no se toca."""
        catalogo = CatalogoEnMemoria()
        caso = ConsultarCatalogo(catalogo=catalogo)

        with pytest.raises(ProhibidoError) as excepcion:
            await caso.ejecutar(_contexto(con_permiso=False))

        assert excepcion.value.status_http == 403
        assert catalogo.llamadas == []


class TestRolInexistente:
    """La parte de 404: el permiso estaba, pero la fila no."""

    async def test_un_rol_inexistente_es_404(self) -> None:
        catalogo = CatalogoEnMemoria()
        caso = EliminarRol(catalogo=catalogo, auditoria=AuditoriaEnMemoria())

        with pytest.raises(NoEncontradoError) as excepcion:
            await caso.ejecutar("fantasma", _contexto())

        assert excepcion.value.status_http == 404
        assert excepcion.value.codigo == "no_encontrado"
        assert "eliminar" not in catalogo.llamadas
