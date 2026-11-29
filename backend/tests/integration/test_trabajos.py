"""HU-08 contra PostgREST, RLS y las RPC reales de Supabase."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration


def crear_documento(
    admin: AdministracionSupabase,
    usuario: UsuarioDePrueba,
) -> str:
    documento = admin.insertar(
        "documentos",
        {
            "usuario_id": usuario.id,
            "organizacion_id": usuario.organizacion_id,
            "nombre_archivo": "prueba.pdf",
            "hash_sha256": uuid.uuid4().hex * 2,
            "total_paginas": 1,
            "modo_procesamiento": "navegador_local",
            "estado": "en_proceso",
        },
    )
    return str(documento["id"])


def test_reporte_persistido_es_monotono_y_idempotente(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba()
    documento_id = crear_documento(admin, usuario)
    headers = {"Authorization": f"Bearer {usuario.token}"}

    apertura = cliente.post(
        "/api/v1/trabajos", json={"documento_id": documento_id}, headers=headers
    )
    assert apertura.status_code == 201
    trabajo_id = apertura.json()["data"]["id"]
    actividad = {
        "id_reporte": "bloque-1",
        "tipo": "bloque",
        "mensaje": "Bloque 1 de 1 completado.",
        "pagina_inicio": 1,
        "pagina_fin": 1,
        "duracion_ms": 10,
    }
    reporte = {
        "estado": "en_proceso",
        "progreso": 80,
        "paso_actual": "Bloque 1 de 1 analizado. Paginas 1-1.",
        "actividades": [actividad],
    }
    assert (
        cliente.post(
            f"/api/v1/trabajos/{trabajo_id}/progreso", json=reporte, headers=headers
        ).status_code
        == 200
    )

    reporte_menor = {**reporte, "progreso": 20}
    assert (
        cliente.post(
            f"/api/v1/trabajos/{trabajo_id}/progreso", json=reporte_menor, headers=headers
        ).status_code
        == 200
    )
    consulta = cliente.get(f"/api/v1/trabajos/{trabajo_id}", headers=headers)
    assert consulta.status_code == 200
    datos = consulta.json()["data"]
    assert datos["progreso"] == 80
    assert [fila["id_reporte"] for fila in datos["actividades"]].count("bloque-1") == 1

    segunda_actividad = {
        **actividad,
        "id_reporte": "bloque-2",
        "mensaje": "Bloque 2 de 2 completado.",
    }
    cliente.post(
        f"/api/v1/trabajos/{trabajo_id}/progreso",
        json={**reporte, "actividades": [segunda_actividad]},
        headers=headers,
    ).raise_for_status()
    consulta_dos = cliente.get(f"/api/v1/trabajos/{trabajo_id}", headers=headers)
    assert len(consulta_dos.json()["data"]["actividades"]) == 2


def test_otro_usuario_no_puede_reportar_el_trabajo(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    propietario = usuario_de_prueba()
    otro = usuario_de_prueba()
    documento_id = crear_documento(admin, propietario)
    apertura = cliente.post(
        "/api/v1/trabajos",
        json={"documento_id": documento_id},
        headers={"Authorization": f"Bearer {propietario.token}"},
    )
    trabajo_id = apertura.json()["data"]["id"]

    respuesta = cliente.post(
        f"/api/v1/trabajos/{trabajo_id}/progreso",
        json={"progreso": 50, "actividades": []},
        headers={"Authorization": f"Bearer {otro.token}"},
    )

    assert respuesta.status_code == 403
    fila = admin.filas("trabajos", {"id": f"eq.{trabajo_id}", "select": "progreso"})[0]
    assert fila["progreso"] == 0


def test_la_bitacora_rechaza_mensajes_libres(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba()
    documento_id = crear_documento(admin, usuario)
    apertura = cliente.post(
        "/api/v1/trabajos",
        json={"documento_id": documento_id},
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    trabajo_id = apertura.json()["data"]["id"]

    respuesta = cliente.post(
        f"/api/v1/trabajos/{trabajo_id}/progreso",
        json={
            "progreso": 5,
            "actividades": [
                {
                    "id_reporte": "texto",
                    "tipo": "bloque",
                    "mensaje": "contenido del documento",
                }
            ],
        },
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 422


def test_consulta_expira_trabajo_y_permita_reabrirlo(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba()
    documento_id = crear_documento(admin, usuario)
    headers = {"Authorization": f"Bearer {usuario.token}"}
    apertura = cliente.post(
        "/api/v1/trabajos", json={"documento_id": documento_id}, headers=headers
    )
    trabajo_id = apertura.json()["data"]["id"]
    admin.actualizar(
        "trabajos",
        {"id": f"eq.{trabajo_id}"},
        {"ultimo_latido_en": "2000-01-01T00:00:00Z"},
    )

    consulta = cliente.get(f"/api/v1/trabajos/{trabajo_id}", headers=headers)
    assert consulta.status_code == 200
    assert consulta.json()["data"]["estado"] == "interrumpido"
    assert any(
        actividad["tipo"] == "persistencia" for actividad in consulta.json()["data"]["actividades"]
    )

    nuevo = cliente.post("/api/v1/trabajos", json={"documento_id": documento_id}, headers=headers)
    assert nuevo.status_code == 201
    assert nuevo.json()["data"]["id"] != trabajo_id


def test_limita_a_tres_reintentos_de_trabajo_interrumpido(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba()
    documento_id = crear_documento(admin, usuario)
    for _ in range(3):
        admin.insertar(
            "trabajos",
            {
                "documento_id": documento_id,
                "usuario_id": usuario.id,
                "tipo": "analisis",
                "estado": "interrumpido",
                "progreso": 25,
                "modo": "navegador_local",
            },
        )

    respuesta = cliente.post(
        "/api/v1/trabajos",
        json={"documento_id": documento_id},
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 409
    assert "límite de tres reintentos" in respuesta.json()["message"]


def test_trabajo_cerrado_rechaza_reporte(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba()
    documento_id = crear_documento(admin, usuario)
    headers = {"Authorization": f"Bearer {usuario.token}"}
    apertura = cliente.post(
        "/api/v1/trabajos", json={"documento_id": documento_id}, headers=headers
    )
    trabajo_id = apertura.json()["data"]["id"]
    admin.actualizar(
        "trabajos",
        {"id": f"eq.{trabajo_id}"},
        {"estado": "completado", "progreso": 100},
    )

    respuesta = cliente.post(
        f"/api/v1/trabajos/{trabajo_id}/progreso",
        json={"progreso": 100, "actividades": []},
        headers=headers,
    )

    assert respuesta.status_code == 409


def test_duracion_se_calcula_en_servidor_y_no_se_acepta_desde_cliente(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba()
    documento_id = crear_documento(admin, usuario)
    headers = {"Authorization": f"Bearer {usuario.token}"}
    apertura = cliente.post(
        "/api/v1/trabajos", json={"documento_id": documento_id}, headers=headers
    )
    trabajo_id = apertura.json()["data"]["id"]
    inicio_trabajo = cliente.post(
        f"/api/v1/trabajos/{trabajo_id}/progreso",
        json={"estado": "en_proceso", "progreso": 0, "actividades": []},
        headers=headers,
    )
    assert inicio_trabajo.status_code == 200
    inicio = datetime.now(UTC) - timedelta(seconds=60)
    admin.actualizar(
        "trabajos",
        {"id": f"eq.{trabajo_id}"},
        {"iniciado_en": inicio.isoformat()},
    )

    con_duracion_cliente = cliente.post(
        f"/api/v1/trabajos/{trabajo_id}/progreso",
        json={"estado": "error", "progreso": 0, "duracion_ms": 1, "actividades": []},
        headers=headers,
    )
    assert con_duracion_cliente.status_code == 422

    cierre = cliente.post(
        f"/api/v1/trabajos/{trabajo_id}/progreso",
        json={
            "estado": "error",
            "progreso": 0,
            "error_mensaje": "El análisis falló en el navegador.",
            "actividades": [],
        },
        headers=headers,
    )
    assert cierre.status_code == 200
    trabajo = cierre.json()["data"]
    fin = datetime.fromisoformat(trabajo["finalizado_en"].replace("Z", "+00:00"))
    diferencia_servidor = int((fin - inicio).total_seconds() * 1000)
    assert abs(trabajo["duracion_ms"] - diferencia_servidor) <= 1


def test_usuario_no_puede_insertar_actividad_directamente(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local,
) -> None:
    usuario = usuario_de_prueba()
    documento_id = crear_documento(admin, usuario)
    headers = {"Authorization": f"Bearer {usuario.token}"}
    apertura = cliente.post(
        "/api/v1/trabajos", json={"documento_id": documento_id}, headers=headers
    )
    trabajo_id = apertura.json()["data"]["id"]

    respuesta = httpx.post(
        f"{config_local.supabase_url}/rest/v1/trabajo_actividades",
        headers={
            "apikey": config_local.supabase_anon_key,
            "Authorization": f"Bearer {usuario.token}",
            "Prefer": "return=representation",
        },
        json={
            "trabajo_id": trabajo_id,
            "id_reporte": "directo",
            "tipo": "bloque",
            "mensaje": "contenido del documento",
        },
        timeout=10,
    )

    assert respuesta.status_code in (401, 403)


def test_listar_trabajos_muestra_solo_los_del_usuario(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba()
    otro = usuario_de_prueba()
    documento_id = crear_documento(admin, usuario)
    otro_documento_id = crear_documento(admin, otro)
    cliente.post(
        "/api/v1/trabajos",
        json={"documento_id": documento_id},
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    cliente.post(
        "/api/v1/trabajos",
        json={"documento_id": otro_documento_id},
        headers={"Authorization": f"Bearer {otro.token}"},
    )

    respuesta = cliente.get(
        "/api/v1/trabajos?limite=10",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 200
    assert len(respuesta.json()["data"]) == 1
    assert respuesta.json()["data"][0]["documento_id"] == documento_id
