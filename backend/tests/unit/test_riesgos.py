from uuid import UUID

import pytest

from app.adapters.http.routers.riesgos import _nombre_archivo_informe, _valor_csv
from app.application.audit.contexto import AuditContext
from app.application.dto.riesgos import GestionRiesgoCommand, PentestCommand
from app.application.use_cases.riesgos import (
    ActualizarPentest,
    ActualizarRiesgo,
    GenerarInformeRiesgos,
    ListarRiesgos,
    ObtenerResumenRiesgos,
)
from app.domain.errors import OperacionInvalidaError, ProhibidoError
from app.domain.services.permisos import Permisos

USUARIO_ID = UUID("00000000-0000-0000-0000-000000000001")
ORG_ID = UUID("00000000-0000-0000-0000-000000000002")
RIESGO_ID = UUID("00000000-0000-0000-0000-000000000003")


def contexto(*permisos: str) -> AuditContext:
    return AuditContext(
        usuario_id=USUARIO_ID,
        organizacion_id=ORG_ID,
        permisos=Permisos(permisos),
    )


def riesgo(
    *,
    estado: str = "abierta",
    fecha_objetivo: str | None = None,
    decision: str | None = None,
    decision_fecha: str | None = None,
    datos: dict | None = None,
) -> dict:
    return {
        "id": str(RIESGO_ID),
        "documento_id": "00000000-0000-0000-0000-000000000004",
        "analisis_id": None,
        "clave": "r-abc123",
        "titulo": "Hallazgo de prueba",
        "descripcion": None,
        "confianza": "alta",
        "evidencia": None,
        "datos": datos or {},
        "detectado_en_analisis": True,
        "estado": estado,
        "responsable": None,
        "fecha_objetivo": fecha_objetivo,
        "decision": decision,
        "decision_fecha": decision_fecha,
        "notas": None,
        "creado_en": "2026-11-29T10:00:00Z",
        "actualizado_en": "2026-11-29T10:00:00Z",
        "documentos": {
            "nombre_archivo": "informe.pdf",
            "servicio": "Billing API",
            "version_servicio": "2.1",
            "nombre_evaluacion": "External pentest",
            "owner_defecto_nombre": "Security team",
            "fecha_vencimiento": "2026-12-12",
        },
    }


class RiesgosFalsos:
    def __init__(self, filas: list[dict] | None = None) -> None:
        self.filas = filas or []
        self.consultas = 0
        self.filtros: dict = {}
        self.cambios: dict | None = None
        self.pentest_cambios: dict | None = None
        self.pentest = {
            "servicio": "Billing API",
            "version_servicio": "2.1",
            "nombre_evaluacion": "External pentest",
            "owner_defecto_nombre": "Security team",
            "owner_defecto_email": "security@example.test",
            "fecha_reporte": None,
            "fecha_vencimiento": "2026-12-12",
        }

    async def listar(self, filtros: dict, pagina: int, tamano: int):
        self.consultas += 1
        self.filtros = filtros
        return self.filas, len(self.filas)

    async def listar_todos(self, filtros: dict):
        self.consultas += 1
        return self.filas

    async def obtener(self, riesgo_id: UUID):
        return self.filas[0] if self.filas else None

    async def actualizar_pentest(self, documento_id: UUID, cambios: dict):
        self.pentest_cambios = cambios
        self.pentest = {**self.pentest, **cambios}
        return self.pentest

    async def historial(self, riesgo_id: UUID):
        return []

    async def seguimientos_desde(self, riesgo_ids: list[UUID], desde: str):
        return {}

    async def actualizar(self, riesgo_id: UUID, cambios: dict, actor_id: UUID):
        self.cambios = cambios
        return {**self.filas[0], **cambios}

    async def registrar_seguimiento(self, riesgo_id: UUID, nota: str, actor_id: UUID):
        return {
            "id": str(RIESGO_ID),
            "usuario_id": str(actor_id),
            "tipo": "seguimiento",
            "nota": nota,
            "estado_anterior": None,
            "estado_nuevo": None,
            "creado_en": "2026-11-29T10:00:00Z",
        }


