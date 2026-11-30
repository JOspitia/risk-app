"""El borrado de documentos respeta permisos y el orden archivo-base (HU-12)."""

from __future__ import annotations

from uuid import UUID

import pytest

from app.application.audit.contexto import AuditContext
from app.application.use_cases.documentos import EliminarDocumento
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.documento import Documento
from app.domain.errors import (
    ErrorInesperado,
    NoEncontradoError,
    ProhibidoError,
    ServicioNoDisponibleError,
)
from app.domain.services.permisos import Permisos

pytestmark = pytest.mark.unit

DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000002")
DUENO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
OTRO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf8")
ORG_ID = UUID("c41a0000-0000-4000-8000-000000000001")
RUTA = f"{ORG_ID}/{DUENO_ID}/{DOCUMENTO_ID}.pdf"


def _documento(ruta: str | None = RUTA) -> Documento:
    return Documento(
        id=DOCUMENTO_ID,
        usuario_id=DUENO_ID,
        organizacion_id=ORG_ID,
        nombre_archivo="informe.pdf",
        hash_sha256="a" * 64,
        total_paginas=1,
        tamano_bytes=10,
        ruta_archivo=ruta,
    )


def _contexto(
    usuario_id: UUID = DUENO_ID,
    permisos: tuple[str, ...] = ("documentos.borrar",),
) -> AuditContext:
    return AuditContext(
        usuario_id=usuario_id,
        nombre="Ana Prueba",
        organizacion_id=ORG_ID,
        ip="127.0.0.1",
        user_agent="test-agent",
        permisos=Permisos(permisos),
    )


class RepositorioEnMemoria:
    def __init__(self, documento: Documento | None = None) -> None:
        self.documento = documento
        self.lecturas = 0
        self.eliminaciones: list[tuple[UUID, str | None, str | None]] = []
        self.error_eliminar: Exception | None = None

    async def obtener_visible(self, documento_id: UUID) -> Documento | None:
        self.lecturas += 1
        return self.documento

    async def eliminar(
        self,
        documento_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None:
        if self.error_eliminar is not None:
            raise self.error_eliminar
        self.eliminaciones.append((documento_id, ip, user_agent))


class AlmacenamientoEnMemoria:
    def __init__(self, error_eliminar: Exception | None = None) -> None:
        self.error_eliminar = error_eliminar
        self.eliminaciones: list[str] = []
        self.verificaciones: list[str] = []

    async def eliminar(self, ruta: str) -> None:
        self.eliminaciones.append(ruta)
        if self.error_eliminar is not None:
            raise self.error_eliminar

    async def metadatos(self, ruta: str) -> tuple[int, str]:
        self.verificaciones.append(ruta)
        raise NoEncontradoError("Objeto ausente")


class AuditoriaEnMemoria:
    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def registrar(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _caso(
    documento: Documento | None = None,
    error_storage: Exception | None = None,
) -> tuple[EliminarDocumento, RepositorioEnMemoria, AlmacenamientoEnMemoria, AuditoriaEnMemoria]:
    repo = RepositorioEnMemoria(documento if documento is not None else _documento())
    storage = AlmacenamientoEnMemoria(error_storage)
    auditoria = AuditoriaEnMemoria()
    return EliminarDocumento(repo, storage, auditoria), repo, storage, auditoria


async def test_elimina_y_verifica_archivo_antes_de_marcar_el_documento() -> None:
    caso, repo, storage, auditoria = _caso()

    await caso.ejecutar(DOCUMENTO_ID, _contexto())

    assert storage.eliminaciones == [RUTA]
    assert storage.verificaciones == [RUTA]
    assert repo.eliminaciones == [(DOCUMENTO_ID, "127.0.0.1", "test-agent")]
    assert auditoria.eventos == []  # El evento exitoso se inserta dentro de la RPC.


async def test_sin_archivo_no_llama_a_storage() -> None:
    caso, repo, storage, _ = _caso(_documento(ruta=None))

    await caso.ejecutar(DOCUMENTO_ID, _contexto())

    assert storage.eliminaciones == []
    assert storage.verificaciones == []
    assert len(repo.eliminaciones) == 1


async def test_un_archivo_que_ya_no_existe_se_considera_eliminado() -> None:
    caso, repo, storage, _ = _caso(error_storage=NoEncontradoError("No existe"))

    await caso.ejecutar(DOCUMENTO_ID, _contexto())

    assert len(repo.eliminaciones) == 1
    assert storage.verificaciones == []


async def test_si_storage_falla_no_marca_el_documento_y_audita_el_fallo() -> None:
    caso, repo, storage, auditoria = _caso(
        error_storage=ServicioNoDisponibleError("No disponible"),
    )

    with pytest.raises(ErrorInesperado) as error:
        await caso.ejecutar(DOCUMENTO_ID, _contexto())

    assert error.value.status_http == 500
    assert len(storage.eliminaciones) == 3
    assert repo.eliminaciones == []
    assert [evento.accion for evento in auditoria.eventos] == ["documento.eliminacion_fallida"]


async def test_el_permiso_se_comprueba_antes_de_consultar_el_documento() -> None:
    caso, repo, storage, _ = _caso()

    with pytest.raises(ProhibidoError):
        await caso.ejecutar(DOCUMENTO_ID, _contexto(permisos=()))

    assert repo.lecturas == 0
    assert storage.eliminaciones == []


async def test_el_analista_no_puede_borrar_un_documento_compartido() -> None:
    caso, repo, storage, _ = _caso()

    with pytest.raises(ProhibidoError):
        await caso.ejecutar(DOCUMENTO_ID, _contexto(usuario_id=OTRO_ID))

    assert repo.lecturas == 1
    assert storage.eliminaciones == []


async def test_el_administrador_puede_borrar_un_documento_de_su_organizacion() -> None:
    caso, repo, storage, _ = _caso()
    admin = _contexto(usuario_id=OTRO_ID, permisos=("documentos.borrar", "usuarios.gestionar"))

    await caso.ejecutar(DOCUMENTO_ID, admin)

    assert storage.eliminaciones == [RUTA]
    assert len(repo.eliminaciones) == 1
