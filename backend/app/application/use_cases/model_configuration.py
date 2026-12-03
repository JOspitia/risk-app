"""Use cases for AI engine configuration.

Three operations:

1. **Query** the effective configuration (or a specific scope).
2. **Save** configuration for a user or organization.
3. **Query the model catalog**.

Shared rules:

1. **The permission is checked in the use case**, not the router (`SKILL.md`
   9.1), and before any query (ADR-30).
2. **Precedence is `usuario > organizacion > default`** (CA-04). The response
   includes the source of each value in `origen_modelo` (CA-01, SP-07).
3. **The permission grants the scope, not the request body** (CE-04). The
   client requests a scope; the permission determines whether it is granted.
   Personal scope is the user's preference and does not require
   `configuracion.editar`: that permission governs the **team policy** (HU-04
   assumption 7, SP-01).
4. **Chunk size is calculated, not written** (CA-02, CE-01). A value sent by
   the client is ignored.
5. **Nothing is saved if any value is invalid**: the model is checked against
   the catalog, ranges are validated, and chunk size is derived **before**
   writing (SP-02, SP-04, SP-05, SP-06).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.model_configuration import (
    ConfiguracionMotorDTO,
    EngineModelDTO,
    GuardarConfiguracionMotorCommand,
)
from app.domain.entities.audit import AuditEvent
from app.domain.entities.model_configuration import (
    AmbitoConfiguracion,
    ConfiguracionMotor,
    ModoEjecucion,
    OrigenConfiguracion,
)
from app.domain.entities.model_engine import (
    MODELO_POR_DEFECTO,
    MODELO_SUGERIDO,
    EngineModel,
    modelos_del_catalogo,
)
from app.domain.errors import (
    InvalidConfigurationError,
    InvalidExecutionModeError,
    UnauthenticatedError,
)
from app.domain.ports.audit import AuditRepository
from app.domain.ports.model_configuration import ConfiguracionMotorRepository
from app.domain.services.model_configuration import (
    TOKENS_POR_PAGINA,
    TOKENS_RESERVADOS,
    calcular_paginas_por_bloque,
    validar_modelo,
    validar_solapamiento,
    validar_temperatura,
    validar_ventana_contexto,
)

# Permission to **view** the configuration. Granted to all three roles.
PERMISO_VER_CONFIGURACION = "model_configuration.view"

# Permission to **edit the organization policy**. Personal scope does not require
# it (HU-04, assumption 7).
PERMISO_EDITAR_CONFIGURACION = "model_configuration.edit"

ACCION_CONFIGURACION_GUARDADA = "model_configuration.saved"

# Scope read when the client does not request a specific one: apply the
# `user > organization > default` precedence.
AMBITO_EFECTIVO: Final = "efectivo"

# System defaults (SP-07). The default model is the strongest for structured
# extraction; a one-page overlap is the minimum that preserves data at the
# boundary between chunks.
TEMPERATURA_POR_DEFECTO = 0.10
OVERLAP_POR_DEFECTO = 1

# Parameters whose changes are audited (CA-10).
PARAMETROS_AUDITADOS = (
    "modelo",
    "modo_ejecucion",
    "ventana_contexto",
    "tamano_chunk_paginas",
    "overlap_paginas",
    "temperatura",
)


@dataclass(frozen=True)
class ConsultarConfiguracionMotor:
    """The effective engine configuration and its source."""

    configuration: ConfiguracionMotorRepository
    modelos_permitidos: tuple[str, ...] | None = None
    maximo_temperatura: float = 1.0

    async def execute(self, scope: str, ctx: AuditContext) -> ConfiguracionMotorDTO:
        """Return configuration for the requested scope.

        `efectivo` applies `usuario > organizacion > default` precedence.
        `usuario` and `organizacion` read **that** scope: the settings panel
        needs them to edit team policy without changing the personal
        preference.
        """
        ctx.require(PERMISO_VER_CONFIGURACION)
        user_id = _usuario_del_actor(ctx)
        organization_id = ctx.organization_id
        if organization_id is None:
            raise InvalidConfigurationError("The user does not belong to any organization")

        row, source = await _leer_ambito(
            self.configuration,
            scope,
            user_id,
            organization_id,
        )
        return _a_dto(row, source, self.modelos_permitidos)


@dataclass(frozen=True)
class GuardarConfiguracionMotor:
    """Save engine configuration for a scope."""

    configuration: ConfiguracionMotorRepository
    audit: AuditRepository
    modelos_permitidos: tuple[str, ...] | None = None
    maximo_temperatura: float = 1.0

    async def execute(
        self,
        cmd: GuardarConfiguracionMotorCommand,
        ctx: AuditContext,
    ) -> ConfiguracionMotorDTO:
        """Save configuration and return the **effective** values.

        Run **all validations before** writing: a 422 must not leave any
        saved changes (SP-02, SP-04, SP-05, SP-06).
        """
        # The actor belongs to an organization and can view the configuration.
        # Permission to **edit the team policy** is checked below, only for that
        # scope (SP-01, CE-04).
        ctx.require(PERMISO_VER_CONFIGURACION)
        user_id = _usuario_del_actor(ctx)
        organizacion_del_actor = ctx.organization_id
        if organizacion_del_actor is None:
            raise InvalidConfigurationError("The user does not belong to any organization")

        scope = _ambito_de(cmd.scope)

        # 1. The permission grants the scope (CE-04, SP-01). Personal scope is
        #    the user's own preference and does not require `model_configuration.edit`.
        if scope is AmbitoConfiguracion.ORGANIZACION:
            ctx.require(PERMISO_EDITAR_CONFIGURACION)
            organization_id = organizacion_del_actor
        else:
            organization_id = None

        # 2. Validate the model against the current catalog (SP-02, SP-08).
        catalogo = modelos_del_catalogo(self.modelos_permitidos)
        modelo = validar_modelo(cmd.modelo, catalogo)

        # 3. Execution mode: only the browser is supported in v1 (CA-11, CE-08).
        modo = _modo_de(cmd.modo_ejecucion)

        # 4. The context window belongs to the model (SP-06, EC-02).
        ventana = (
            cmd.ventana_contexto if cmd.ventana_contexto is not None else modelo.ventana_contexto
        )
        ventana = validar_ventana_contexto(ventana, modelo)

        # 5. Temperature (SP-04, EC-03, EC-06).
        temperatura = validar_temperatura(cmd.temperatura, self.maximo_temperatura)

        # 6. Chunk size is DERIVED (CA-02, CE-01). Ignore the client value:
        #    the stored value is calculated from the context window.
        tamano_chunk = calcular_paginas_por_bloque(
            ventana,
            TOKENS_RESERVADOS,
            TOKENS_POR_PAGINA,
        )

        # 7. Validate overlap against the derived chunk size (SP-05, EC-07).
        overlap = validar_solapamiento(cmd.overlap_paginas, tamano_chunk)

        # 8. Persist the configuration. `user_id` must come from the actor,
        #    never from the request body (CE-05).
        row = ConfiguracionMotor(
            user_id=user_id if scope is AmbitoConfiguracion.USUARIO else None,
            organization_id=organization_id,
            scope=scope,
            modelo=modelo.key,
            modo_ejecucion=modo,
            tamano_chunk_paginas=tamano_chunk,
            overlap_paginas=overlap,
            ventana_contexto=ventana,
            temperatura=temperatura,
        )

        # 9. Read the previous value for the audit log (CA-10).
        previous = await self._leer_anterior(scope, user_id, organization_id)

        await self.configuration.save(row)
        await self._registrar(previous, row, ctx)

        # 10. Read the effective configuration after the change.
        efectiva, source = await _leer_ambito(
            self.configuration,
            AMBITO_EFECTIVO,
            user_id,
            organizacion_del_actor,
        )
        return _a_dto(efectiva, source, self.modelos_permitidos)

    async def _leer_anterior(
        self,
        scope: AmbitoConfiguracion,
        user_id: UUID,
        organization_id: UUID | None,
    ) -> ConfiguracionMotor | None:
        """Return the row to be replaced, if one exists."""
        if scope is AmbitoConfiguracion.USUARIO:
            return await self.configuration.obtener_por_usuario(user_id)
        if organization_id is None:
            return None
        return await self.configuration.obtener_por_organizacion(organization_id)

    async def _registrar(
        self,
        previous: ConfiguracionMotor | None,
        new: ConfiguracionMotor,
        ctx: AuditContext,
    ) -> None:
        """Record the change in the audit log (CA-10).

        The entry records **which parameter** changed, **its previous value**,
        **its new value**, and the actor. The scope change is also audited
        because it determines who is affected by the next analysis.
        """
        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action=ACCION_CONFIGURACION_GUARDADA,
                entity="configuracion_motor",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                details={
                    "ambito": new.scope.value,
                    "parametros": _cambios(previous, new),
                },
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )


@dataclass(frozen=True)
class EliminarConfiguracionPersonal:
    """Delete the actor's personal configuration."""

    configuration: ConfiguracionMotorRepository
    modelos_permitidos: tuple[str, ...] | None = None

    async def execute(self, ctx: AuditContext) -> ConfiguracionMotorDTO:
        """Delete personal configuration and return the effective values.

        Deletion is **explicit**, not a silent fallback: after deletion, the
        organization configuration applies again (CA-04, EC-06).
        """
        ctx.require(PERMISO_VER_CONFIGURACION)
        user_id = _usuario_del_actor(ctx)
        organization_id = ctx.organization_id
        if organization_id is None:
            raise InvalidConfigurationError("The user does not belong to any organization")

        await self.configuration.eliminar_la_personal()

        efectiva, source = await _leer_ambito(
            self.configuration,
            AMBITO_EFECTIVO,
            user_id,
            organization_id,
        )
        return _a_dto(efectiva, source, self.modelos_permitidos)


