"""Casos de uso de las plantillas de extraccion (HU-11).

Las reglas que comparten:

1. **El permiso se comprueba en el caso de uso**, no en el router
   (`SKILL.md` 9.1), y **antes** de consultar la fila (ADR-30): si falta el
   permiso, la respuesta es 403 sin haber consultado nada.
2. **La organizacion sale del contexto del actor**, nunca del cuerpo de la
   peticion (CE-04).
3. **La version y el `activa` los asigna el servidor**: si el cliente los
   manda, se ignoran (CE-01, CE-02).
4. **Editar no modifica: crea una version** (ADR-34, S2). La fila anterior
   queda intacta, con su `version` (CA-01).
5. **Nada se guarda si algo no es valido**: el esquema se valida contra el
   subconjunto que admite el motor y la instruccion se acota, **antes** de
   escribir (SP-03, SP-04, SP-05).

**Que plantilla es la activa.** Gana la de la organizacion; si la
organizacion no tiene ninguna, gana la **del sistema** (la de
`organizacion_id` nula), que es el respaldo de las organizaciones que todavia
no definieron la suya. Sin ninguna de las dos, no hay plantilla activa.

**La organizacion tapona al sistema** (HU-11, S10): si la organizacion tiene
plantilla y ninguna de sus versiones esta activa, el analisis falla con
**422** y **no** cae en silencio a la del sistema. Desactivar es una
operacion valida (SP-12, EC-06): lo que falla es el analisis posterior, con
un error que lo dice.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.application.dto.plantillas import (
    CambiarVersionPlantillaCommand,
    CrearPlantillaCommand,
    EditarPlantillaCommand,
    OpcionFiltroPlantillaDTO,
    PlantillaDetalleDTO,
    PlantillaResourceDTO,
    PlantillaVersionDTO,
)
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.errors import (
    NoEncontradoError,
    OperacionInvalidaError,
    PlantillaActivaInexistenteError,
    PlantillaDuplicadaError,
    PlantillaSinVersionActivaError,
    ProhibidoError,
)
from app.domain.ports.auditoria import AuditoriaRepository
from app.domain.ports.plantillas import PlantillaExtraccion, PlantillaRepository
from app.domain.services.validacion_esquema_plantilla import (
    validar_esquema_plantilla,
    validar_instruccion_plantilla,
)

# El permiso para **ver** las plantillas disponibles. Lo tienen los tres roles.
PERMISO_VER_PLANTILLAS = "plantillas.ver"

# El permiso para **editar** las plantillas: crear, versionar, activar y
# desactivar. Lo tiene **solo admin** (la matriz vive en datos).
PERMISO_EDITAR_PLANTILLAS = "plantillas.editar"

# Las acciones de la bitacora. El patron es `entidad.verb` (HU-11).
ACCION_PLANTILLA_CREADA = "plantilla.creada"
ACCION_PLANTILLA_VERSION_CREADA = "plantilla.version_creada"
ACCION_PLANTILLA_ACTIVADA = "plantilla.activada"
ACCION_PLANTILLA_DESACTIVADA = "plantilla.desactivada"

# La entidad en la bitacora.
ENTIDAD_PLANTILLA = "plantilla"


@dataclass(frozen=True)
class PlantillaActivaDTO:
    """La plantilla que el navegador usa para armar el prompt y el esquema."""

    plantilla_id: UUID
    version: int
    instruccion: str
    esquema: dict[str, Any]


@dataclass(frozen=True)
class ConsultarPlantillaActiva:
    """La plantilla activa de la organizacion del actor."""

    plantillas: PlantillaRepository

    async def ejecutar(self, ctx: AuditContext) -> PlantillaActivaDTO:
        """La plantilla activa, o 404 si la organizacion no tiene ninguna.

        Y 422 si la tiene pero **ninguna de sus versiones esta activa**: en
        ese caso el error lo dice, en vez de caer en silencio a la plantilla
        del sistema (HU-11, S10).
        """
        ctx.exige(PERMISO_VER_PLANTILLAS)
        organizacion_id = ctx.organizacion_id
        if organizacion_id is None:  # pragma: no cover - `ctx.exige` ya lo impide
            raise PlantillaActivaInexistenteError()

        visibles = await self.plantillas.listar_visibles()
        candidata = elegir_plantilla_activa(visibles, organizacion_id)
        if candidata is None:
            # Hay plantillas visibles pero ninguna con version activa: la
            # organizacion tapona al sistema y el analisis no puede seguir
            # (S10, SP-11, EC-06).
            if visibles:
                raise PlantillaSinVersionActivaError()
            raise PlantillaActivaInexistenteError()

        return PlantillaActivaDTO(
            plantilla_id=candidata.id,
            version=candidata.version,
            instruccion=candidata.instruccion,
            esquema=candidata.esquema,
        )


@dataclass(frozen=True)
class ListarPlantillas:
    """Las plantillas visibles para la organizacion del actor."""

    plantillas: PlantillaRepository

    async def ejecutar(self, ctx: AuditContext) -> list[PlantillaResourceDTO]:
        """Una entrada por plantilla, con su version y si esta activa.

        Las visibles son las de la organizacion del actor y las del sistema.
        Cada una dice de que organizacion es, para que la interfaz distinga
        las dos (EC-02) y para que la de la organizacion tenga prioridad en
        el selector.
        """
        ctx.exige(PERMISO_VER_PLANTILLAS)
        visibles = await self.plantillas.listar_visibles()
        return [_a_resource(plantilla) for plantilla in _por_identidad(visibles)]


@dataclass(frozen=True)
class ListarOpcionesFiltroPlantillas:
    """Versiones visibles para filtrar documentos por sus analisis."""

    plantillas: PlantillaRepository

    async def ejecutar(self, ctx: AuditContext) -> list[OpcionFiltroPlantillaDTO]:
        ctx.exige(PERMISO_VER_PLANTILLAS)
        visibles = await self.plantillas.listar_visibles()
        conteos = await self.plantillas.contar_analisis([fila.id for fila in visibles])
        ordenadas = sorted(visibles, key=lambda fila: (fila.nombre, fila.version))
        opciones = [
            OpcionFiltroPlantillaDTO(
                plantilla_id=fila.id,
                nombre=fila.nombre,
                version=fila.version,
                activa=fila.activa,
                es_del_sistema=fila.organizacion_id is None,
                analisis=conteos[fila.id],
            )
            for fila in ordenadas
            if conteos.get(fila.id, 0) > 0
        ]
        return opciones


@dataclass(frozen=True)
class ObtenerPlantilla:
    """El detalle de una plantilla: su historial de versiones."""

    plantillas: PlantillaRepository

    async def ejecutar(self, plantilla_id: UUID, ctx: AuditContext) -> PlantillaDetalleDTO:
        """La plantilla con sus versiones, de la mas nueva a la mas vieja.

        Por version se dice **cuantos analisis la usaron**: desactivar no
        borra los analisis, y el historial es la prueba (CA-07, S11).

        Si la plantilla no existe o no es visible: 404 (SP-06, SP-08). La
        respuesta no confirma que ese identificador exista en otra
        organizacion.
        """
        ctx.exige(PERMISO_VER_PLANTILLAS)
        visibles = await self.plantillas.listar_visibles()
        plantilla = _por_id(visibles, plantilla_id)
        if plantilla is None:
            raise NoEncontradoError("La plantilla no existe")

        versiones = sorted(
            _versiones_de(visibles, plantilla),
            key=lambda version: version.version,
            reverse=True,
        )
        conteos = await self.plantillas.contar_analisis([version.id for version in versiones])
        actual = _elegida(versiones)

        return PlantillaDetalleDTO(
            plantilla_id=actual.id,
            nombre=actual.nombre,
            version=actual.version,
            activa=actual.activa,
            organizacion_id=actual.organizacion_id,
            es_del_sistema=actual.organizacion_id is None,
            versiones=[
                PlantillaVersionDTO(
                    version=version.version,
                    activa=version.activa,
                    instruccion=version.instruccion,
                    esquema=version.esquema,
                    analisis=conteos.get(version.id, 0),
                    creado_en=version.creado_en,
                )
                for version in versiones
            ],
        )


@dataclass(frozen=True)
class CrearPlantilla:
    """Crea una plantilla: version 1, activa."""

    plantillas: PlantillaRepository
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        cmd: CrearPlantillaCommand,
        ctx: AuditContext,
    ) -> PlantillaResourceDTO:
        """Crea la plantilla y devuelve la version que se creo.

        El nombre es unico **por organizacion** (SP-09): si ya existe una
        plantilla con ese nombre, la respuesta es 409 y no se escribe nada.
        """
        ctx.exige(PERMISO_EDITAR_PLANTILLAS)
        organizacion_id = ctx.organizacion_id
        if organizacion_id is None:  # pragma: no cover - `ctx.exige` ya lo impide
            raise ProhibidoError("El usuario no pertenece a ninguna organizacion")

        nombre = cmd.nombre.strip()
        if not nombre:
            raise OperacionInvalidaError("El nombre de la plantilla es obligatorio")

        # Las validaciones van **antes** de escribir: un 422 no deja nada
        # guardado (SP-03, SP-04, SP-05).
        validar_instruccion_plantilla(cmd.instruccion)
        validar_esquema_plantilla(cmd.esquema)

        visibles = await self.plantillas.listar_visibles()
        if _nombre_ocupado(visibles, organizacion_id, nombre):
            raise PlantillaDuplicadaError(nombre)

        creada = await self.plantillas.crear(
            organizacion_id=organizacion_id,
            nombre=nombre,
            version=1,
            esquema=cmd.esquema,
            instruccion=cmd.instruccion,
        )

        await self.auditoria.registrar(
            _evento(
                ctx,
                accion=ACCION_PLANTILLA_CREADA,
                entidad_id=creada.id,
                detalles={"nombre": nombre, "version": creada.version},
            )
        )
        return _a_resource(creada)


@dataclass(frozen=True)
class EditarPlantilla:
    """Edita una plantilla creando una version nueva."""

    plantillas: PlantillaRepository
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        cmd: EditarPlantillaCommand,
        plantilla_id: UUID,
        ctx: AuditContext,
    ) -> PlantillaResourceDTO:
        """Crea la version nueva y devuelve la version que se creo.

        La version anterior queda **intacta** (CA-01): los analisis que la
        usaron siguen apuntando a ella.

        El nombre **no se cambia**: si el cuerpo trae uno, se ignora (S2).
        """
        ctx.exige(PERMISO_EDITAR_PLANTILLAS)
        plantilla = await self.plantillas.obtener_por_id(plantilla_id)
        if plantilla is None:
            raise NoEncontradoError("La plantilla no existe")
        if plantilla.organizacion_id is None:
            # La plantilla del sistema no se edita desde la interfaz (SP-07).
            raise ProhibidoError("Las plantillas del sistema no se editan desde la interfaz")

        # Las validaciones van **antes** de escribir: un 422 no deja nada
        # guardado (SP-03, SP-04, SP-05).
        validar_instruccion_plantilla(cmd.instruccion)
        validar_esquema_plantilla(cmd.esquema)

        visibles = await self.plantillas.listar_visibles()
        if _nombre_ocupado(
            visibles,
            plantilla.organizacion_id,
            plantilla.nombre,
            excepto=(plantilla.organizacion_id, plantilla.nombre),
        ):
            raise PlantillaDuplicadaError(plantilla.nombre)

        nueva = await self.plantillas.editar(
            plantilla_id=plantilla.id,
            esquema=cmd.esquema,
            instruccion=cmd.instruccion,
        )

        await self.auditoria.registrar(
            _evento(
                ctx,
                accion=ACCION_PLANTILLA_VERSION_CREADA,
                entidad_id=nueva.id,
                detalles={
                    "nombre": nueva.nombre,
                    "version": nueva.version,
                    "version_anterior": plantilla.version,
                },
            )
        )
        return _a_resource(nueva)


@dataclass(frozen=True)
class ActivarVersionPlantilla:
    """Activa una version concreta de una plantilla."""

    plantillas: PlantillaRepository
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        cmd: CambiarVersionPlantillaCommand,
        ctx: AuditContext,
    ) -> PlantillaResourceDTO:
        """Activa la version y desactiva la que estaba activa.

        Es una sola operacion atomica: el indice unico garantiza que no
        queden dos activas (S5, CA-03).
        """
        ctx.exige(PERMISO_EDITAR_PLANTILLAS)
        plantilla = await _plantilla_editable(self.plantillas, cmd.plantilla_id, cmd.version)

        activada = await self.plantillas.cambiar_version_activa(
            plantilla_id=plantilla.id,
            version=cmd.version,
            activar=True,
        )

        await self.auditoria.registrar(
            _evento(
                ctx,
                accion=ACCION_PLANTILLA_ACTIVADA,
                entidad_id=activada.id,
                detalles={"nombre": activada.nombre, "version": activada.version},
            )
        )
        return _a_resource(activada)


@dataclass(frozen=True)
class DesactivarVersionPlantilla:
    """Desactiva una version de una plantilla."""

    plantillas: PlantillaRepository
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        cmd: CambiarVersionPlantillaCommand,
        ctx: AuditContext,
    ) -> PlantillaResourceDTO:
        """Desactiva la version.

        Se **permite** dejar la plantilla sin ninguna version activa
        (EC-06): los analisis en curso usan la version que ya tenian en
        memoria, y los nuevos fallan con 422 explicito (SP-12).

        Desactivar una version que ya no esta activa no cambia nada.
        """
        ctx.exige(PERMISO_EDITAR_PLANTILLAS)
        plantilla = await _plantilla_editable(self.plantillas, cmd.plantilla_id, cmd.version)

        desactivada = await self.plantillas.cambiar_version_activa(
            plantilla_id=plantilla.id,
            version=cmd.version,
            activar=False,
        )

        await self.auditoria.registrar(
            _evento(
                ctx,
                accion=ACCION_PLANTILLA_DESACTIVADA,
                entidad_id=desactivada.id,
                detalles={"nombre": desactivada.nombre, "version": desactivada.version},
            )
        )
        return _a_resource(desactivada)


async def _plantilla_editable(
    plantillas: PlantillaRepository,
    plantilla_id: UUID,
    version: int,
) -> PlantillaExtraccion:
    """La plantilla que se va a tocar, o el error que corresponde.

    El orden es el de ADR-30: primero el permiso (ya comprobado en el caso
    de uso), despues la fila. Una plantilla que no existe o no es visible es
    404; una del sistema es 403 (SP-07, SP-08); una version que no existe
    es 404.
    """
    plantilla = await plantillas.obtener_por_id(plantilla_id)
    if plantilla is None:
        raise NoEncontradoError("La plantilla no existe")
    if plantilla.organizacion_id is None:
        raise ProhibidoError("Las plantillas del sistema no se editan desde la interfaz")
    visibles = await plantillas.listar_visibles()
    existe = any(
        candidate.version == version and candidate.organizacion_id == plantilla.organizacion_id
        for candidate in _versiones_de(visibles, plantilla)
    )
    if not existe:
        raise NoEncontradoError(f"La version {version} de la plantilla no existe")
    return plantilla


def elegir_plantilla_activa(
    candidatas: list[PlantillaExtraccion],
    organizacion_id: UUID,
) -> PlantillaExtraccion | None:
    """La plantilla activa de la organizacion, o `None` si no hay ninguna.

    La de la organizacion **tapona** la del sistema: si la organizacion
    tiene plantilla y ninguna de sus versiones esta activa, el resultado es
    `None` y **no** se cae en silencio a la del sistema (HU-11, S10).

    Dentro de cada grupo gana la version mas alta: cuando hay mas de una
    activa, la mas nueva es la que el navegador esta usando.
    """
    propias = [
        candidata for candidata in candidatas if candidata.organizacion_id == organizacion_id
    ]
    del_sistema = [candidata for candidata in candidatas if candidata.organizacion_id is None]
    for grupo in (propias, del_sistema):
        if not grupo:
            continue
        activas = [candidata for candidata in grupo if candidata.activa]
        if not activas:
            # Hay plantilla, pero ninguna version activa: el analisis falla
            # con 422 en vez de usar otra (S10, EC-06).
            return None
        return max(activas, key=lambda candidata: (candidata.version, str(candidata.id)))
    return None


def _por_identidad(visibles: list[PlantillaExtraccion]) -> list[PlantillaExtraccion]:
    """Una entrada por plantilla: las de la organizacion y las del sistema.

    La identidad de una plantilla es el par **(organizacion, nombre)** (S2):
    sus versiones son filas distintas, no plantillas distintas.
    """
    grupos: dict[tuple[UUID | None, str], list[PlantillaExtraccion]] = {}
    for plantilla in visibles:
        grupos.setdefault((plantilla.organizacion_id, plantilla.nombre), []).append(plantilla)
    elegidas = [_elegida(versiones) for versiones in grupos.values()]
    return sorted(
        elegidas,
        key=lambda plantilla: (
            plantilla.organizacion_id is None,
            plantilla.nombre,
            str(plantilla.id),
        ),
    )


def _elegida(versiones: list[PlantillaExtraccion]) -> PlantillaExtraccion:
    """La version que representa a la plantilla: la activa, o la mas nueva.

    Sin version activa, la plantilla sigue existiendo: se muestra la mas
    nueva y con `activa = false` (EC-06).
    """
    activas = [version for version in versiones if version.activa]
    candidatas = activas or versiones
    return max(candidatas, key=lambda version: (version.version, str(version.id)))


def _por_id(visibles: list[PlantillaExtraccion], plantilla_id: UUID) -> PlantillaExtraccion | None:
    """La version con ese identificador, o `None`."""
    for plantilla in visibles:
        if plantilla.id == plantilla_id:
            return plantilla
    return None


def _versiones_de(
    visibles: list[PlantillaExtraccion],
    plantilla: PlantillaExtraccion,
) -> list[PlantillaExtraccion]:
    """Las filas que son versiones de la misma plantilla."""
    return [
        version
        for version in visibles
        if version.organizacion_id == plantilla.organizacion_id
        and version.nombre == plantilla.nombre
    ]


def _nombre_ocupado(
    visibles: list[PlantillaExtraccion],
    organizacion_id: UUID | None,
    nombre: str,
    excepto: tuple[UUID | None, str] | None = None,
) -> bool:
    """True si otra plantilla de la organizacion ya tiene ese nombre.

    La identidad de una plantilla es **(organizacion, nombre)** (S2): dos
    plantillas de la misma organizacion no pueden llamarse igual, y la del
    sistema no cuenta porque es de otra organizacion (EC-02).

    `excepto` excluye una identidad: es la de la plantilla que se esta
    editando, que no puede entrar en conflicto consigo misma.
    """
    for plantilla in visibles:
        if plantilla.organizacion_id != organizacion_id:
            continue
        if plantilla.nombre != nombre:
            continue
        if excepto is not None and (plantilla.organizacion_id, plantilla.nombre) == excepto:
            continue
        return True
    return False


def _a_resource(plantilla: PlantillaExtraccion) -> PlantillaResourceDTO:
    """La fila de la plantilla al DTO de la respuesta."""
    return PlantillaResourceDTO(
        plantilla_id=plantilla.id,
        nombre=plantilla.nombre,
        version=plantilla.version,
        activa=plantilla.activa,
        organizacion_id=plantilla.organizacion_id,
        es_del_sistema=plantilla.organizacion_id is None,
        instruccion=plantilla.instruccion,
        esquema=plantilla.esquema,
    )


def _evento(
    ctx: AuditContext,
    *,
    accion: str,
    entidad_id: UUID,
    detalles: dict[str, object] | None = None,
) -> EventoAuditoria:
    """El evento de la bitacora de una escritura de plantilla."""
    return EventoAuditoria(
        actor=ctx.nombre or str(ctx.usuario_id),
        accion=accion,
        entidad=ENTIDAD_PLANTILLA,
        usuario_id=ctx.usuario_id,
        organizacion_id=ctx.organizacion_id,
        entidad_id=entidad_id,
        detalles=detalles,
        ip=ctx.ip,
        user_agent=ctx.user_agent,
    )