@pytest.mark.asyncio
async def test_listar_riesgos_exige_permiso_antes_de_consultar() -> None:
    repo = RiesgosFalsos([riesgo()])
    with pytest.raises(ProhibidoError):
        await ListarRiesgos(repo).ejecutar(contexto("riesgos.editar"))
    assert repo.consultas == 0


@pytest.mark.asyncio
async def test_listar_filtra_por_estado_servicio_y_busqueda() -> None:
    fila = riesgo(datos={"version_servicio": None})
    fila["documentos"]["servicio"] = "Billing API"
    repo = RiesgosFalsos([fila])
    pagina = await ListarRiesgos(repo).ejecutar(
        contexto("documentos.ver"),
        busqueda="C.1",
        estado="abierta",
        servicio="Billing API",
        pagina=2,
        tamano=500,
    )
    assert pagina.total == 1
    assert pagina.pagina == 2
    assert pagina.tamano == 100
    assert pagina.datos[0].documento_nombre == "informe.pdf"
    assert "datos->>codigo.ilike.*C.1*" in repo.filtros["or"]
    assert repo.filtros["documentos.servicio"] == "eq.Billing API"


@pytest.mark.asyncio
async def test_actualizar_riesgo_valida_antes_de_persistir() -> None:
    repo = RiesgosFalsos([riesgo()])
    cmd = GestionRiesgoCommand(
        estado="cerrada",
        responsable=None,
        fecha_objetivo=None,
        decision=None,
        decision_fecha=None,
        notas=None,
        nota_historial=None,
    )
    with pytest.raises(OperacionInvalidaError, match="closure validation"):
        await ActualizarRiesgo(repo).ejecutar(RIESGO_ID, cmd, contexto("riesgos.editar"))
    assert repo.cambios is None


@pytest.mark.asyncio
async def test_actualizar_pentest_actualiza_owner_y_normaliza_correo() -> None:
    repo = RiesgosFalsos()
    cmd = PentestCommand(
        servicio=" Billing API ",
        version_servicio=" 2.2 ",
        nombre_evaluacion=" External retest ",
        owner_defecto_nombre=" New owner ",
        owner_defecto_email=" NEW.OWNER@EXAMPLE.TEST ",
        fecha_reporte=None,
        fecha_vencimiento=None,
    )

    resultado = await ActualizarPentest(repo).ejecutar(RIESGO_ID, cmd, contexto("riesgos.editar"))

    assert resultado.owner_defecto_nombre == "New owner"
    assert resultado.owner_defecto_email == "new.owner@example.test"
    assert repo.pentest_cambios is not None
    assert repo.pentest_cambios["fecha_vencimiento"] is None


@pytest.mark.asyncio
async def test_actualizar_pentest_requiere_permiso_antes_de_persistir() -> None:
    repo = RiesgosFalsos()
    cmd = PentestCommand(
        servicio="Billing API",
        version_servicio="2.1",
        nombre_evaluacion="External pentest",
        owner_defecto_nombre="Security team",
        owner_defecto_email="security@example.test",
        fecha_reporte=None,
        fecha_vencimiento=None,
    )
    with pytest.raises(ProhibidoError):
        await ActualizarPentest(repo).ejecutar(RIESGO_ID, cmd, contexto("documentos.ver"))
    assert repo.pentest_cambios is None


