"""Reintento de la subida (HU-06, CA-10).

El objeto va siempre a la misma ruta (`{documento_id}.pdf`). Si la subida
funciona y la confirmacion no llega, o si la subida se interrumpe a mitad, el
objeto queda en Storage: el reintento tiene que poder reescribirlo. Y solo
mientras el documento no este archivado: el archivo archivado es inmutable.
"""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration

ARCHIVO = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF"


def _registrar(
    cliente: TestClient,
    usuario: UsuarioDePrueba,
    **cambios: object,
) -> httpx.Response:
    cuerpo: dict[str, object] = {
        "nombre_archivo": "informe.pdf",
        "hash_sha256": "a" * 64,
        "total_paginas": 1,
        "tamano_bytes": len(ARCHIVO),
        "tipo_mime": "application/pdf",
        "servicio": "Example service",
        "version_servicio": "1.0",
        "nombre_evaluacion": "Example report",
        "owner_defecto_nombre": "Test Owner",
        "owner_defecto_email": "owner@example.com",
    }
    cuerpo.update(cambios)
    return cliente.post(
        "/api/v1/documentos",
        json=cuerpo,
        headers={"Authorization": f"Bearer {usuario.token}"},
    )


def _subir(
    config_local,
    usuario: UsuarioDePrueba,
    ruta: str,
    contenido: bytes,
    *,
    sobrescribir: bool = False,
) -> httpx.Response:
    cabeceras = {
        "apikey": config_local.supabase_anon_key,
        "Authorization": f"Bearer {usuario.token}",
        "Content-Type": "application/pdf",
    }
    if sobrescribir:
        cabeceras["x-upsert"] = "true"
    return httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/documentos/{ruta}",
        content=contenido,
        headers=cabeceras,
        timeout=30,
    )


def _leer(
    config_local,
    usuario: UsuarioDePrueba,
    ruta: str,
) -> httpx.Response:
    return httpx.get(
        f"{config_local.supabase_url}/storage/v1/object/documentos/{ruta}",
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {usuario.token}",
        },
        timeout=30,
    )


