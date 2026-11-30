"""Persistencia y aislamiento del ciclo de vida de riesgos (HU-13)."""

from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration


def _crear_riesgo(
    admin: AdministracionSupabase,
    usuario: UsuarioDePrueba,
    *,
    clave: str = "riesgo-integracion-1",
) -> str:
    documento = admin.insertar(
        "documentos",
        {
            "usuario_id": usuario.id,
            "organizacion_id": usuario.organizacion_id,
            "nombre_archivo": "informe-riesgos.pdf",
            "hash_sha256": uuid.uuid4().hex * 2,
            "total_paginas": 3,
            "tamano_bytes": 128,
            "tipo_mime": "application/pdf",
            "modo_procesamiento": "navegador_local",
            "estado": "completado",
            "servicio": "API",
            "version_servicio": "2",
            "nombre_evaluacion": "Integration pentest",
            "owner_defecto_nombre": "Integration owner",
        },
    )
    riesgo = admin.insertar(
        "riesgos",
        {
            "documento_id": documento["id"],
            "clave": clave,
            "titulo": "Hallazgo de integracion",
            "descripcion": "Descripcion extraida",
            "confianza": "alta",
            "evidencia": {"paginas": [3], "cita": "Cita de evidencia"},
            "datos": {"codigo": "C.1", "servicio": "API", "version_servicio": "2"},
        },
    )
    return str(riesgo["id"])