@dataclass(frozen=True)
class ConsultarCatalogoModelos:
    """Return the model catalog available to the browser."""

    modelos_permitidos: tuple[str, ...] | None = None

    async def execute(self, ctx: AuditContext) -> list[EngineModelDTO]:
        """Return models in the current catalog.

        No database is needed: the catalog lives in the backend, which
        validates models and calculates values (SP-02, CA-02); the browser
        requests and displays it.
        """
        ctx.require(PERMISO_VER_CONFIGURACION)
        return [
            EngineModelDTO(
                key=modelo.key,
                name=modelo.name,
                ventana_contexto=modelo.ventana_contexto,
                vram_estimada_mb=modelo.vram_estimada_mb,
                requiere_shader_f16=modelo.requiere_shader_f16,
                modo_thinking=modelo.modo_thinking,
                recomendado_extraccion=modelo.recomendado_extraccion,
                nota=modelo.nota,
                proveedor=modelo.proveedor,
                status=modelo.status,
            )
            for modelo in modelos_del_catalogo(self.modelos_permitidos)
        ]


async def _leer_ambito(
    configuration: ConfiguracionMotorRepository,
    scope: str,
    user_id: UUID,
    organization_id: UUID,
) -> tuple[ConfiguracionMotor | None, OrigenConfiguracion]:
    """Return the requested scope's row and its source.

    Precedence is `usuario > organizacion > default` (CA-04): first the
    personal configuration, then the organization configuration, and finally
    system defaults with `origen_modelo = default` (SP-07).
    """
    if scope == AmbitoConfiguracion.USUARIO.value:
        row = await configuration.obtener_por_usuario(user_id)
        source = OrigenConfiguracion.USUARIO if row is not None else OrigenConfiguracion.DEFAULT
        return row, source

    if scope == AmbitoConfiguracion.ORGANIZACION.value:
        row = await configuration.obtener_por_organizacion(organization_id)
        source = (
            OrigenConfiguracion.ORGANIZACION if row is not None else OrigenConfiguracion.DEFAULT
        )
        return row, source

    row = await configuration.obtener_por_usuario(user_id)
    if row is not None:
        return row, OrigenConfiguracion.USUARIO

    row = await configuration.obtener_por_organizacion(organization_id)
    if row is not None:
        return row, OrigenConfiguracion.ORGANIZACION

    return None, OrigenConfiguracion.DEFAULT


