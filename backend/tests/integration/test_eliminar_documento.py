"""Eliminacion de documento, archivo privado y datos dependientes (HU-12)."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration


def _registrar(cliente: TestClient, usuario: UsuarioDePrueba, hash_archivo: str) -> dict[str, str]:
    respuesta = cliente.post(
        "/api/v1/documentos",
        json={
            "nombre_archivo": "informe-eliminable.pdf",
            "hash_sha256": hash_archivo,
            "total_paginas": 1,
            "tamano_bytes": 14,
            "tipo_mime": "application/pdf",
            "servicio": "Example service",
            "version_servicio": "1.0",
            "nombre_evaluacion": "Example report",
            "owner_defecto_nombre": "Test Owner",
            "owner_defecto_email": "owner@example.com",
        },
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert respuesta.status_code == 201, respuesta.text
    return dict(respuesta.json()["data"])


def _subir_y_confirmar(
    cliente: TestClient,
    usuario: UsuarioDePrueba,
    datos: dict[str, str],
    config_local,
) -> None:
    archivo = b"%PDF-1.4\n%%EOF"
    subida = httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/documentos/{datos['ruta']}",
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
        f"/api/v1/documentos/{datos['documento_id']}/archivo",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert confirmacion.status_code == 200, confirmacion.text


def test_elimina_archivo_dependientes_y_conserva_tombstone_y_auditoria(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    propietario = usuario_de_prueba()
    lector = usuario_de_prueba(organizacion_id=propietario.organizacion_id)
    otra_organizacion = usuario_de_prueba()
    datos = _registrar(cliente, propietario, "a" * 64)
    _subir_y_confirmar(cliente, propietario, datos, config_local)
    documento_id = datos["documento_id"]

    ajeno = cliente.delete(
        f"/api/v1/documentos/{documento_id}",
        headers={"Authorization": f"Bearer {otra_organizacion.token}"},
    )
    assert ajeno.status_code == 404, ajeno.text

    # Datos dependientes suficientes para probar cada borrado, incluido que
    # el historial que referencia al analisis vigente se borra primero.
    admin.insertar(
        "bloques",
        {
            "documento_id": documento_id,
            "usuario_id": propietario.id,
            "indice": 0,
            "pagina_inicio": 1,
            "pagina_fin": 1,
            "datos_estructurados": [],
        },
    )
    analisis = admin.insertar(
        "analisis_documentos",
        {"documento_id": documento_id, "usuario_id": propietario.id},
    )
    admin.insertar(
        "analisis_historial",
        {
            "documento_id": documento_id,
            "usuario_id": propietario.id,
            "reemplazado_por": analisis["id"],
        },
    )
    trabajo = admin.insertar(
        "trabajos",
        {
            "documento_id": documento_id,
            "usuario_id": propietario.id,
            "modo": "navegador_local",
        },
    )
    admin.insertar(
        "trabajo_actividades",
        {"trabajo_id": trabajo["id"], "id_reporte": "paso-1", "tipo": "bloque"},
    )
    admin.insertar(
        "documentos_compartidos",
        {"documento_id": documento_id, "usuario_id": lector.id, "compartido_por": propietario.id},
    )

    enlace = cliente.get(
        f"/api/v1/documentos/{documento_id}/descarga",
        headers={"Authorization": f"Bearer {propietario.token}"},
    )
    assert enlace.status_code == 200, enlace.text
    url_firmada = enlace.json()["data"]["url_firmada"]

    borrado = cliente.delete(
        f"/api/v1/documentos/{documento_id}",
        headers={"Authorization": f"Bearer {propietario.token}"},
    )

    assert borrado.status_code == 200, (
        borrado.text
        + " | auditoria: "
        + repr(
            admin.filas(
                "auditoria",
                {
                    "entidad_id": f"eq.{documento_id}",
                    "accion": "eq.documento.eliminacion_fallida",
                },
            )
        )
    )
    assert "file" in borrado.json()["message"].lower()
    fila = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "*"})[0]
    assert fila["eliminado_en"] is not None
    assert fila["ruta_archivo"] is None
    assert fila["hash_sha256"] == "a" * 64
    for tabla in (
        "bloques",
        "analisis_documentos",
        "analisis_historial",
        "trabajos",
        "documentos_compartidos",
    ):
        assert admin.filas(tabla, {"documento_id": f"eq.{documento_id}"}) == []
    assert admin.filas("trabajo_actividades", {"trabajo_id": f"eq.{trabajo['id']}"}) == []

    auditoria = admin.filas(
        "auditoria",
        {
            "entidad": "eq.documento",
            "entidad_id": f"eq.{documento_id}",
            "accion": "eq.documento.eliminado",
        },
    )
    assert len(auditoria) == 1
    assert auditoria[0]["usuario_id"] == propietario.id

    info = httpx.get(
        f"{config_local.supabase_url}/storage/v1/object/info/documentos/{datos['ruta']}",
        headers={
            "apikey": config_local.supabase_service_role_key,
            "Authorization": f"Bearer {config_local.supabase_service_role_key}",
        },
        timeout=30,
    )
    assert info.status_code == 400
    assert info.json().get("statusCode") == "404"
    url_vieja = httpx.get(url_firmada, timeout=30)
    assert url_vieja.status_code == 400
    assert url_vieja.json().get("statusCode") == "404"

    segundo_borrado = cliente.delete(
        f"/api/v1/documentos/{documento_id}",
        headers={"Authorization": f"Bearer {propietario.token}"},
    )
    assert segundo_borrado.status_code == 404, segundo_borrado.text
    listado = cliente.get(
        "/api/v1/documentos",
        params={"filtro_ambito": "mis_documentos"},
        headers={"Authorization": f"Bearer {propietario.token}"},
    )
    assert listado.status_code == 200, listado.text
    assert documento_id not in {
        documento["documento_id"] for documento in listado.json()["data"]["documentos"]
    }

    # El índice parcial libera el hash al marcar el tombstone.
    nueva_carga = _registrar(cliente, propietario, "a" * 64)
    assert nueva_carga["documento_id"] != documento_id


def test_el_compartido_no_puede_borrar_y_el_administrador_si(
    cliente: TestClient,
    usuario_de_prueba,
    config_local,
    admin: AdministracionSupabase,
) -> None:
    propietario = usuario_de_prueba()
    analista = usuario_de_prueba(organizacion_id=propietario.organizacion_id)
    administrador = usuario_de_prueba(
        rol="admin",
        organizacion_id=propietario.organizacion_id,
    )
    datos = _registrar(cliente, propietario, "b" * 64)
    _subir_y_confirmar(cliente, propietario, datos, config_local)
    admin.insertar(
        "documentos_compartidos",
        {
            "documento_id": datos["documento_id"],
            "usuario_id": analista.id,
            "compartido_por": propietario.id,
        },
    )

    rechazo = cliente.delete(
        f"/api/v1/documentos/{datos['documento_id']}",
        headers={"Authorization": f"Bearer {analista.token}"},
    )
    assert rechazo.status_code == 403, rechazo.text
    fila = admin.filas(
        "documentos",
        {"id": f"eq.{datos['documento_id']}", "select": "eliminado_en,ruta_archivo"},
    )[0]
    assert fila["eliminado_en"] is None
    assert fila["ruta_archivo"] == datos["ruta"]

    borrado_admin = cliente.delete(
        f"/api/v1/documentos/{datos['documento_id']}",
        headers={"Authorization": f"Bearer {administrador.token}"},
    )
    assert borrado_admin.status_code == 200, borrado_admin.text
