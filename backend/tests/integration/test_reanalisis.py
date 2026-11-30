"""El reanálisis contra el Supabase local (HU-10, T4).

Aqui no hay dobles: la peticion entra por HTTP, el caso de uso decide y la
base persiste. Lo que se comprueba es lo que el contrato exige:

- el reanálisis abre un trabajo con `tipo = 'reanalisis'` y deja el
  documento en `en_proceso` (CA-03, suposicion 9 de la HU),
- los rechazos llegan con su codigo (SP-01, SP-02, SP-03),
- al registrar el resultado, el analisis anterior queda en
  `analisis_historial` con `reemplazado_por` y el nuevo queda vigente en
  `analisis_documentos`, con el mismo `documento_id` (CA-02, CA-11).
"""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Config

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration

# El troceado por defecto (3 paginas por bloque, solapamiento 1) produce
# estos rangos para un documento de cinco paginas.
TOTAL_PAGINAS = 5
RANGOS = [(1, 3), (3, 5)]


def _plantilla_activa(cliente: TestClient, usuario: UsuarioDePrueba) -> dict[str, Any]:
    """La plantilla activa que ve el usuario."""
    respuesta = cliente.get(
        "/api/v1/plantillas/activa",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert respuesta.status_code == 200, respuesta.text
    return dict(respuesta.json()["data"])


def _crear_plantilla_v2(
    admin: AdministracionSupabase,
    usuario: UsuarioDePrueba,
    plantilla_v1: dict[str, Any],
) -> dict[str, Any]:
    """La version 2 de la plantilla, activa: la vigente cambio."""
    return admin.insertar(
        "plantillas_extraccion",
        {
            "organizacion_id": usuario.organizacion_id,
            "nombre": "Generica v2",
            "version": 2,
            "esquema": plantilla_v1["esquema"],
            "instruccion": plantilla_v1["instruccion"],
            "activa": True,
        },
    )


@pytest.fixture
def plantilla_vigente(admin: AdministracionSupabase):
    """Crea la version 2 de la plantilla y la borra al terminar.

    `plantillas_extraccion.organizacion_id` no admite `on delete cascade`:
    una plantilla de la organizacion bloquea el borrado de la organizacion
    de prueba, asi que se borra aqui.
    """
    creadas: list[str] = []

    def _crear(usuario: UsuarioDePrueba, plantilla_v1: dict[str, Any]) -> dict[str, Any]:
        plantilla = _crear_plantilla_v2(admin, usuario, plantilla_v1)
        creadas.append(str(plantilla["id"]))
        return plantilla

    yield _crear

    for plantilla_id in creadas:
        # El analisis vigente y el del historial apuntan a la plantilla, y esas
        # referencias no admiten `on delete cascade`: se borran antes.
        #
        # El historial va primero, y por su `reemplazado_por`: la entrada del
        # historial guarda la plantilla del analisis **anterior**, asi que no
        # se encuentra por `plantilla_id`, sino por el analisis vigente que
        # la sustituyo.
        analyses = admin.filas(
            "analisis_documentos",
            {"plantilla_id": f"eq.{plantilla_id}", "select": "id"},
        )
        for analisis in analyses:
            admin.borrar("analisis_historial", {"reemplazado_por": f"eq.{analisis['id']}"})
        admin.borrar("analisis_historial", {"plantilla_id": f"eq.{plantilla_id}"})
        admin.borrar("analisis_documentos", {"plantilla_id": f"eq.{plantilla_id}"})
        admin.borrar("plantillas_extraccion", {"id": f"eq.{plantilla_id}"})


def _subir_archivo(config_local: Config, ruta: str) -> None:
    """Sube el PDF al bucket privado.

    El reanálisis necesita que el documento este **archivado**, y el
    bucket es el unico lugar donde vive el archivo (ADR-20). La subida es
    con la llave de servicio: es la operacion de prueba, no una peticion de
    usuario final.
    """
    respuesta = httpx.post(
        f"{config_local.supabase_url}/storage/v1/object/documentos/{ruta}",
        headers={
            "apikey": config_local.supabase_service_role_key,
            "Authorization": f"Bearer {config_local.supabase_service_role_key}",
            "Content-Type": "application/pdf",
        },
        content=b"%PDF-1.4\n% documento de prueba\n",
        timeout=30.0,
    )
    respuesta.raise_for_status()


def _crear_documento(
    admin: AdministracionSupabase,
    usuario: UsuarioDePrueba,
    config_local: Config,
    estado: str = "completado",
    archivado: bool = True,
) -> str:
    """Un documento ya analizado, con el archivo archivado o no."""
    documento = admin.insertar(
        "documentos",
        {
            "usuario_id": usuario.id,
            "organizacion_id": usuario.organizacion_id,
            "nombre_archivo": "informe.pdf",
            "hash_sha256": uuid.uuid4().hex * 2,
            "total_paginas": TOTAL_PAGINAS,
            "tamano_bytes": 256,
            "modo_procesamiento": "navegador_local",
            "estado": estado,
        },
    )
    documento_id = str(documento["id"])
    if archivado:
        ruta = f"{usuario.organizacion_id}/{usuario.id}/{documento_id}.pdf"
        _subir_archivo(config_local, ruta)
        admin.actualizar(
            "documentos",
            {"id": f"eq.{documento_id}"},
            {"ruta_archivo": ruta, "archivado_en": "2026-01-01T00:00:00Z"},
        )
    return documento_id


def _crear_analisis(
    admin: AdministracionSupabase,
    usuario: UsuarioDePrueba,
    documento_id: str,
    plantilla_id: str,
    plantilla_version: int,
    riesgos: list[dict[str, Any]] | None = None,
) -> str:
    """El analisis vigente del documento."""
    analisis = admin.insertar(
        "analisis_documentos",
        {
            "documento_id": documento_id,
            "usuario_id": usuario.id,
            "plantilla_id": plantilla_id,
            "plantilla_version": plantilla_version,
            "modelo": "modelo-de-prueba",
            "total_bloques": 2,
            "resumen_ejecutivo": "Analisis original.",
            "riesgos": riesgos if riesgos is not None else [_riesgo("r-a")],
            "resumenes": [],
        },
    )
    return str(analisis["id"])


def _riesgo(clave: str, **datos: Any) -> dict[str, Any]:
    """Un riesgo que cumple el contrato del resultado."""
    riesgo: dict[str, Any] = {
        "clave": clave,
        "titulo": "Manejo de credenciales sin cifrar",
        "descripcion": "Las credenciales aparecen en texto plano.",
        "datos": {},
        "evidencia": {"paginas": [2], "cita": "Las claves en texto plano."},
        "confianza": "alta",
    }
    riesgo.update(datos)
    return riesgo


def _bloques(riesgos: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Los dos bloques del troceado por defecto, en la forma del navegador."""
    riesgos = riesgos if riesgos is not None else [_riesgo("r-c")]
    return [
        {
            "indice": 0,
            "paginaInicio": 1,
            "paginaFin": 3,
            "texto": "El texto del primer bloque.",
            "resumen": "El primer bloque habla de accesos.",
            "riesgos": riesgos,
        },
        {
            "indice": 1,
            "paginaInicio": 3,
            "paginaFin": 5,
            "texto": "El texto del segundo bloque.",
            "resumen": "El segundo bloque cierra el documento.",
            "riesgos": [],
        },
    ]


def _enviar_analisis(
    cliente: TestClient,
    usuario: UsuarioDePrueba,
    documento_id: str,
    plantilla: dict[str, Any],
    riesgos: list[dict[str, Any]] | None = None,
):
    """Registra el resultado del analisis (el reanálisis, en este caso)."""
    return cliente.post(
        f"/api/v1/documentos/{documento_id}/analisis",
        json={
            "plantillaId": plantilla["plantilla_id"],
            "plantillaVersion": plantilla["version"],
            "resumenEjecutivo": "El reanálisis expone credenciales en texto plano.",
            "riesgos": riesgos if riesgos is not None else [_riesgo("r-c")],
            "bloques": _bloques(riesgos),
        },
        headers={"Authorization": f"Bearer {usuario.token}"},
    )


def _pedir_reanalisis(cliente: TestClient, usuario: UsuarioDePrueba, documento_id: str):
    """Pide el reanálisis del documento."""
    return cliente.post(
        f"/api/v1/documentos/{documento_id}/reanalisis",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )


def test_el_reanalisis_abre_un_trabajo_de_tipo_reanalisis(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """CA-03: el reanálisis es un trabajo mas, con su propio tipo."""
    usuario = usuario_de_prueba()
    plantilla_v1 = _plantilla_activa(cliente, usuario)
    plantilla_v2 = plantilla_vigente(usuario, plantilla_v1)
    documento_id = _crear_documento(admin, usuario, config_local)
    _crear_analisis(
        admin,
        usuario,
        documento_id,
        plantilla_v1["plantilla_id"],
        plantilla_v1["version"],
    )

    respuesta = _pedir_reanalisis(cliente, usuario, documento_id)

    assert respuesta.status_code == 201, respuesta.text
    datos = respuesta.json()["data"]
    assert datos["documento_id"] == documento_id
    assert datos["plantilla_id"] == plantilla_v2["id"]
    assert datos["plantilla_version"] == 2

    trabajo = admin.filas("trabajos", {"id": f"eq.{datos['trabajo_id']}", "select": "*"})[0]
    assert trabajo["tipo"] == "reanalisis"
    assert trabajo["documento_id"] == documento_id

    documento = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "estado"})[0]
    assert documento["estado"] == "en_proceso"


def test_un_documento_no_archivado_no_se_reanaliza(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """SP-01: sin el archivo no hay reanálisis, y el estado no cambia."""
    usuario = usuario_de_prueba()
    plantilla_v1 = _plantilla_activa(cliente, usuario)
    plantilla_vigente(usuario, plantilla_v1)
    documento_id = _crear_documento(admin, usuario, config_local, archivado=False)
    _crear_analisis(
        admin,
        usuario,
        documento_id,
        plantilla_v1["plantilla_id"],
        plantilla_v1["version"],
    )

    respuesta = _pedir_reanalisis(cliente, usuario, documento_id)

    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["errors"][0]["codigo"] == "documento_no_archivado"
    assert admin.filas("trabajos", {"documento_id": f"eq.{documento_id}"}) == []


def test_un_documento_en_proceso_no_se_reanaliza(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """SP-03: no se reananaliza un documento que ya se esta analizando."""
    usuario = usuario_de_prueba()
    plantilla_v1 = _plantilla_activa(cliente, usuario)
    plantilla_vigente(usuario, plantilla_v1)
    documento_id = _crear_documento(admin, usuario, config_local, estado="en_proceso")
    _crear_analisis(
        admin,
        usuario,
        documento_id,
        plantilla_v1["plantilla_id"],
        plantilla_v1["version"],
    )

    respuesta = _pedir_reanalisis(cliente, usuario, documento_id)

    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["errors"][0]["codigo"] == "documento_en_proceso"
    assert admin.filas("trabajos", {"documento_id": f"eq.{documento_id}"}) == []


def test_una_plantilla_sin_cambio_no_se_reanaliza(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """SP-02: si la plantilla no cambio, no hay nada que actualizar."""
    usuario = usuario_de_prueba()
    plantilla_v1 = _plantilla_activa(cliente, usuario)
    plantilla_v2 = plantilla_vigente(usuario, plantilla_v1)
    documento_id = _crear_documento(admin, usuario, config_local)
    # El analisis original ya uso la version vigente: no hay nada que actualizar.
    _crear_analisis(
        admin,
        usuario,
        documento_id,
        plantilla_v2["id"],
        plantilla_v2["version"],
    )

    respuesta = _pedir_reanalisis(cliente, usuario, documento_id)

    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["errors"][0]["codigo"] == "plantilla_sin_cambio"
    assert admin.filas("trabajos", {"documento_id": f"eq.{documento_id}"}) == []


def test_el_documento_de_otro_usuario_no_se_reanaliza(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """SP-10: el documento es del dueno, y el permiso se comprueba aqui."""
    propietario = usuario_de_prueba()
    otro = usuario_de_prueba()
    plantilla_v1 = _plantilla_activa(cliente, propietario)
    plantilla_vigente(propietario, plantilla_v1)
    documento_id = _crear_documento(admin, propietario, config_local)
    _crear_analisis(
        admin,
        propietario,
        documento_id,
        plantilla_v1["plantilla_id"],
        plantilla_v1["version"],
    )

    respuesta = _pedir_reanalisis(cliente, otro, documento_id)

    assert respuesta.status_code == 404, respuesta.text
    assert admin.filas("trabajos", {"documento_id": f"eq.{documento_id}"}) == []


def test_al_registrar_el_resultado_el_analisis_anterior_queda_en_el_historial(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """CA-02 y CA-11: el anterior se conserva y el nuevo queda vigente."""
    usuario = usuario_de_prueba()
    plantilla_v1 = _plantilla_activa(cliente, usuario)
    plantilla_v2 = plantilla_vigente(usuario, plantilla_v1)
    documento_id = _crear_documento(admin, usuario, config_local)
    analisis_anterior = _crear_analisis(
        admin,
        usuario,
        documento_id,
        plantilla_v1["plantilla_id"],
        plantilla_v1["version"],
        riesgos=[_riesgo("r-a"), _riesgo("r-d")],
    )

    respuesta = _enviar_analisis(
        cliente,
        usuario,
        documento_id,
        {"plantilla_id": plantilla_v2["id"], "version": 2},
        riesgos=[_riesgo("r-a"), _riesgo("r-c")],
    )

    assert respuesta.status_code == 201, respuesta.text

    vigente = admin.filas(
        "analisis_documentos",
        {"documento_id": f"eq.{documento_id}", "select": "*"},
    )
    assert len(vigente) == 1
    assert vigente[0]["documento_id"] == documento_id
    assert vigente[0]["plantilla_version"] == 2
    assert vigente[0]["plantilla_id"] == plantilla_v2["id"]

    historial = admin.filas(
        "analisis_historial",
        {"documento_id": f"eq.{documento_id}", "select": "*"},
    )
    assert len(historial) == 1
    assert historial[0]["plantilla_version"] == 1
    assert historial[0]["reemplazado_por"] == vigente[0]["id"]
    assert historial[0]["id"] != analisis_anterior


def test_el_reanalisis_actualiza_hallazgos_y_conserva_su_gestion(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """HU-13: la sincronizacion extraida no pisa decisiones humanas."""
    usuario = usuario_de_prueba(rol="analista")
    plantilla_v1 = _plantilla_activa(cliente, usuario)
    plantilla_v2 = plantilla_vigente(usuario, plantilla_v1)
    documento_id = _crear_documento(admin, usuario, config_local)
    analisis_id = _crear_analisis(
        admin,
        usuario,
        documento_id,
        plantilla_v1["plantilla_id"],
        plantilla_v1["version"],
        riesgos=[_riesgo("r-a"), _riesgo("r-d")],
    )
    riesgo_gestionado = admin.insertar(
        "riesgos",
        {
            "documento_id": documento_id,
            "analisis_id": analisis_id,
            "clave": "r-a",
            "titulo": "Hallazgo previo",
            "datos": {"servicio": "API anterior"},
            "estado": "en_remediacion",
            "responsable": "remediador@ejemplo.co",
            "notas": "Conservar esta gestion",
        },
    )
    riesgo_ausente = admin.insertar(
        "riesgos",
        {
            "documento_id": documento_id,
            "analisis_id": analisis_id,
            "clave": "r-d",
            "titulo": "Hallazgo que desaparecera",
            "datos": {},
            "estado": "cerrada",
            "notas": "Conservar cierre aunque desaparezca",
        },
    )

    nuevo = _riesgo("r-a", titulo="Hallazgo actualizado")
    respuesta = _enviar_analisis(
        cliente,
        usuario,
        documento_id,
        {"plantilla_id": plantilla_v2["id"], "version": 2},
        riesgos=[nuevo],
    )

    assert respuesta.status_code == 201, respuesta.text
    filas = admin.filas(
        "riesgos",
        {"documento_id": f"eq.{documento_id}", "select": "*"},
    )
    por_clave = {fila["clave"]: fila for fila in filas}
    actualizado = por_clave["r-a"]
    assert actualizado["id"] == riesgo_gestionado["id"]
    assert actualizado["titulo"] == "Hallazgo actualizado"
    assert actualizado["datos"] == {}
    assert actualizado["estado"] == "en_remediacion"
    assert actualizado["responsable"] == "remediador@ejemplo.co"
    assert actualizado["notas"] == "Conservar esta gestion"
    desaparecido = por_clave["r-d"]
    assert desaparecido["id"] == riesgo_ausente["id"]
    assert desaparecido["detectado_en_analisis"] is False
    assert desaparecido["estado"] == "cerrada"
    assert desaparecido["notas"] == "Conservar cierre aunque desaparezca"


def test_la_comparacion_dice_los_tres_grupos(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """CA-12: la comparacion es por riesgo, no solo un conteo."""
    usuario = usuario_de_prueba()
    plantilla_v1 = _plantilla_activa(cliente, usuario)
    plantilla_v2 = plantilla_vigente(usuario, plantilla_v1)
    documento_id = _crear_documento(admin, usuario, config_local)
    _crear_analisis(
        admin,
        usuario,
        documento_id,
        plantilla_v1["plantilla_id"],
        plantilla_v1["version"],
        riesgos=[_riesgo("r-a"), _riesgo("r-d")],
    )
    _enviar_analisis(
        cliente,
        usuario,
        documento_id,
        {"plantilla_id": plantilla_v2["id"], "version": 2},
        riesgos=[_riesgo("r-a"), _riesgo("r-c")],
    )

    respuesta = cliente.get(
        f"/api/v1/documentos/{documento_id}/comparacion",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()["data"]
    assert [riesgo["clave"] for riesgo in datos["persisten"]] == ["r-a"]
    assert [riesgo["clave"] for riesgo in datos["nuevos"]] == ["r-c"]
    assert [riesgo["clave"] for riesgo in datos["desaparecidos"]] == ["r-d"]
    assert datos["plantillas_distintas"] is True
    assert datos["advertencia_plantilla"]


def test_el_estado_del_reanalisis_dice_que_se_puede(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """CA-04: el estado es lo que la UI consulta para ofrecer la accion."""
    usuario = usuario_de_prueba()
    plantilla_v1 = _plantilla_activa(cliente, usuario)
    plantilla_vigente(usuario, plantilla_v1)
    documento_id = _crear_documento(admin, usuario, config_local)
    _crear_analisis(
        admin,
        usuario,
        documento_id,
        plantilla_v1["plantilla_id"],
        plantilla_v1["version"],
    )

    respuesta = cliente.get(
        f"/api/v1/documentos/{documento_id}/reanalisis",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()["data"]
    assert datos["se_puede_reanalizar"] is True
    assert datos["motivo"] is None
    assert datos["plantilla_version_activa"] == 2
    assert datos["plantilla_version_analisis"] == 1


def test_un_reanalisis_que_falla_deja_el_analisis_anterior_vigente(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    config_local: Config,
    plantilla_vigente,
) -> None:
    """SP-08 y CA-06: el reanálisis que falla a mitad deja el análisis anterior vigente."""
    usuario = usuario_de_prueba()
    plantilla_v1 = _plantilla_activa(cliente, usuario)
    # La version 2 pasa a ser la vigente: es lo que habilita el reanálisis.
    plantilla_vigente(usuario, plantilla_v1)
    documento_id = _crear_documento(admin, usuario, config_local)
    _crear_analisis(
        admin,
        usuario,
        documento_id,
        plantilla_v1["plantilla_id"],
        plantilla_v1["version"],
        riesgos=[_riesgo("r-a")],
    )

    respuesta = _pedir_reanalisis(cliente, usuario, documento_id)
    assert respuesta.status_code == 201, respuesta.text
    trabajo_id = respuesta.json()["data"]["trabajo_id"]

    # El motor se detiene a mitad: el cliente reporta el fallo.
    fallo_mensaje = "Analysis failed in the browser."
    fallo = cliente.post(
        f"/api/v1/trabajos/{trabajo_id}/progreso",
        json={"estado": "error", "progreso": 40, "error_mensaje": fallo_mensaje},
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert fallo.status_code == 200, fallo.text

    # El documento queda en `error`...
    documentos = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "estado"})
    assert documentos[0]["estado"] == "error"

    # ...y el análisis anterior sigue siendo el vigente: no se sobrescribió nada.
    vigente = admin.filas(
        "analisis_documentos",
        {"documento_id": f"eq.{documento_id}", "select": "*"},
    )
    assert len(vigente) == 1
    assert vigente[0]["plantilla_version"] == plantilla_v1["version"]
    assert vigente[0]["riesgos"][0]["clave"] == "r-a"

    # Y el reanálisis se puede reintentar: el documento en `error` no se、分析iza solo.
    reintento = _pedir_reanalisis(cliente, usuario, documento_id)
    assert reintento.status_code == 201, reintento.text