def test_el_reintento_reescribe_el_objeto_sin_duplicar_el_documento(
    cliente: TestClient,
    usuario_de_prueba,
    config_local,
) -> None:
    """CA-10: el reintento rehace la subida y no crea otro documento."""
    usuario = usuario_de_prueba()

    registro = _registrar(cliente, usuario, hash_sha256="c" * 64)
    assert registro.status_code == 201, registro.text
    datos = registro.json()["data"]
    documento_id = datos["documento_id"]
    ruta = f"{usuario.organizacion_id}/{usuario.id}/{documento_id}.pdf"

    # La subida funciona, pero la confirmacion no llega todavia.
    primera = _subir(config_local, usuario, ruta, ARCHIVO)
    assert primera.status_code in (200, 201), primera.text

    # El reintento: el objeto ya esta y hay que poder reescribirlo.
    segunda = _subir(config_local, usuario, ruta, ARCHIVO, sobrescribir=True)
    assert segunda.status_code in (200, 201), segunda.text

    # La confirmacion ahora si encuentra el objeto.
    confirmacion = cliente.post(
        f"/api/v1/documentos/{documento_id}/archivo",
        json={},
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert confirmacion.status_code == 200, confirmacion.text

    # Y el documento no se duplico: el mismo hash vuelve a dar 409.
    duplicado = _registrar(cliente, usuario, hash_sha256="c" * 64)
    assert duplicado.status_code == 409, duplicado.text
    assert duplicado.json()["data"]["documento_existente_id"] == documento_id


def test_la_descarga_queda_en_la_bitacora_de_auditoria(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    """El alta, el archivado y la descarga quedan en la bitacora."""
    usuario = usuario_de_prueba()

    registro = _registrar(cliente, usuario, hash_sha256="e" * 64)
    assert registro.status_code == 201, registro.text
    documento_id = registro.json()["data"]["documento_id"]
    ruta = f"{usuario.organizacion_id}/{usuario.id}/{documento_id}.pdf"

    subida = _subir(config_local, usuario, ruta, ARCHIVO)
    assert subida.status_code in (200, 201), subida.text

    confirmacion = cliente.post(
        f"/api/v1/documentos/{documento_id}/archivo",
        json={},
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert confirmacion.status_code == 200, confirmacion.text

    descarga = cliente.get(
        f"/api/v1/documentos/{documento_id}/descarga",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert descarga.status_code == 200, descarga.text

    eventos = admin.filas(
        "auditoria",
        {"usuario_id": f"eq.{usuario.id}", "select": "accion,entidad,entidad_id"},
    )
    acciones = [evento["accion"] for evento in eventos]
    assert "documento.registrado" in acciones
    assert "documento.archivado" in acciones
    assert "documento.descargado" in acciones
    descargados = [evento for evento in eventos if evento["accion"] == "documento.descargado"]
    assert descargados[0]["entidad_id"] == documento_id


def test_sin_organizacion_activa_no_se_lee_el_objeto_sin_archivar(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    """La lectura del objeto propio exige organizacion activa.

    La confirmacion necesita leer los metadatos del objeto, y solo exige
    `documentos.analizar`. Esa lectura no puede quedar abierta para alguien
    que ya no pertenece a la organizacion.
    """
    usuario = usuario_de_prueba()

    registro = _registrar(cliente, usuario, hash_sha256="f" * 64)
    assert registro.status_code == 201, registro.text
    documento_id = registro.json()["data"]["documento_id"]
    ruta = f"{usuario.organizacion_id}/{usuario.id}/{documento_id}.pdf"

    subida = _subir(config_local, usuario, ruta, ARCHIVO)
    assert subida.status_code in (200, 201), subida.text

    # Con la membresia, el objeto propio se puede leer.
    lectura = _leer(config_local, usuario, ruta)
    assert lectura.status_code == 200, lectura.text

    membresias = admin.filas(
        "organizaciones_miembros",
        {"usuario_id": f"eq.{usuario.id}", "select": "*"},
    )
    assert membresias, "el usuario de prueba tiene que tener membresia"
    try:
        for membresia in membresias:
            admin.borrar(
                "organizaciones_miembros",
                {
                    "organizacion_id": f"eq.{membresia['organizacion_id']}",
                    "usuario_id": f"eq.{usuario.id}",
                },
            )
        # Sin organizacion activa, la rama de lectura se cierra.
        lectura_sin_org = _leer(config_local, usuario, ruta)
        assert lectura_sin_org.status_code not in (200, 204), lectura_sin_org.text
    finally:
        for membresia in membresias:
            admin.insertar(
                "organizaciones_miembros",
                {
                    "organizacion_id": membresia["organizacion_id"],
                    "usuario_id": membresia["usuario_id"],
                    "rol": membresia["rol"],
                },
            )


def test_un_documento_archivado_no_se_reescribe(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    """El archivo archivado es inmutable: reescribirlo es un error."""
    usuario = usuario_de_prueba()

    registro = _registrar(cliente, usuario, hash_sha256="d" * 64)
    assert registro.status_code == 201, registro.text
    documento_id = registro.json()["data"]["documento_id"]
    ruta = f"{usuario.organizacion_id}/{usuario.id}/{documento_id}.pdf"

    subida = _subir(config_local, usuario, ruta, ARCHIVO)
    assert subida.status_code in (200, 201), subida.text

    confirmacion = cliente.post(
        f"/api/v1/documentos/{documento_id}/archivo",
        json={},
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert confirmacion.status_code == 200, confirmacion.text
    fila = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "*"})[0]
    assert fila["ruta_archivo"] == ruta

    # Con el documento ya archivado, la politica de reescritura no aplica:
    # `ruta_archivo IS NULL` es su condicion.
    reescritura = _subir(config_local, usuario, ruta, ARCHIVO, sobrescribir=True)
    assert reescritura.status_code not in (200, 201), reescritura.text