@pytest.mark.asyncio
async def test_resumen_cuenta_vencidos_y_orden_atencion() -> None:
    vencido = riesgo(estado="en_remediacion", fecha_objetivo="2026-11-01")
    vigente = riesgo(estado="aceptada", decision="aceptacion", decision_fecha="2099-01-01")
    vigente["id"] = "00000000-0000-0000-0000-000000000005"
    repo = RiesgosFalsos([vencido, vigente])
    resumen = await ObtenerResumenRiesgos(repo).ejecutar(contexto("documentos.ver"))
    assert resumen.abiertos == 2
    assert resumen.vencidos == 1
    assert resumen.aceptaciones_vigentes == 1
    assert resumen.requieren_atencion[0].id == RIESGO_ID
    assert resumen.por_estado["en_remediacion"] == 1
    assert len(resumen.por_pentest) == 1
    assert resumen.por_pentest[0].documento_id == UUID("00000000-0000-0000-0000-000000000004")
    assert resumen.por_pentest[0].total_vulnerabilidades == 2


@pytest.mark.asyncio
async def test_informe_general_agrupa_por_documento_y_detallado_no_expone_clave_interna() -> None:
    primera = riesgo(datos={"codigo": "C.1", "severidad": "High"})
    primera["decision"] = "aceptacion"
    segunda = {**riesgo(), "id": "00000000-0000-0000-0000-000000000005"}
    tercero = {
        **riesgo(),
        "id": "00000000-0000-0000-0000-000000000006",
        "documento_id": "00000000-0000-0000-0000-000000000007",
        "clave": "00000000-0000-0000-0000-000000000008",
        "documentos": {
            "nombre_archivo": "other.pdf",
            "servicio": "Identity API",
            "version_servicio": "1.0",
            "nombre_evaluacion": "Identity test",
        },
    }
    repo = RiesgosFalsos([primera, segunda, tercero])
    caso = GenerarInformeRiesgos(repo)

    general = await caso.ejecutar("general", contexto("documentos.ver"))
    detallado = await caso.ejecutar("detallado", contexto("documentos.ver"))

    assert len(general) == 2
    billing = next(fila for fila in general if fila["service"] == "Billing API")
    assert billing["vulnerabilities"] == 2
    assert len(detallado) == 3
    assert detallado[0]["vulnerability"] == "C.1"
    assert detallado[0]["title"] == "Hallazgo de prueba"
    assert detallado[0]["overdue"] == "No"
    assert detallado[0]["decision"] == "Risk acceptance"
    # Do not duplicate a title as a fake vulnerability ID or expose the UUID key.
    assert detallado[1]["vulnerability"] == ""
    assert detallado[1]["title"] == "Hallazgo de prueba"
    assert all("id" not in fila and "documento_id" not in fila for fila in detallado)


@pytest.mark.asyncio
async def test_generar_informe_exige_permiso_antes_de_leer() -> None:
    repo = RiesgosFalsos([riesgo()])
    with pytest.raises(ProhibidoError):
        await GenerarInformeRiesgos(repo).ejecutar("general", contexto("riesgos.editar"))
    assert repo.consultas == 0


@pytest.mark.parametrize(
    ("tipo", "formato", "esperado"),
    [
        ("general", "xlsx", "vulnerability-report-general.xlsx"),
        ("detallado", "xlsx", "vulnerability-report-detailed.xlsx"),
        ("detallado", "csv", "vulnerability-report-detailed.csv"),
        ("detallado", "json", "vulnerability-report-detailed.json"),
    ],
)
def test_nombre_de_descarga_del_informe_esta_en_ingles(
    tipo: str, formato: str, esperado: str
) -> None:
    assert _nombre_archivo_informe(tipo, formato) == esperado


@pytest.mark.parametrize(
    "valor", ["=1+1", "+cmd", "-1+2", "@SUM(A1)", "\tformula", "\rformula", "\nformula"]
)
def test_csv_neutraliza_prefijos_de_formula(valor: str) -> None:
    assert _valor_csv(valor) == f"'{valor}"


@pytest.mark.parametrize("valor", ["ordinary text", 12, 1.5, True])
def test_csv_conserva_valores_que_no_son_formula(valor: object) -> None:
    assert _valor_csv(valor) == valor
