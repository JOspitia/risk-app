"""Tests for AI engine configuration (HU-04).

One test per acceptance criterion and one per error path. When a criterion
and an error path describe **the same behavior**, one test covers both, as
shown here:

| Test | Covers |
|---|---|
| `test_sin_configuracion_devuelve_los_defaults` | CA-08, SP-07 |
| `test_la_configuracion_del_usuario_pisa_la_de_la_organizacion` | CA-01 |
| `test_el_tamano_de_bloque_es_el_derivado_y_no_el_del_cliente` | CA-02 |
| `test_una_ventana_incompatible_con_el_modelo_es_422` | CA-02, SP-06 |
| `test_un_modelo_inexistente_es_422_y_no_se_guarda_nada` | CA-03, SP-02 |
| `test_borrar_la_personal_deja_la_de_la_organizacion` | CA-04 |
| `test_el_ambito_de_organizacion_exige_permiso` | CA-05, SP-01 |
| `test_la_sugerencia_no_se_guarda_sola` | CA-06 |
| `test_un_modelo_que_no_cabe_en_el_equipo_se_guarda` | CA-07, SP-03 |
| `test_la_configuracion_guardada_se_aplica_sin_reiniciar` | CA-09 |
| `test_el_cambio_de_organizacion_queda_auditado` | CA-10 |
| `test_el_modo_servidor_no_existe` | CA-11 |
| `test_una_temperature_out_of_range_es_422` | SP-04 |
| `test_un_solapamiento_mayor_que_el_bloque_es_422` | SP-05 |
| `test_un_modelo_retirado_se_sigue_leyendo_pero_no_se_guarda` | SP-08 |
| `test_con_dos_organizaciones_se_usa_la_del_contexto_activo` | SP-09 |

The database is fake, but it is **not a repository mock**: it mocks the HTTP
transport. The repository, row mapping, and queries run for real against the
rows returned by the fake database.

The **browser-side** paths are tested in the frontend: detecting device
capability (WebGPU) and displaying the specific warning are unrelated to the
backend.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from .conftest import (
    MEMBRESIA_DE_PRUEBA,
    ORGANIZACION_ID,
    PERFIL_DE_PRUEBA,
    USUARIO_ID,
)

pytestmark = pytest.mark.unit

# The other recommended model for structured extraction.
MODELO_LIGERO = "Llama-3.2-3B-Instruct-q4f16_1-MLC"
MODELO_FUERTE = "Phi-4-mini-instruct-q4f16_1-MLC"
# The heaviest model in the catalog: estimated 3400 MB of VRAM.
MODELO_PESADO = "Qwen3-4B-q4f16_1-MLC"
# A model no longer in the catalog: it was removed in a newer version.
MODELO_RETIRADO = "modelo-retirado-q4f16_1-MLC"

OTRA_ORGANIZACION_ID = "c41a0000-0000-4000-8000-000000000002"


def _fila(
    *,
    ambito: str = "usuario",
    modelo: str = MODELO_LIGERO,
    user_id: str | None = None,
    organization_id: str | None = None,
    tamano_chunk_paginas: int = 3,
    overlap_paginas: int = 1,
    ventana_contexto: int = 4096,
    temperatura: float = 0.1,
) -> dict[str, Any]:
    """A `configuracion_motor` row as returned by the database."""
    return {
        "user_id": user_id if ambito == "usuario" else None,
        "organization_id": organization_id if ambito == "organizacion" else None,
        "scope": {"usuario": "user", "organizacion": "organization"}.get(
            ambito, ambito
        ),
        "model": modelo,
        "execution_mode": "browser_local",
        "chunk_size_pages": tamano_chunk_paginas,
        "overlap_pages": overlap_paginas,
        "context_window": ventana_contexto,
        "temperature": temperatura,
    }


def _cuerpo(**changes: Any) -> dict[str, Any]:
    """A save request body with the fields expected by the use case."""
    cuerpo: dict[str, Any] = {
        "scope": "user",
        "model": MODELO_LIGERO,
        "execution_mode": "browser_local",
        "context_window": 4096,
        "overlap_pages": 1,
        "temperature": 0.1,
    }
    nombres_publicos = {
        "ambito": "scope",
        "modelo": "model",
        "modo_ejecucion": "execution_mode",
        "ventana_contexto": "context_window",
        "overlap_paginas": "overlap_pages",
        "temperatura": "temperature",
        "tamano_chunk_paginas": "chunk_size_pages",
    }
    valores_publicos = {
        "ambito": {"usuario": "user", "organizacion": "organization"},
        "modo_ejecucion": {
            "navegador_local": "browser_local",
            "servidor_python": "server_python",
        },
    }
    cuerpo.update(
        {
            nombres_publicos.get(clave, clave): valores_publicos.get(clave, {}).get(
                valor, valor
            )
            for clave, valor in changes.items()
        }
    )
    return cuerpo


def _guardar(cliente: TestClient, token: str, **changes: Any) -> Any:
    """A configuration `PUT` request."""
    return cliente.put(
        "/api/v1/configuration/model",
        json=_cuerpo(**changes),
        headers={"Authorization": f"Bearer {token}"},
    )


def _consultar(
    cliente: TestClient,
    token: str,
    ambito: str | None = None,
) -> Any:
    """A `GET` request for the effective configuration or a specific scope."""
    scope = {"usuario": "user", "organizacion": "organization"}.get(ambito, ambito)
    params = {} if scope is None else {"scope": scope}
    return cliente.get(
        "/api/v1/configuration/model",
        params=params,
        headers={"Authorization": f"Bearer {token}"},
    )


class TestEffectiveConfiguration:
    """CA-01, CA-08, SP-07: what is returned and where it comes from."""

    def test_missing_configuration_returns_defaults(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-08 and SP-07: defaults with `origen_modelo = default`."""
        token = token_de_prueba()
        response = _consultar(cliente, token)

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["model"] == MODELO_FUERTE
        assert data["model_source"] == "default"
        assert data["execution_mode"] == "browser_local"
        assert data["context_window"] == 4096
        assert data["chunk_size_pages"] == 3
        assert data["chunk_size_pages_derived"] is True
        assert data["overlap_pages"] == 1
        assert data["temperature"] == 0.10
        assert base_de_datos.configuraciones == []

    def test_user_configuration_overrides_organization_configuration(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-01: the user configuration takes precedence, and the response
        identifies its source."""
        base_de_datos.configuraciones = [
            _fila(
                ambito="organizacion",
                modelo=MODELO_FUERTE,
                organization_id=ORGANIZACION_ID,
            ),
            _fila(ambito="usuario", modelo=MODELO_LIGERO, user_id=USUARIO_ID),
        ]

        response = _consultar(cliente, token_de_prueba())

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["model"] == MODELO_LIGERO
        assert data["model_source"] == "user"


class TestChunkSize:
    """CA-02: chunk size is calculated, not written by the client."""

    def test_chunk_size_is_derived_not_supplied_by_client(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-02: the client-provided value is ignored (CE-01)."""
        response = _guardar(
            cliente,
            token_de_prueba(),
            tamano_chunk_paginas=10,
        )

        assert response.status_code == 200
        assert response.json()["data"]["chunk_size_pages"] == 3
        guardada = base_de_datos.configuraciones[0]
        assert guardada["chunk_size_pages"] == 3

    def test_context_window_incompatible_with_model_returns_422(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-02 and SP-06: the context window cannot exceed the model's limit."""
        response = _guardar(cliente, token_de_prueba(), ventana_contexto=200_000)

        assert response.status_code == 422
        assert response.json()["errors"][0]["codigo"] == "invalid_context_window"
        assert base_de_datos.guardados_de_configuracion == []


class TestSaveValidation:
    """CA-03, SP-02, SP-04, SP-05, and CA-11: values that are not saved."""

    def test_missing_model_returns_422_without_saving(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-03 and SP-02: the model is validated against the closed list."""
        response = _guardar(cliente, token_de_prueba(), modelo="../../etc/passwd")

        assert response.status_code == 422
        assert response.json()["errors"][0]["codigo"] == "unknown_model"
        assert base_de_datos.guardados_de_configuracion == []

    def test_temperature_out_of_range_returns_422(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """SP-04: temperature is outside the allowed range."""
        response = _guardar(cliente, token_de_prueba(), temperatura=1.5)

        assert response.status_code == 422
        assert response.json()["errors"][0]["codigo"] == "temperature_out_of_range"
        assert base_de_datos.guardados_de_configuracion == []

    def test_overlap_larger_than_chunk_returns_422(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """SP-05: overlap must be smaller than the derived chunk size."""
        response = _guardar(cliente, token_de_prueba(), overlap_paginas=3)

        assert response.status_code == 422
        assert response.json()["errors"][0]["codigo"] == "invalid_overlap"
        assert base_de_datos.guardados_de_configuracion == []

    def test_server_mode_does_not_exist(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-11: `servidor_python` does not describe a real v1 mode."""
        response = _guardar(cliente, token_de_prueba(), modo_ejecucion="servidor_python")

        assert response.status_code == 422
        assert response.json()["errors"][0]["codigo"] == "invalid_execution_mode"
        assert base_de_datos.guardados_de_configuracion == []


class TestOrganizationScope:
    """CA-04, CA-05, SP-01, and SP-09: who can change what."""

    def test_organization_scope_requires_permission(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-05 and SP-01: without `model_configuration.edit`, return 403 and change nothing."""
        base_de_datos.permissions = [
            permiso
            for permiso in base_de_datos.permissions
            if permiso != "model_configuration.edit"
        ]
        base_de_datos.configuraciones = [
            _fila(ambito="usuario", modelo=MODELO_LIGERO, user_id=USUARIO_ID)
        ]

        response = _guardar(
            cliente,
            token_de_prueba(),
            ambito="organizacion",
            modelo=MODELO_PESADO,
        )

        assert response.status_code == 403
        assert response.json()["errors"][0]["codigo"] == "forbidden"
        assert base_de_datos.guardados_de_configuracion == []
        # Personal configuration is unaffected.
        assert base_de_datos.configuraciones[0]["model"] == MODELO_LIGERO

    def test_deleting_personal_configuration_preserves_organization_configuration(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-04: deleting the user setting makes the organization setting effective again."""
        base_de_datos.configuraciones = [
            _fila(
                ambito="organizacion",
                modelo=MODELO_FUERTE,
                organization_id=ORGANIZACION_ID,
            )
        ]
        token = token_de_prueba()
        assert _guardar(cliente, token).status_code == 200

        borrado = cliente.delete(
            "/api/v1/configuration/model",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert borrado.status_code == 200
        assert borrado.json()["data"]["model"] == MODELO_FUERTE
        assert borrado.json()["data"]["model_source"] == "organization"

        consulta = _consultar(cliente, token)
        assert consulta.json()["data"]["model"] == MODELO_FUERTE
        assert consulta.json()["data"]["model_source"] == "organization"

    def test_active_context_organization_is_used(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """SP-09: the active context's organization takes precedence."""
        # The effective organization comes from **membership** (ADR-33): the
        # audit context carries it, and it determines the scope.
        base_de_datos.membership = {
            **MEMBRESIA_DE_PRUEBA,
            "organization_id": OTRA_ORGANIZACION_ID,
        }
        base_de_datos.profile = {**PERFIL_DE_PRUEBA, "organization_id": OTRA_ORGANIZACION_ID}
        base_de_datos.configuraciones = [
            _fila(
                ambito="organizacion",
                modelo=MODELO_FUERTE,
                organization_id=ORGANIZACION_ID,
            ),
            _fila(
                ambito="organizacion",
                modelo=MODELO_LIGERO,
                organization_id=OTRA_ORGANIZACION_ID,
            ),
        ]

        response = _consultar(cliente, token_de_prueba())

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["model"] == MODELO_LIGERO
        assert data["model_source"] == "organization"


class TestSuggestionAndDevice:
    """CA-06, CA-07, and SP-03: model suggestions and device capability."""

    def test_suggestion_is_not_saved_automatically(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-06: the system suggests a model but does not save it automatically."""
        response = _consultar(cliente, token_de_prueba())

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["suggested_model"] != ""
    # Querying does not write: the user confirms the suggestion.
        assert base_de_datos.guardados_de_configuracion == []
        assert base_de_datos.configuraciones == []

    def test_model_that_does_not_fit_device_is_saved(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-07 and SP-03: device VRAM is a suggestion, not an error.

        Capability detection is approximate and runs in the browser: the
        backend cannot refuse to save a model because the device cannot run it.
        The interface displays the warning and estimate.
        """
        response = _guardar(cliente, token_de_prueba(), modelo=MODELO_PESADO)

        assert response.status_code == 200
        assert response.json()["data"]["model"] == MODELO_PESADO
        assert base_de_datos.configuraciones[0]["model"] == MODELO_PESADO


class TestSavedConfigurationAndAudit:
    """CA-09 and CA-10: changes apply without restarting and are audited."""

    def test_saved_configuration_applies_without_restart(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        """CA-09: the next read returns the updated values."""
        token = token_de_prueba()
        assert _guardar(cliente, token, modelo=MODELO_PESADO, temperatura=0.2).status_code == 200

        data = _consultar(cliente, token).json()["data"]

        assert data["model"] == MODELO_PESADO
        assert data["temperature"] == 0.2
        assert data["model_source"] == "user"

    def test_organization_change_is_audited(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-10: record the parameter, previous value, new value, and actor."""
        base_de_datos.configuraciones = [
            _fila(
                ambito="organizacion",
                modelo=MODELO_FUERTE,
                organization_id=ORGANIZACION_ID,
            )
        ]

        response = _guardar(
            cliente,
            token_de_prueba(),
            ambito="organizacion",
            modelo=MODELO_LIGERO,
        )

        assert response.status_code == 200
        assert len(base_de_datos.audit) == 1
        evento = base_de_datos.audit[0]
        assert evento["action"] == "model_configuration.saved"
        assert evento["user_id"] == USUARIO_ID
        assert evento["organization_id"] == ORGANIZACION_ID
        assert evento["details"]["ambito"] == "organizacion"
        changes = {cambio["parametro"]: cambio for cambio in evento["details"]["parametros"]}
        assert changes["modelo"]["valor_anterior"] == MODELO_FUERTE
        assert changes["modelo"]["valor_nuevo"] == MODELO_LIGERO


class TestRetiredModel:
    """SP-08: the retired model remains readable but cannot be saved again."""

    def test_retired_model_remains_readable_but_cannot_be_saved(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """SP-08: the saved configuration remains valid for reads."""
        base_de_datos.configuraciones = [
            _fila(ambito="usuario", modelo=MODELO_RETIRADO, user_id=USUARIO_ID)
        ]
        token = token_de_prueba()

        consulta = _consultar(cliente, token)

        assert consulta.status_code == 200
        assert consulta.json()["data"]["model"] == MODELO_RETIRADO
        assert consulta.json()["data"]["model_available"] is False

        guardado = _guardar(cliente, token, modelo=MODELO_RETIRADO)

        assert guardado.status_code == 422
        assert guardado.json()["errors"][0]["codigo"] == "unknown_model"
