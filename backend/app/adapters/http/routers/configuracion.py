"""Router de la configuracion del motor IA.

Lo que hay:

- `GET /api/v1/configuracion/motor`: la configuracion **efectiva**, con el
  origen de cada valor (CA-01). El parametro `ambito` lee un ambito
  concreto: `usuario` o `organizacion`. Sin el, aplica la precedencia
  `usuario > organizacion > default` (CA-04).
- `GET /api/v1/configuracion/motor/modelos`: el catalogo de modelos, con la
  VRAM estimada de cada uno. El navegador lo pide y lo muestra, y cruza esa
  lista con la capacidad que detecta en el equipo (CA-07).
- `PUT /api/v1/configuracion/motor`: guarda la configuracion, por usuario o
  por organizacion.

**El router no decide permisos.** Cada caso de uso comprueba el suyo, en el
caso de uso (`SKILL.md` 9.1). La organizacion es la del actor: la que pide
el `ambito` la concede el permiso (CE-04).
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
from app.adapters.http.schemas.configuracion_motor import (
    ConfiguracionMotorResource,
    GuardarConfiguracionMotorRequest,
    ModeloMotorResource,
)
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.configuracion_motor import (
    AMBITO_EFECTIVO,
    ConsultarCatalogoModelos,
    ConsultarConfiguracionMotor,
    EliminarConfiguracionPersonal,
    GuardarConfiguracionMotor,
)

router = APIRouter(prefix="/api/v1/configuracion", tags=["configuracion"])

# El ambito que se lee. `efectivo` aplica la precedencia; los otros dos leen
# ese ambito tal cual, que es lo que necesita el panel para editar la
# politica del equipo sin ensuciar la preferencia personal.
AmbitoLectura = Literal["efectivo", "usuario", "organizacion"]


@router.get("/motor", response_model=Respuesta[ConfiguracionMotorResource])
async def consultar_configuracion_motor(
    ambito: AmbitoLectura = AMBITO_EFECTIVO,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarConfiguracionMotor = Depends(caso_consultar_configuracion_motor),
) -> Respuesta[ConfiguracionMotorResource]:
    """La configuracion efectiva del motor.

    Sin configuracion guardada, devuelve los valores por defecto con
    `origen_modelo = default` (SP-07). Con las dos, gana la personal (CA-01).
    """
    configuracion = await caso.ejecutar(ambito, ctx)
    return Respuesta.ok(
        data=ConfiguracionMotorResource.from_model(configuracion),
        mensaje="Configuracion del motor consultada",
    )


@router.get("/motor/modelos", response_model=Respuesta[list[ModeloMotorResource]])
async def consultar_modelos(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarCatalogoModelos = Depends(caso_consultar_catalogo_modelos),
) -> Respuesta[list[ModeloMotorResource]]:
    """El catalogo de modelos que se pueden elegir.

    Lo pide el navegador y lo muestra. El modelo se valida **contra esta
    lista** cuando se guarda (SP-02), y el tamano de bloque se deriva de la
    ventana de contexto que cada modelo declara (CA-02).
    """
    modelos = await caso.ejecutar(ctx)
    return Respuesta.ok(
        data=[ModeloMotorResource.from_model(modelo) for modelo in modelos],
        mensaje="Catalogo de modelos consultado",
    )


@router.put("/motor", response_model=Respuesta[ConfiguracionMotorResource])
async def guardar_configuracion_motor(
    cmd: GuardarConfiguracionMotorRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: GuardarConfiguracionMotor = Depends(caso_guardar_configuracion_motor),
) -> Respuesta[ConfiguracionMotorResource]:
    """Guarda la configuracion del motor y devuelve la efectiva.

    El ambito personal es preferencia propia; el de la organizacion exige
    `configuracion.editar` (SP-01). El tamano de bloque se **deriva**: si
    el cliente lo manda, se ignora (CA-02).
    """
    configuracion = await caso.ejecutar(cmd.a_command(), ctx)
    return Respuesta.ok(
        data=ConfiguracionMotorResource.from_model(configuracion),
        mensaje="Configuracion del motor guardada",
    )


@router.delete("/motor", response_model=Respuesta[ConfiguracionMotorResource])
async def eliminar_configuracion_personal(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: EliminarConfiguracionPersonal = Depends(caso_eliminar_configuracion_personal),
) -> Respuesta[ConfiguracionMotorResource]:
    """Borra la configuracion personal y devuelve la que queda en vigor.

    El borrado es **explicito**: al borrar, vuelve a aplicar la de la
    organizacion, si la hay (CA-04, EC-06).
    """
    configuracion = await caso.ejecutar(ctx)
    return Respuesta.ok(
        data=ConfiguracionMotorResource.from_model(configuracion),
        mensaje="Configuracion personal borrada",
    )