def test_gestion_de_riesgo_registra_historial_y_seguimiento(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba(rol="analista")
    riesgo_id = _crear_riesgo(admin, usuario)
    headers = {"Authorization": f"Bearer {usuario.token}"}

    listado = cliente.get("/api/v1/riesgos?servicio=API", headers=headers)
    assert listado.status_code == 200, listado.text
    assert listado.json()["data"][0]["clave"] == "riesgo-integracion-1"
    assert listado.json()["data"][0]["documento_nombre"] == "informe-riesgos.pdf"
    assert listado.json()["data"][0]["estado"] == "abierta"
    assert listado.json()["data"][0]["responsable"] == "Integration owner"

    busqueda_por_codigo = cliente.get("/api/v1/riesgos?busqueda=C.1", headers=headers)
    assert busqueda_por_codigo.status_code == 200, busqueda_por_codigo.text
    assert busqueda_por_codigo.json()["total"] == 1
    assert busqueda_por_codigo.json()["data"][0]["datos"]["codigo"] == "C.1"

    cierre_invalido = cliente.put(
        f"/api/v1/riesgos/{riesgo_id}",
        headers=headers,
        json={"estado": "cerrada"},
    )
    assert cierre_invalido.status_code == 422, cierre_invalido.text
    aceptacion_invalida = cliente.put(
        f"/api/v1/riesgos/{riesgo_id}",
        headers=headers,
        json={"estado": "aceptada", "decision": None},
    )
    assert aceptacion_invalida.status_code == 422, aceptacion_invalida.text

    actualizacion = cliente.put(
        f"/api/v1/riesgos/{riesgo_id}",
        headers=headers,
        json={
            "estado": "en_remediacion",
            "responsable": "remediador@ejemplo.co",
            "fecha_objetivo": "2099-01-01",
            "decision": None,
            "decision_fecha": None,
            "notas": "Gestion asignada",
            "nota_historial": "Se asigna remediacion",
            "titulo": "Titulo adulterado",
            "clave": "clave-adulterada",
        },
    )
    assert actualizacion.status_code == 200, actualizacion.text
    assert actualizacion.json()["data"]["documento_nombre"] == "informe-riesgos.pdf"

    seguimiento = cliente.post(
        f"/api/v1/riesgos/{riesgo_id}/seguimientos",
        headers=headers,
        json={"nota": "Se reviso el plan de remediacion"},
    )
    assert seguimiento.status_code == 200, seguimiento.text
    seguimientos_pendientes = cliente.get("/api/v1/riesgos/seguimientos", headers=headers)
    assert seguimientos_pendientes.status_code == 200, seguimientos_pendientes.text
    assert all(riesgo["id"] != riesgo_id for riesgo in seguimientos_pendientes.json()["data"])
    detalle = cliente.get(f"/api/v1/riesgos/{riesgo_id}", headers=headers)
    assert detalle.status_code == 200, detalle.text
    historial = detalle.json()["data"]["historial"]
    assert detalle.json()["data"]["riesgo"]["titulo"] == "Hallazgo de integracion"
    assert detalle.json()["data"]["riesgo"]["evidencia"]["cita"] == "Cita de evidencia"
    assert {evento["tipo"] for evento in historial} == {
        "seguimiento",
        "asignacion",
        "estado",
    }
    assert all(evento["usuario_id"] == usuario.id for evento in historial)
    assert all(evento["usuario_nombre"] == "Ana Prueba Integracion" for evento in historial)
    assert all(evento["creado_en"] for evento in historial)

    riesgo_aceptado_id = _crear_riesgo(admin, usuario, clave="riesgo-aceptado-vencido")
    aceptacion_vencida = cliente.put(
        f"/api/v1/riesgos/{riesgo_aceptado_id}",
        headers=headers,
        json={
            "estado": "aceptada",
            "responsable": "remediador@ejemplo.co",
            "fecha_objetivo": "2099-01-01",
            "decision": "aceptacion",
            "decision_fecha": "2000-01-01",
            "notas": "Aceptacion vencida",
            "nota_historial": "La aceptacion ya vencio",
        },
    )
    assert aceptacion_vencida.status_code == 200, aceptacion_vencida.text
    seguimientos_pendientes = cliente.get("/api/v1/riesgos/seguimientos", headers=headers)
    assert any(
        riesgo["id"] == riesgo_aceptado_id for riesgo in seguimientos_pendientes.json()["data"]
    )
    aceptaciones = cliente.get("/api/v1/riesgos/aceptaciones", headers=headers)
    assert any(riesgo["id"] == riesgo_aceptado_id for riesgo in aceptaciones.json()["data"])
    resumen = cliente.get("/api/v1/riesgos/resumen", headers=headers)
    assert resumen.status_code == 200, resumen.text
    assert resumen.json()["data"]["abiertos"] == 2
    assert resumen.json()["data"]["seguimientos_pendientes"] == 1
    assert resumen.json()["data"]["aceptaciones_vigentes"] == 0


def test_usuario_sin_permiso_no_puede_gestionar_y_no_ve_otro_equipo(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    propietario = usuario_de_prueba(rol="analista")
    auditor = usuario_de_prueba(rol="auditor")
    riesgo_id = _crear_riesgo(admin, propietario)
    headers = {"Authorization": f"Bearer {auditor.token}"}

    listado = cliente.get("/api/v1/riesgos", headers=headers)
    assert listado.status_code == 200, listado.text
    assert listado.json()["data"] == []
    detalle = cliente.get(f"/api/v1/riesgos/{riesgo_id}", headers=headers)
    assert detalle.status_code == 404, detalle.text
    actualizacion = cliente.put(
        f"/api/v1/riesgos/{riesgo_id}",
        headers=headers,
        json={"estado": "cerrada", "nota_historial": "Cierre"},
    )
    assert actualizacion.status_code == 403, actualizacion.text
    fila = admin.filas("riesgos", {"id": f"eq.{riesgo_id}", "select": "estado"})
    assert fila[0]["estado"] == "abierta"


def test_seguimiento_pentest_agrupa_vulnerabilidades_y_guarda_destinatarios(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    servidor_smtp,
) -> None:
    usuario = usuario_de_prueba(rol="analista")
    riesgo_id = _crear_riesgo(admin, usuario, clave="seguimiento-pentest-1")
    riesgo = admin.filas("riesgos", {"id": f"eq.{riesgo_id}", "select": "documento_id"})[0]
    respuesta = cliente.post(
        "/api/v1/riesgos/seguimientos/pentest",
        headers={"Authorization": f"Bearer {usuario.token}"},
        json={
            "documento_id": riesgo["documento_id"],
            "riesgo_ids": [riesgo_id],
            "nota": "Please provide an updated remediation plan.",
            "destinatarios": ["security@example.com", "owner@example.com"],
        },
    )
    assert respuesta.status_code == 200, respuesta.text
    seguimiento_id = respuesta.json()["data"]["seguimiento_id"]
    filas = admin.filas(
        "seguimientos_pentest",
        {"id": f"eq.{seguimiento_id}", "select": "documento_id,nota,destinatarios,correo_estado"},
    )
    assert filas[0]["documento_id"] == riesgo["documento_id"]
    assert filas[0]["nota"] == "Please provide an updated remediation plan."
    assert filas[0]["destinatarios"] == ["security@example.com", "owner@example.com"]
    assert filas[0]["correo_estado"] == "enviado"
    assert "Follow-up -" in servidor_smtp.ultimo_mensaje()
    assert "Please provide an updated remediation plan." in servidor_smtp.ultimo_mensaje()
    listado = cliente.get(
        f"/api/v1/riesgos/seguimientos/pentest?documento_id={riesgo['documento_id']}",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert listado.status_code == 200, listado.text
    assert listado.json()["data"][0]["vulnerabilidades"][0]["riesgo_id"] == riesgo_id


def test_respuestas_pdf_privadas_se_asocian_a_vulnerabilidad_y_pentest(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    usuario = usuario_de_prueba(rol="analista")
    riesgo_id = _crear_riesgo(admin, usuario, clave="respuesta-pdf")
    ruta = f"{usuario.id}/{riesgo_id}/{uuid.uuid4()}.pdf"
    subida = httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/respuestas/{ruta}",
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {usuario.token}",
            "Content-Type": "application/pdf",
            "x-upsert": "false",
        },
        content=b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF",
    )
    assert subida.status_code in (200, 201), subida.text
    headers = {"Authorization": f"Bearer {usuario.token}"}
    registro = cliente.post(
        f"/api/v1/riesgos/{riesgo_id}/respuestas",
        headers=headers,
        json={"ruta_archivo": ruta, "nombre_archivo": "remediation.pdf", "tamano_bytes": 48},
    )
    assert registro.status_code == 200, registro.text
    individuales = cliente.get(f"/api/v1/riesgos/{riesgo_id}/respuestas", headers=headers)
    assert individuales.status_code == 200, individuales.text
    assert individuales.json()["data"][0]["nombre_archivo"] == "remediation.pdf"
    riesgo = admin.filas("riesgos", {"id": f"eq.{riesgo_id}", "select": "documento_id"})[0]
    pentest = cliente.get(
        f"/api/v1/riesgos/pentest/{riesgo['documento_id']}/respuestas", headers=headers
    )
    assert pentest.status_code == 200, pentest.text
    assert pentest.json()["data"][0]["clave"] == "C.1"

    documento_id = riesgo["documento_id"]
    ruta_pentest = f"{usuario.id}/pentest/{documento_id}/{uuid.uuid4()}.pdf"
    subida_pentest = httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/respuestas/{ruta_pentest}",
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {usuario.token}",
            "Content-Type": "application/pdf",
            "x-upsert": "false",
        },
        content=b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF",
    )
    assert subida_pentest.status_code in (200, 201), subida_pentest.text
    registro_pentest = cliente.post(
        f"/api/v1/riesgos/pentest/{documento_id}/archivos-respuesta",
        headers=headers,
        json={
            "ruta_archivo": ruta_pentest,
            "nombre_archivo": "pentest-response.pdf",
            "tamano_bytes": 48,
        },
    )
    assert registro_pentest.status_code == 200, registro_pentest.text
    listado_pentest = cliente.get(
        f"/api/v1/riesgos/pentest/{documento_id}/archivos-respuesta", headers=headers
    )
    assert listado_pentest.status_code == 200, listado_pentest.text
    assert listado_pentest.json()["data"][0]["nombre_archivo"] == "pentest-response.pdf"