def _a_dto(
    row: ConfiguracionMotor | None,
    source: OrigenConfiguracion,
    modelos_permitidos: tuple[str, ...] | None,
) -> ConfiguracionMotorDTO:
    """Map the row (or default values) to the response DTO."""
    catalogo = modelos_del_catalogo(modelos_permitidos)

    if row is None:
        modelo_defecto = _modelo_por_defecto(catalogo)
        return ConfiguracionMotorDTO(
            modelo=modelo_defecto.key,
            origen_modelo=source.value,
            modo_ejecucion=ModoEjecucion.NAVEGADOR_LOCAL.value,
            ventana_contexto=modelo_defecto.ventana_contexto,
            tamano_chunk_paginas=calcular_paginas_por_bloque(
                modelo_defecto.ventana_contexto,
                TOKENS_RESERVADOS,
                TOKENS_POR_PAGINA,
            ),
            tamano_chunk_paginas_calculado=True,
            overlap_paginas=OVERLAP_POR_DEFECTO,
            temperatura=TEMPERATURA_POR_DEFECTO,
            modelo_disponible=True,
            modelo_sugerido=MODELO_SUGERIDO,
            puede_usar_sugerido=_esta_en_catalogo(MODELO_SUGERIDO, catalogo),
        )

    return ConfiguracionMotorDTO(
        modelo=row.modelo,
        origen_modelo=source.value,
        modo_ejecucion=row.modo_ejecucion.value,
        ventana_contexto=row.ventana_contexto,
        tamano_chunk_paginas=row.tamano_chunk_paginas,
        tamano_chunk_paginas_calculado=True,
        overlap_paginas=row.overlap_paginas,
        temperatura=row.temperatura,
        # A model removed from the catalog remains **valid for reading**: mark
        # it `unavailable` and reject it only when saving (SP-08).
        modelo_disponible=_esta_en_catalogo(row.modelo, catalogo),
        modelo_sugerido=MODELO_SUGERIDO,
        puede_usar_sugerido=_esta_en_catalogo(MODELO_SUGERIDO, catalogo),
    )


