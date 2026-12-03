"""Router for AI engine configuration.

Available endpoints:

- `GET /api/v1/configuration/model`: the **effective** configuration and the
  source of each value (CA-01). The `scope` parameter reads a specific scope:
  `usuario` or `organizacion`. Without it, precedence is
  `usuario > organizacion > default` (CA-04).
- `GET /api/v1/configuration/models`: the model catalog, including estimated
  VRAM. The browser requests and displays it, then compares it with device
  capacity (CA-07).
- `PUT /api/v1/configuration/model`: save configuration for a user or
  organization.

**The router does not decide permissions.** Each use case checks its own
permission (`SKILL.md` 9.1). The organization comes from the actor; the
permission grants the requested `scope` (CE-04).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends

from app.adapters.http.deps import (
    caso_consultar_catalogo_modelos,
    caso_consultar_configuracion_motor,
    caso_eliminar_configuracion_personal,
    caso_guardar_configuracion_motor,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.model_configuration import (
    ConfiguracionMotorResource,
    EngineModelResource,
    GuardarConfiguracionMotorRequest,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.model_configuration import (
    AMBITO_EFECTIVO,
    ConsultarCatalogoModelos,
    ConsultarConfiguracionMotor,
    EliminarConfiguracionPersonal,
    GuardarConfiguracionMotor,
)

router = APIRouter(prefix="/api/v1/configuration", tags=["configuration"])

# The scope to read. `effective` applies precedence; the other two read that
# scope as-is, allowing the settings panel to edit the team policy without
# changing the user's personal preference.
AmbitoLectura = Literal["effective", "user", "organization"]


@router.get("/model", response_model=Respuesta[ConfiguracionMotorResource])
async def consultar_configuracion_motor(
    scope: AmbitoLectura = "effective",
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarConfiguracionMotor = Depends(caso_consultar_configuracion_motor),
) -> Respuesta[ConfiguracionMotorResource]:
    """Return the effective engine configuration.

    If no configuration is saved, return defaults with `origen_modelo = default`
    (SP-07). If both exist, personal configuration takes precedence (CA-01).
    """
    ambito_interno = {
        "effective": AMBITO_EFECTIVO,
        "user": "usuario",
        "organization": "organizacion",
    }[scope]
    configuration = await caso.execute(ambito_interno, ctx)
    return Respuesta.ok(
        data=ConfiguracionMotorResource.from_model(configuration),
        message="Model configuration retrieved",
    )


@router.get("/models", response_model=Respuesta[list[EngineModelResource]])
async def consultar_modelos(
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarCatalogoModelos = Depends(caso_consultar_catalogo_modelos),
) -> Respuesta[list[EngineModelResource]]:
    """Return the available model catalog.

    The browser requests and displays it. Models are validated **against this
    list** when saved (SP-02), and chunk size is derived from each model's
    declared context window (CA-02).
    """
    modelos = await caso.execute(ctx)
    return Respuesta.ok(
        data=[EngineModelResource.from_model(modelo) for modelo in modelos],
        message="Model catalog retrieved",
    )


@router.put("/model", response_model=Respuesta[ConfiguracionMotorResource])
async def guardar_configuracion_motor(
    cmd: GuardarConfiguracionMotorRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: GuardarConfiguracionMotor = Depends(caso_guardar_configuracion_motor),
) -> Respuesta[ConfiguracionMotorResource]:
    """Save engine configuration and return the effective values.

    Personal scope is the user's preference; organization scope requires
    `configuracion.editar` (SP-01). Chunk size is **derived**: a value sent by
    the client is ignored (CA-02).
    """
    configuration = await caso.execute(cmd.to_command(), ctx)
    return Respuesta.ok(
        data=ConfiguracionMotorResource.from_model(configuration),
        message="Model configuration saved",
    )


@router.delete("/model", response_model=Respuesta[ConfiguracionMotorResource])
async def eliminar_configuracion_personal(
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: EliminarConfiguracionPersonal = Depends(caso_eliminar_configuracion_personal),
) -> Respuesta[ConfiguracionMotorResource]:
    """Delete personal configuration and return the configuration now in effect.

    Deletion is **explicit**: the organization configuration applies again, if
    one exists (CA-04, EC-06).
    """
    configuration = await caso.execute(ctx)
    return Respuesta.ok(
        data=ConfiguracionMotorResource.from_model(configuration),
        message="Personal configuration deleted",
    )
