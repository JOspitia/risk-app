"""Flujo HTTP de carga y archivo privado (HU-06)."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration


def _registrar(cliente: TestClient, usuario: UsuarioDePrueba, **cambios: object):
    cuerpo: dict[str, object] = {
        "nombre_archivo": "informe.pdf",
        "hash_sha256": "a" * 64,
        "total_paginas": 1,
        "tamano_bytes": 256,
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


def test_el_documento_se_archiva_y_descarga_como_adjunto(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    """CA-01, CA-07, CA-08, CA-10, CA-11 y CA-12."""
    usuario = usuario_de_prueba()
    archivo = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF"

    registro = _registrar(cliente, usuario, tamano_bytes=len(archivo))

    assert registro.status_code == 201
    datos = registro.json()["data"]
    documento_id = datos["documento_id"]
    ruta = f"{usuario.organizacion_id}/{usuario.id}/{documento_id}.pdf"
    assert datos["ruta"] == ruta
    subida = httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/documentos/{ruta}",
        content=archivo,
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {usuario.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert subida.status_code in (200, 201), subida.text

    confirmacion = cliente.post(
        f"/api/v1/documentos/{documento_id}/archivo",
        json={},
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert confirmacion.status_code == 200, confirmacion.text
    fila = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "*"})[0]
    assert fila["ruta_archivo"] == ruta
    assert fila["tamano_bytes"] == len(archivo)
    assert fila["tipo_mime"] == "application/pdf"
    assert fila["archivado_en"] is not None

    descarga = cliente.get(
        f"/api/v1/documentos/{documento_id}/descarga",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert descarga.status_code == 200
    datos_descarga = descarga.json()["data"]
    assert datos_descarga["caduca_en"] == 3600
    respuesta_archivo = httpx.get(datos_descarga["url_firmada"], timeout=30)
    assert respuesta_archivo.status_code == 200
    assert respuesta_archivo.headers["content-type"].startswith("application/pdf")
    assert respuesta_archivo.headers["content-disposition"].startswith("attachment")
    assert respuesta_archivo.content == archivo


def test_archivo_duplicado_devuelve_referencia_y_no_crea_otro_documento(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """CA-05: el índice parcial resuelve la carrera entre altas concurrentes."""
    usuario = usuario_de_prueba()
    hash_archivo = "b" * 64

    primera = _registrar(cliente, usuario, hash_sha256=hash_archivo)
    segunda = _registrar(cliente, usuario, hash_sha256=hash_archivo)

    assert primera.status_code == 201
    assert segunda.status_code == 409
    assert (
        segunda.json()["data"]["documento_existente_id"] == primera.json()["data"]["documento_id"]
    )
    filas = admin.filas(
        "documentos",
        {"usuario_id": f"eq.{usuario.id}", "hash_sha256": f"eq.{hash_archivo}"},
    )
    assert len(filas) == 1


def test_un_archivo_mayor_al_limite_se_rechaza_antes_de_registrar(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """CA-03: el rechazo 413 ocurre antes de crear filas o firmar URLs."""
    usuario = usuario_de_prueba()
    hash_archivo = "c" * 64

    respuesta = _registrar(
        cliente,
        usuario,
        hash_sha256=hash_archivo,
        tamano_bytes=50 * 1024 * 1024 + 1,
    )

    assert respuesta.status_code == 413
    assert "50 MB" in respuesta.json()["message"]
    assert (
        admin.filas(
            "documentos",
            {"usuario_id": f"eq.{usuario.id}", "hash_sha256": f"eq.{hash_archivo}"},
        )
        == []
    )


def test_usuario_sin_permiso_no_registra_documentos(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba(rol="auditor")
    hash_archivo = "d" * 64

    respuesta = _registrar(cliente, usuario, hash_sha256=hash_archivo)

    assert respuesta.status_code == 403
    assert (
        admin.filas(
            "documentos",
            {"usuario_id": f"eq.{usuario.id}", "hash_sha256": f"eq.{hash_archivo}"},
        )
        == []
    )


def test_storage_directo_rechaza_usuario_sin_permiso_de_analizar(
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    usuario = usuario_de_prueba(rol="auditor")
    documento_id = "f8a17960-121f-4f5f-9234-4f102b02ae55"
    admin.insertar(
        "documentos",
        {
            "id": documento_id,
            "usuario_id": usuario.id,
            "organizacion_id": usuario.organizacion_id,
            "nombre_archivo": "informe.pdf",
            "hash_sha256": "f" * 64,
            "total_paginas": 1,
            "tamano_bytes": 12,
            "tipo_mime": "application/pdf",
            "modo_procesamiento": "navegador_local",
        },
    )

    respuesta = httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/documentos/"
        f"{usuario.organizacion_id}/{usuario.id}/{documento_id}.pdf",
        content=b"%PDF-1.4\n%%EOF",
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {usuario.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )

    assert respuesta.status_code in (400, 403), respuesta.text


def test_usuario_de_otra_organizacion_no_descarga_el_documento(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    propietaria = usuario_de_prueba()
    otro_usuario = usuario_de_prueba()
    registro = _registrar(cliente, propietaria, hash_sha256="e" * 64)
    documento_id = registro.json()["data"]["documento_id"]

    descarga = cliente.get(
        f"/api/v1/documentos/{documento_id}/descarga",
        headers={"Authorization": f"Bearer {otro_usuario.token}"},
    )

    assert descarga.status_code == 404


def test_storage_directo_exige_permiso_archivos_descargar(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    propietario = usuario_de_prueba()
    lector = usuario_de_prueba(
        rol="analista",
        organizacion_id=propietario.organizacion_id,
    )
    archivo = b"%PDF-1.4\n%%EOF"
    registro = _registrar(cliente, propietario, tamano_bytes=len(archivo))
    datos = registro.json()["data"]
    subida = httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/documentos/{datos['ruta']}",
        content=archivo,
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {propietario.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert subida.status_code in (200, 201), subida.text
    documento_id = datos["documento_id"]
    confirmacion = cliente.post(
        f"/api/v1/documentos/{documento_id}/archivo",
        headers={"Authorization": f"Bearer {propietario.token}"},
    )
    assert confirmacion.status_code == 200, confirmacion.text

    descarga_permitida = cliente.get(
        f"/api/v1/documentos/{documento_id}/descarga",
        headers={"Authorization": f"Bearer {lector.token}"},
    )
    assert descarga_permitida.status_code == 200, descarga_permitida.text
    lectura_directa_permitida = httpx.get(
        f"{config_local.supabase_url}/storage/v1/object/documentos/{datos['ruta']}",
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {lector.token}",
        },
        timeout=30,
    )
    assert lectura_directa_permitida.status_code == 200, lectura_directa_permitida.text

    admin.borrar(
        "rol_permisos",
        {"rol": "eq.analista", "permiso": "eq.archivos.descargar"},
    )
    try:
        descarga_api = cliente.get(
            f"/api/v1/documentos/{documento_id}/descarga",
            headers={"Authorization": f"Bearer {lector.token}"},
        )
        assert descarga_api.status_code == 403, descarga_api.text
        lectura_directa = httpx.get(
            f"{config_local.supabase_url}/storage/v1/object/documentos/{datos['ruta']}",
            headers={
                "apikey": config_local.supabase_anon_key,
                "Authorization": f"Bearer {lector.token}",
            },
            timeout=30,
        )
        # Storage responde 400 y deja el estado real (404) en el cuerpo:
        # el objeto no le aparece al lector.
        assert lectura_directa.status_code == 400, lectura_directa.text
        assert lectura_directa.json().get("statusCode") == "404"
    finally:
        admin.insertar(
            "rol_permisos",
            {"rol": "analista", "permiso": "archivos.descargar"},
        )


def test_sin_archivos_descargar_la_api_no_devuelve_la_descarga(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """CA-09: `documentos.analizar` sin `archivos.descargar` es 403.

    El permiso se comprueba antes de la fila (ADR-30), asi que el 403 no
    depende de que el documento exista: no hay URL firmada y no hay
    descarga.
    """
    usuario = usuario_de_prueba()
    registro = _registrar(cliente, usuario, hash_sha256="3" * 64)
    assert registro.status_code == 201, registro.text
    documento_id = registro.json()["data"]["documento_id"]

    admin.borrar(
        "rol_permisos",
        {"rol": "eq.analista", "permiso": "eq.archivos.descargar"},
    )
    try:
        descarga = cliente.get(
            f"/api/v1/documentos/{documento_id}/descarga",
            headers={"Authorization": f"Bearer {usuario.token}"},
        )
        assert descarga.status_code == 403, descarga.text
        assert descarga.json()["errors"][0]["codigo"] == "prohibido"
    finally:
        admin.insertar(
            "rol_permisos",
            {"rol": "analista", "permiso": "archivos.descargar"},
        )


def test_la_subida_fallida_no_rompe_el_documento_y_el_reintento_no_duplica(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    """CA-10: sin objeto no hay archivado, y el reintento no duplica."""
    usuario = usuario_de_prueba()
    archivo = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF"
    hash_archivo = "4" * 64

    registro = _registrar(cliente, usuario, hash_sha256=hash_archivo, tamano_bytes=len(archivo))
    assert registro.status_code == 201, registro.text
    datos = registro.json()["data"]
    documento_id = datos["documento_id"]
    ruta = datos["ruta"]

    # El objeto no esta en Storage todavia: la confirmacion es 404 y la fila
    # sigue sin archivo, pero el documento sigue registrado.
    confirmacion = cliente.post(
        f"/api/v1/documentos/{documento_id}/archivo",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert confirmacion.status_code == 404, confirmacion.text
    fila = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "*"})[0]
    assert fila["ruta_archivo"] is None

    # Se sube el objeto y se confirma: el documento queda archivado.
    subida = httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/documentos/{ruta}",
        content=archivo,
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {usuario.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert subida.status_code in (200, 201), subida.text
    confirmacion = cliente.post(
        f"/api/v1/documentos/{documento_id}/archivo",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert confirmacion.status_code == 200, confirmacion.text
    fila = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "*"})[0]
    assert fila["ruta_archivo"] == ruta

    # El reintento no duplica: el mismo hash responde 409 con la referencia.
    segunda = _registrar(cliente, usuario, hash_sha256=hash_archivo, tamano_bytes=len(archivo))
    assert segunda.status_code == 409, segunda.text
    assert segunda.json()["data"]["documento_existente_id"] == documento_id
    filas = admin.filas(
        "documentos",
        {"usuario_id": f"eq.{usuario.id}", "hash_sha256": f"eq.{hash_archivo}"},
    )
    assert len(filas) == 1


def test_el_nombre_hostil_se_guarda_saneado_y_el_objeto_es_del_documento(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    """CE-01 y CA-11: el nombre del cliente es metadato, no nombre de objeto."""
    usuario = usuario_de_prueba()
    archivo = b"%PDF-1.4\n%%EOF"

    registro = _registrar(
        cliente,
        usuario,
        nombre_archivo="../../etc/passwd.pdf",
        hash_sha256="5" * 64,
        tamano_bytes=len(archivo),
    )
    assert registro.status_code == 201, registro.text
    datos = registro.json()["data"]
    documento_id = datos["documento_id"]
    ruta = f"{usuario.organizacion_id}/{usuario.id}/{documento_id}.pdf"
    assert datos["ruta"] == ruta

    fila = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "*"})[0]
    nombre = fila["nombre_archivo"]
    assert "/" not in nombre
    assert "\\" not in nombre
    assert ".." not in nombre
    assert nombre == "etcpasswd.pdf"

    subida = httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/documentos/{ruta}",
        content=archivo,
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {usuario.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert subida.status_code in (200, 201), subida.text

    # El objeto guardado en el bucket se llama por el documento, no por el
    # nombre que envio el cliente.
    objeto = httpx.get(
        f"{config_local.supabase_url}/storage/v1/object/info/documentos/{ruta}",
        headers={
            "apikey": config_local.supabase_service_role_key,
            "Authorization": f"Bearer {config_local.supabase_service_role_key}",
        },
        timeout=30,
    )
    assert objeto.status_code == 200, objeto.text
    assert objeto.json()["name"] == ruta
    assert "passwd" not in objeto.json()["name"]

    confirmacion = cliente.post(
        f"/api/v1/documentos/{documento_id}/archivo",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert confirmacion.status_code == 200, confirmacion.text
    fila = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "*"})[0]
    assert fila["ruta_archivo"] == ruta