def _modelo_por_defecto(catalogo: tuple[EngineModel, ...]) -> EngineModel:
    """Return the default model, or the first catalog model if it is absent.

    Filtering `MODELOS_DISPONIBLES` may exclude the default model. In that
    case, use the first model in the current catalog so the response never
    points to a model that cannot be saved.
    """
    for modelo in catalogo:
        if modelo.key == MODELO_POR_DEFECTO:
            return modelo
    if catalogo:
        return catalogo[0]
    raise InvalidConfigurationError(
        "El catalogo de modelos esta vacio: no hay ningun modelo que aplicar"
    )


def _esta_en_catalogo(key: str, catalogo: tuple[EngineModel, ...]) -> bool:
    """Return whether the model is still available in the current catalog."""
    return any(modelo.key == key for modelo in catalogo)


def _cambios(
    previous: ConfiguracionMotor | None,
    new: ConfiguracionMotor,
) -> list[dict[str, object]]:
    """Return changed parameters with their previous and new values.

    The audit log must answer: "which parameter, previous value, new value,
    and who changed it" (CA-10).
    """
    cambios: list[dict[str, object]] = []
    for parametro in PARAMETROS_AUDITADOS:
        valor_nuevo = getattr(new, parametro)
        valor_anterior = getattr(previous, parametro) if previous is not None else None
        if previous is not None and valor_anterior == valor_nuevo:
            continue
        cambios.append(
            {
                "parametro": parametro,
                "valor_anterior": _texto(valor_anterior),
                "valor_nuevo": _texto(valor_nuevo),
            }
        )
    return cambios


def _texto(value: object) -> object:
    """Return a parameter value in the format stored in the audit log."""
    if isinstance(value, ModoEjecucion):
        return value.value
    return value


def _usuario_del_actor(ctx: AuditContext) -> UUID:
    """Return the actor's ID.

    Configuration **always** belongs to the actor; the request body cannot
    change that (CE-05).
    """
    if ctx.user_id is None:
        raise UnauthenticatedError()
    return ctx.user_id


def _ambito_de(value: str) -> AmbitoConfiguracion:
    """Return the requested scope, or 422 if it is neither supported value."""
    try:
        return AmbitoConfiguracion(value)
    except ValueError as exc:
        raise InvalidConfigurationError(
            f"El ambito '{value}' no existe: es 'usuario' u 'organizacion'"
        ) from exc


def _modo_de(value: str) -> ModoEjecucion:
    """Return the execution mode, or 422 if it does not exist (CA-11, CE-08).

    In v1, the engine runs in the user's browser: there is no model server, so
    `servidor_python` does not describe a real mode.
    """
    try:
        return ModoEjecucion(value)
    except ValueError as exc:
        raise InvalidExecutionModeError(execution_mode=value) from exc
