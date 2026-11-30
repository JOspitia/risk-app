"""Casos de uso: la configuracion del motor IA.

Tres operaciones:

1. **Consultar** la configuracion efectiva (o la de un ambito concreto).
2. **Guardar** la configuracion, por usuario o por organizacion.
3. **Consultar el catalogo** de modelos.

Las reglas que comparten:

1. **El permiso se comprueba en el caso de uso**, no en el router (`SKILL.md`
   9.1), y antes de consultar nada (ADR-30).
2. **La precedencia es `usuario > organizacion > default`** (CA-04). El origen
   de cada valor viaja en la respuesta: `origen_modelo` (CA-01, SP-07).
3. **El ambito lo concede el permiso, no el cuerpo** (CE-04). El cliente pide
   un ambito; el permiso decide si ese ambito se concede. El ambito personal
   es preferencia propia y no exige `configuracion.editar`: ese permiso es el
   de la **politica del equipo** (suposicion 7 de la HU-04, SP-01).
4. **El tamano de bloque se calcula, no se escribe** (CA-02, CE-01). Si el
   cliente lo manda, se ignora.
5. **Nada se guarda si algo no es valido**: el modelo se valida contra el
   catalogo, los rangos se comprueban y el tamano de bloque se deriva
   **antes** de escribir (SP-02, SP-04, SP-05, SP-06).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.application.dto.configuracion_motor import (
    ConfiguracionMotorDTO,
    GuardarConfiguracionMotorCommand,
    ModeloMotorDTO,
)
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.configuracion_motor import (
    AmbitoConfiguracion,
    ConfiguracionMotor,
    ModoEjecucion,
    OrigenConfiguracion,
)
from app.domain.entities.modelo_motor import (
    MODELO_POR_DEFECTO,
    MODELO_SUGERIDO,
    ModeloMotor,
    modelos_del_catalogo,
)
from app.domain.errors import (
    ConfiguracionInvalidaError,
    ModoEjecucionInvalidoError,
    NoAutenticadoError,
)
from app.domain.ports.auditoria import AuditoriaRepository
from app.domain.ports.configuracion_motor import ConfiguracionMotorRepository
from app.domain.services.configuracion_motor import (
    TOKENS_POR_PAGINA,
    TOKENS_RESERVADOS,
    calcular_paginas_por_bloque,
    validar_modelo,
    validar_solapamiento,
    validar_temperatura,
    validar_ventana_contexto,
)

# El permiso para **ver** la configuracion. Lo tienen los tres roles.
PERMISO_VER_CONFIGURACION = "configuracion.ver"

# El permiso para **editar la politica de la organizacion**. El ambito personal
# no lo exige (suposicion 7 de la HU-04).
PERMISO_EDITAR_CONFIGURACION = "configuracion.editar"

ACCION_CONFIGURACION_GUARDADA = "configuracion.motor.guardada"

# El ambito que se lee cuando el cliente no pide uno concreto: aplica la
# precedencia `usuario > organizacion > default`.
AMBITO_EFECTIVO: Final = "efectivo"

# Los valores por defecto del sistema (SP-07). El modelo por defecto es el
# mas fuerte para extraccion estructurada; el solapamiento de una pagina es
# el minimo que todavia protege el dato que cae justo en el corte entre dos
# bloques.
TEMPERATURA_POR_DEFECTO = 0.10
OVERLAP_POR_DEFECTO = 1

# Los parametros cuyos cambios se auditan (CA-10).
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
    """La configuracion efectiva del motor, con su origen."""

    configuracion: ConfiguracionMotorRepository
    modelos_permitidos: tuple[str, ...] | None = None
    maximo_temperatura: float = 1.0

    async def ejecutar(self, ambito: str, ctx: AuditContext) -> ConfiguracionMotorDTO:
        """La configuracion del ambito pedido.

        `efectivo` aplica la precedencia `usuario > organizacion > default`.
        `usuario` y `organizacion` leen **ese** ambito: son los que necesita
        el panel para editar la politica del equipo sin ensuciar la
        preferencia personal.
        """
        ctx.exige(PERMISO_VER_CONFIGURACION)
        usuario_id = _usuario_del_actor(ctx)
        organizacion_id = ctx.organizacion_id
        if organizacion_id is None:
            raise ConfiguracionInvalidaError("The user does not belong to any organization")

        fila, origen = await _leer_ambito(
            self.configuracion,
            ambito,
            usuario_id,
            organizacion_id,
        )
        return _a_dto(fila, origen, self.modelos_permitidos)


@dataclass(frozen=True)
class GuardarConfiguracionMotor:
    """Guarda la configuracion del motor en un ambito."""

    configuracion: ConfiguracionMotorRepository
    auditoria: AuditoriaRepository
    modelos_permitidos: tuple[str, ...] | None = None
    maximo_temperatura: float = 1.0

    async def ejecutar(
        self,
        cmd: GuardarConfiguracionMotorCommand,
        ctx: AuditContext,
    ) -> ConfiguracionMotorDTO:
        """Guarda la configuracion y devuelve la **efectiva**.

        Las validaciones van **todas antes** de escribir: un 422 no deja
        nada guardado (SP-02, SP-04, SP-05, SP-06).
        """
        # El actor pertenece a una organizacion y puede ver la configuracion.
        # El permiso de **editar la politica del equipo** se comprueba mas
        # abajo, y solo para ese ambito (SP-01, CE-04).
        ctx.exige(PERMISO_VER_CONFIGURACION)
        usuario_id = _usuario_del_actor(ctx)
        organizacion_del_actor = ctx.organizacion_id
        if organizacion_del_actor is None:
            raise ConfiguracionInvalidaError("The user does not belong to any organization")

        ambito = _ambito_de(cmd.ambito)

        # 1. El ambito lo concede el permiso (CE-04, SP-01). El personal es
        #    preferencia propia y no exige `configuracion.editar`.
        if ambito is AmbitoConfiguracion.ORGANIZACION:
            ctx.exige(PERMISO_EDITAR_CONFIGURACION)
            organizacion_id = organizacion_del_actor
        else:
            organizacion_id = None

        # 2. El modelo se valida contra el catalogo vigente (SP-02, SP-08).
        catalogo = modelos_del_catalogo(self.modelos_permitidos)
        modelo = validar_modelo(cmd.modelo, catalogo)

        # 3. El modo de ejecucion: en la v1 solo el navegador (CA-11, CE-08).
        modo = _modo_de(cmd.modo_ejecucion)

        # 4. La ventana de contexto pertenece al modelo (SP-06, EC-02).
        ventana = (
            cmd.ventana_contexto if cmd.ventana_contexto is not None else modelo.ventana_contexto
        )
        ventana = validar_ventana_contexto(ventana, modelo)

        # 5. La temperatura (SP-04, EC-03, EC-06).
        temperatura = validar_temperatura(cmd.temperatura, self.maximo_temperatura)

        # 6. El tamano de bloque es DERIVADO (CA-02, CE-01). Lo que mando el
        #    cliente se ignora: el valor guardado sale de la ventana.
        tamano_chunk = calcular_paginas_por_bloque(
            ventana,
            TOKENS_RESERVADOS,
            TOKENS_POR_PAGINA,
        )

        # 7. El solapamiento, contra el tamano derivado (SP-05, EC-07).
        overlap = validar_solapamiento(cmd.overlap_paginas, tamano_chunk)

        # 8. Lo que se guarda. El `usuario_id` es el del actor, nunca el que
        #    venga en el cuerpo (CE-05).
        fila = ConfiguracionMotor(
            usuario_id=usuario_id if ambito is AmbitoConfiguracion.USUARIO else None,
            organizacion_id=organizacion_id,
            ambito=ambito,
            modelo=modelo.clave,
            modo_ejecucion=modo,
            tamano_chunk_paginas=tamano_chunk,
            overlap_paginas=overlap,
            ventana_contexto=ventana,
            temperatura=temperatura,
        )

        # 9. El valor anterior, para la bitacora (CA-10).
        anterior = await self._leer_anterior(ambito, usuario_id, organizacion_id)

        await self.configuracion.guardar(fila)
        await self._registrar(anterior, fila, ctx)

        # 10. La configuracion efectiva despues del cambio.
        efectiva, origen = await _leer_ambito(
            self.configuracion,
            AMBITO_EFECTIVO,
            usuario_id,
            organizacion_del_actor,
        )
        return _a_dto(efectiva, origen, self.modelos_permitidos)

    async def _leer_anterior(
        self,
        ambito: AmbitoConfiguracion,
        usuario_id: UUID,
        organizacion_id: UUID | None,
    ) -> ConfiguracionMotor | None:
        """La fila que se va a reemplazar, si habia alguna."""
        if ambito is AmbitoConfiguracion.USUARIO:
            return await self.configuracion.obtener_por_usuario(usuario_id)
        if organizacion_id is None:
            return None
        return await self.configuracion.obtener_por_organizacion(organizacion_id)

    async def _registrar(
        self,
        anterior: ConfiguracionMotor | None,
        nueva: ConfiguracionMotor,
        ctx: AuditContext,
    ) -> None:
        """Deja el cambio en la bitacora (CA-10).

        La entrada dice **que parametro** cambio, **que valor** tenia y **que
        valor** tiene ahora, con el actor. El cambio de ambito tambien queda
        auditado: es el que decide a quien afecta el analisis siguiente.
        """
        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion=ACCION_CONFIGURACION_GUARDADA,
                entidad="configuracion_motor",
                usuario_id=ctx.usuario_id,
                organizacion_id=ctx.organizacion_id,
                detalles={
                    "ambito": nueva.ambito.value,
                    "parametros": _cambios(anterior, nueva),
                },
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )


@dataclass(frozen=True)
class EliminarConfiguracionPersonal:
    """Borra la configuracion personal del actor."""

    configuracion: ConfiguracionMotorRepository
    modelos_permitidos: tuple[str, ...] | None = None

    async def ejecutar(self, ctx: AuditContext) -> ConfiguracionMotorDTO:
        """Borra la configuracion personal y devuelve la efectiva.

        El borrado es **explicito**, no un fallback silencioso: al borrar,
        vuelve a aplicar la de la organizacion (CA-04, EC-06).
        """
        ctx.exige(PERMISO_VER_CONFIGURACION)
        usuario_id = _usuario_del_actor(ctx)
        organizacion_id = ctx.organizacion_id
        if organizacion_id is None:
            raise ConfiguracionInvalidaError("The user does not belong to any organization")

        await self.configuracion.eliminar_la_personal()

        efectiva, origen = await _leer_ambito(
            self.configuracion,
            AMBITO_EFECTIVO,
            usuario_id,
            organizacion_id,
        )
        return _a_dto(efectiva, origen, self.modelos_permitidos)


@dataclass(frozen=True)
class ConsultarCatalogoModelos:
    """El catalogo de modelos que el navegador puede ofrecer."""

    modelos_permitidos: tuple[str, ...] | None = None

    async def ejecutar(self, ctx: AuditContext) -> list[ModeloMotorDTO]:
        """Los modelos del catalogo vigente.

        No necesita base de datos: el catalogo vive en el backend porque es
        quien valida y quien calcula (SP-02, CA-02), y el navegador lo pide
        y lo muestra.
        """
        ctx.exige(PERMISO_VER_CONFIGURACION)
        return [
            ModeloMotorDTO(
                clave=modelo.clave,
                nombre=modelo.nombre,
                ventana_contexto=modelo.ventana_contexto,
                vram_estimada_mb=modelo.vram_estimada_mb,
                requiere_shader_f16=modelo.requiere_shader_f16,
                modo_thinking=modelo.modo_thinking,
                recomendado_extraccion=modelo.recomendado_extraccion,
                nota=modelo.nota,
                proveedor=modelo.proveedor,
                estado=modelo.estado,
            )
            for modelo in modelos_del_catalogo(self.modelos_permitidos)
        ]


async def _leer_ambito(
    configuracion: ConfiguracionMotorRepository,
    ambito: str,
    usuario_id: UUID,
    organizacion_id: UUID,
) -> tuple[ConfiguracionMotor | None, OrigenConfiguracion]:
    """La fila del ambito pedido, y de donde sale.

    La precedencia es `usuario > organizacion > default` (CA-04): primero la
    personal, despues la de la organizacion, y si no hay ninguna, los
    valores por defecto con `origen_modelo = default` (SP-07).
    """
    if ambito == AmbitoConfiguracion.USUARIO.value:
        fila = await configuracion.obtener_por_usuario(usuario_id)
        origen = OrigenConfiguracion.USUARIO if fila is not None else OrigenConfiguracion.DEFAULT
        return fila, origen

    if ambito == AmbitoConfiguracion.ORGANIZACION.value:
        fila = await configuracion.obtener_por_organizacion(organizacion_id)
        origen = (
            OrigenConfiguracion.ORGANIZACION if fila is not None else OrigenConfiguracion.DEFAULT
        )
        return fila, origen

    fila = await configuracion.obtener_por_usuario(usuario_id)
    if fila is not None:
        return fila, OrigenConfiguracion.USUARIO

    fila = await configuracion.obtener_por_organizacion(organizacion_id)
    if fila is not None:
        return fila, OrigenConfiguracion.ORGANIZACION

    return None, OrigenConfiguracion.DEFAULT


def _a_dto(
    fila: ConfiguracionMotor | None,
    origen: OrigenConfiguracion,
    modelos_permitidos: tuple[str, ...] | None,
) -> ConfiguracionMotorDTO:
    """La fila (o los valores por defecto) al DTO de la respuesta."""
    catalogo = modelos_del_catalogo(modelos_permitidos)

    if fila is None:
        modelo_defecto = _modelo_por_defecto(catalogo)
        return ConfiguracionMotorDTO(
            modelo=modelo_defecto.clave,
            origen_modelo=origen.value,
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
        modelo=fila.modelo,
        origen_modelo=origen.value,
        modo_ejecucion=fila.modo_ejecucion.value,
        ventana_contexto=fila.ventana_contexto,
        tamano_chunk_paginas=fila.tamano_chunk_paginas,
        tamano_chunk_paginas_calculado=True,
        overlap_paginas=fila.overlap_paginas,
        temperatura=fila.temperatura,
        # Un modelo que se retiro del catalogo sigue siendo **valido para
        # leer**: se marca `no_disponible` y solo se rechaza al guardar
        # (SP-08).
        modelo_disponible=_esta_en_catalogo(fila.modelo, catalogo),
        modelo_sugerido=MODELO_SUGERIDO,
        puede_usar_sugerido=_esta_en_catalogo(MODELO_SUGERIDO, catalogo),
    )


def _modelo_por_defecto(catalogo: tuple[ModeloMotor, ...]) -> ModeloMotor:
    """El modelo por defecto, o el primero del catalogo si no esta.

    El recorte de `MODELOS_DISPONIBLES` puede dejar fuera al modelo por
    defecto: en ese caso se usa el primero del catalogo vigente, para que la
    respuesta nunca senale un modelo que no se puede guardar.
    """
    for modelo in catalogo:
        if modelo.clave == MODELO_POR_DEFECTO:
            return modelo
    if catalogo:
        return catalogo[0]
    raise ConfiguracionInvalidaError(
        "El catalogo de modelos esta vacio: no hay ningun modelo que aplicar"
    )


def _esta_en_catalogo(clave: str, catalogo: tuple[ModeloMotor, ...]) -> bool:
    """True si el modelo sigue disponible en el catalogo vigente."""
    return any(modelo.clave == clave for modelo in catalogo)


def _cambios(
    anterior: ConfiguracionMotor | None,
    nueva: ConfiguracionMotor,
) -> list[dict[str, object]]:
    """Los parametros que cambiaron, con el valor anterior y el nuevo.

    Es lo que la bitacora tiene que poder responder: "que parametro, que
    valor anterior, que valor nuevo y quien" (CA-10).
    """
    cambios: list[dict[str, object]] = []
    for parametro in PARAMETROS_AUDITADOS:
        valor_nuevo = getattr(nueva, parametro)
        valor_anterior = getattr(anterior, parametro) if anterior is not None else None
        if anterior is not None and valor_anterior == valor_nuevo:
            continue
        cambios.append(
            {
                "parametro": parametro,
                "valor_anterior": _texto(valor_anterior),
                "valor_nuevo": _texto(valor_nuevo),
            }
        )
    return cambios


def _texto(valor: object) -> object:
    """El valor de un parametro, como lo guarda la bitacora."""
    if isinstance(valor, ModoEjecucion):
        return valor.value
    return valor


def _usuario_del_actor(ctx: AuditContext) -> UUID:
    """El id del actor.

    La configuracion **siempre** es del actor: el cuerpo de la peticion no
    puede cambiarlo (CE-05).
    """
    if ctx.usuario_id is None:
        raise NoAutenticadoError()
    return ctx.usuario_id


def _ambito_de(valor: str) -> AmbitoConfiguracion:
    """El ambito pedido, o 422 si no es uno de los dos."""
    try:
        return AmbitoConfiguracion(valor)
    except ValueError as exc:
        raise ConfiguracionInvalidaError(
            f"El ambito '{valor}' no existe: es 'usuario' u 'organizacion'"
        ) from exc


def _modo_de(valor: str) -> ModoEjecucion:
    """El modo de ejecucion, o 422 si no existe (CA-11, CE-08).

    En la v1 el motor corre en el navegador del usuario: no hay servidor de
    modelos, asi que `servidor_python` no describe nada real.
    """
    try:
        return ModoEjecucion(valor)
    except ValueError as exc:
        raise ModoEjecucionInvalidoError(valor=valor) from exc
