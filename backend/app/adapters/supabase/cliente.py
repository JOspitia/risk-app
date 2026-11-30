"""Cliente HTTP de PostgREST.

El backend **no** abre una conexion TCP a Postgres: habla con Supabase por
HTTP (ADR-04). Por eso el acceso a datos es una peticion HTTP con cabeceras.

Este modulo es el unico lugar donde se decide que credencial viaja en cada
peticion, y esa decision es la que sostiene el aislamiento:

- `apikey`: la llave **publica** del proyecto. La exige PostgREST para saber
  que esquema usar.
- `Authorization`: el **JWT del usuario**, nunca la llave de servicio. Con el
  JWT del usuario, RLS filtra las filas; con la llave de servicio, RLS no
  aplica y el aislamiento queda solo en el codigo de aplicacion, que es
  exactamente donde no se quiere (`SKILL.md` 5.2).

La llave de servicio no aparece en este archivo, y no aparece en ningun otro
del camino de una peticion de usuario: solo va en el adaptador de
administracion de usuarios (`SKILL.md` 9.2).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from app.domain.errors import (
    ConfiguracionInvalidaError,
    ConflictoError,
    ErrorDominio,
    ErrorInesperado,
    NoAutenticadoError,
    NoEncontradoError,
    OperacionInvalidaError,
    ProhibidoError,
    RolDeSistemaError,
    RolDuplicadoError,
    SesionNoRevocableError,
    ValidacionError,
)

# Codigo SQLState con el que las funciones de Postgres rechazan una operacion
# por falta de pertenencia. PostgREST lo devuelve en el cuerpo del error.
CODIGO_SIN_PERMISO = "42501"

# Codigo SQLState con que Postgres rechaza una escritura que rompe un indice
# unico. PostgREST lo devuelve con 409, y es la respuesta que el caso de uso
# espera de un duplicado (CE-08: dos subidas simultaneas).
CODIGO_UNICIDAD = "23505"

# Los codigos con que las funciones del catalogo de roles rechazan una
# operacion. Cada uno tiene su error de dominio, con su propio status: la
# funcion dice que paso, y aqui se traduce a la respuesta de la API.
CODIGO_ROL_DUPLICADO = "P0400"
CODIGO_ROL_DE_SISTEMA = "P0401"
CODIGO_PERMISO_DESCONOCIDO = "P0402"
CODIGO_SIN_PERMISO_CATALOGO = "P0403"
CODIGO_ROL_INEXISTENTE = "P0404"
CODIGO_ROL_EN_USO = "P0405"

# Los codigos con que las funciones de la configuracion del motor rechazan una
# operacion. Cada uno tiene su error de dominio, con su propio status.
CODIGO_CONFIGURACION_INVALIDA = "P0500"
CODIGO_CONFIGURACION_PROHIBIDA = "P0501"
CODIGO_DOCUMENTO_SIN_PERMISO = "P0601"
CODIGO_DOCUMENTO_NO_ENCONTRADO = "P0600"

ERRORES_DE_FUNCION: dict[str, type[ErrorDominio]] = {
    CODIGO_ROL_DUPLICADO: RolDuplicadoError,
    CODIGO_ROL_DE_SISTEMA: RolDeSistemaError,
    CODIGO_PERMISO_DESCONOCIDO: ValidacionError,
    CODIGO_SIN_PERMISO_CATALOGO: ProhibidoError,
    CODIGO_ROL_INEXISTENTE: NoEncontradoError,
    CODIGO_ROL_EN_USO: ConflictoError,
    CODIGO_CONFIGURACION_INVALIDA: ConfiguracionInvalidaError,
    CODIGO_CONFIGURACION_PROHIBIDA: ProhibidoError,
    CODIGO_DOCUMENTO_SIN_PERMISO: ProhibidoError,
    CODIGO_DOCUMENTO_NO_ENCONTRADO: NoEncontradoError,
    "P0900": OperacionInvalidaError,
    "P0901": OperacionInvalidaError,
    "P0902": OperacionInvalidaError,
    "P0904": OperacionInvalidaError,
    "P0905": ProhibidoError,
}


def crear_cliente_http(url_supabase: str, llave_anonima: str) -> httpx.AsyncClient:
    """El cliente HTTP del proceso, con su pool de conexiones.

    Se crea una sola vez (en el arranque) y se comparte: un cliente por
    peticion abriria una conexion por peticion y perderia el *keep-alive*.
    """
    return httpx.AsyncClient(
        base_url=f"{url_supabase.rstrip('/')}/rest/v1/",
        headers={"apikey": llave_anonima},
        timeout=httpx.Timeout(10.0, connect=5.0),
    )


@dataclass(frozen=True)
class ClienteDatos:
    """Acceso a los datos con la credencial del usuario propagada.

    Es inmutable: `con_token` devuelve otra vista del mismo pool con el JWT
    del usuario. Dos peticiones del mismo usuario comparten conexiones y no
    comparten credenciales.
    """

    http: httpx.AsyncClient
    token: str | None = None

    def con_token(self, token: str) -> ClienteDatos:
        """Vista del mismo cliente que viaja con el JWT del usuario."""
        return ClienteDatos(http=self.http, token=token)

    async def seleccionar(
        self,
        tabla: str,
        columnas: str,
        filtros: dict[str, str],
        orden: str | None = None,
        limite: int | None = None,
        timeout: float | None = None,
    ) -> list[dict[str, Any]]:
        """Una consulta parametrizada. Devuelve las filas o una lista vacia.

        Cada filtro es la **expresion completa** de PostgREST (`eq.<valor>`,
        `gt.<valor>`, ...): el operador se escribe explicito, para que un
        filtro con otro operador no se convierta en `eq.gt.<valor>`.

        Los valores viajan como **parametros** de la peticion, no concatenados
        en la URL: `httpx` los codifica, y PostgREST los trata como datos.

        `timeout` acorta el tiempo de espera de **esta** peticion. Lo usa la
        sonda de disponibilidad, que no puede quedarse esperando: una sonda
        que tarda lo que tarda la base ya no es una sonda.
        """
        params: dict[str, str] = {"select": columnas}
        params.update(filtros)
        if orden is not None:
            params["order"] = orden
        if limite is not None:
            params["limit"] = str(limite)

        if timeout is None:
            respuesta = await self.http.get(
                tabla,
                params=params,
                headers=self._cabeceras(),
            )
        else:
            # `timeout=None` en `httpx` significa "sin espera", no "el de por
            # defecto": por eso el caso sin timeout va en su propia rama.
            respuesta = await self.http.get(
                tabla,
                params=params,
                headers=self._cabeceras(),
                timeout=timeout,
            )
        _verificar(respuesta)
        cuerpo = respuesta.json()
        return list(cuerpo) if isinstance(cuerpo, list) else []

    async def seleccionar_paginado(
        self,
        tabla: str,
        columnas: str,
        filtros: dict[str, str],
        *,
        orden: str | None = None,
        pagina: int = 1,
        tamano: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Una pagina de filas **y el total** de las que hay.

        La pagina de datos sola no alcanza: sin el total, la UI no puede
        pintar los controles de paginacion sin una segunda peticion
        (`SKILL.md` 8).

        El total viaja en la cabecera `Content-Range` (`0-19/47`): es lo que
        PostgREST responde con `Prefer: count=exact`.
        """
        params: dict[str, str] = {"select": columnas}
        params.update(filtros)
        if orden is not None:
            params["order"] = orden
        params["limit"] = str(tamano)
        params["offset"] = str((pagina - 1) * tamano)

        respuesta = await self.http.get(
            tabla,
            params=params,
            headers={**self._cabeceras(), "Prefer": "count=exact"},
        )
        if respuesta.status_code == 416:
            # PostgREST usa 416 cuando el offset supera el total. La consulta
            # es válida: la página debe ser vacía, no un error de servidor.
            return [], _total_de(respuesta)
        _verificar(respuesta)
        cuerpo = respuesta.json()
        filas = list(cuerpo) if isinstance(cuerpo, list) else []
        return filas, _total_de(respuesta)

    async def actualizar(
        self,
        tabla: str,
        filtros: dict[str, str],
        cambios: dict[str, Any],
    ) -> int:
        """Una actualizacion parametrizada. Devuelve las filas que toco.

        Los filtros son la **expresion completa** de PostgREST, como en
        `seleccionar`, y los cambios viajan como parametros del cuerpo.

        La politica de RLS es la que decide a que filas llega la escritura: la
        peticion lleva el JWT del usuario, no la llave de servicio.

        `Prefer: count=exact` hace que PostgREST diga cuantas filas toco el
        cambio, en la cabecera `Content-Range`. Sin esa cuenta, un `PATCH`
        que no toca ninguna fila responde 204 igual que uno que las toca, y
        el caso de uso no puede distinguir "quedo escrito" de "no quedo
        escrito".
        """
        respuesta = await self.http.patch(
            tabla,
            params=filtros,
            json=cambios,
            headers={**self._cabeceras(), "Prefer": "count=exact"},
        )
        _verificar(respuesta)
        return _filas_afectadas(respuesta)

    async def insertar(self, tabla: str, fila: dict[str, Any]) -> None:
        """Una escritura. Devuelve el error si la politica la rechaza."""
        respuesta = await self.http.post(
            tabla,
            json=fila,
            headers={**self._cabeceras(), "Prefer": "return=minimal"},
        )
        _verificar(respuesta)

    async def llamar_rpc(self, funcion: str, cuerpo: dict[str, Any]) -> Any:
        """Una operacion atomica pedida a Postgres (ADR-04, `SKILL.md` 6.1)."""
        respuesta = await self.http.post(
            f"rpc/{funcion}",
            json=cuerpo,
            headers=self._cabeceras(),
        )
        _verificar(respuesta)
        if respuesta.status_code == 204 or not respuesta.content:
            return None
        return respuesta.json()

    def _cabeceras(self) -> dict[str, str]:
        """Las cabeceras de la peticion: la credencial viaja aqui y en ningun otro sitio."""
        if self.token is None:
            return {}
        return {"Authorization": f"Bearer {self.token}"}


def _cuerpo_de_error(respuesta: httpx.Response) -> dict[str, Any]:
    """El cuerpo del error de PostgREST, si es un JSON."""
    try:
        cuerpo = respuesta.json()
    except ValueError:
        return {}
    return cuerpo if isinstance(cuerpo, dict) else {}


def _total_de(respuesta: httpx.Response) -> int:
    """Cuantas filas hay en total, segun la cabecera `Content-Range`.

    PostgREST responde `0-19/47` cuando hay 47 filas y se pidieron 20. Sin
    la cabecera no se puede saber, y se devuelve 0: la respuesta honesta es
    "no se puede afirmar".
    """
    rango = respuesta.headers.get("content-range", "")
    total = rango.rsplit("/", 1)[-1].strip()
    try:
        return int(total)
    except ValueError:
        return 0


def _filas_afectadas(respuesta: httpx.Response) -> int:
    """Cuantas filas toco el `PATCH`, segun la cabecera `Content-Range`.

    PostgREST responde `0-0/1` cuando toco una fila y `*/0` cuando no toco
    ninguna. Sin la cabecera no se puede saber, y se devuelve 0: la
    respuesta honesta es "no se puede afirmar que se escribio".
    """
    rango = respuesta.headers.get("content-range", "")
    total = rango.rsplit("/", 1)[-1].strip()
    try:
        return int(total)
    except ValueError:
        return 0


def _verificar(respuesta: httpx.Response) -> None:
    """Traduce un error de PostgREST al error de dominio que corresponde.

    La base de datos ya decidio (la politica, la funcion de Postgres): aqui
    solo se traduce el codigo. El original viaja en `detalle` para que la
    depuracion no lo pierda.
    """
    if respuesta.status_code < 400:
        return

    cuerpo = _cuerpo_de_error(respuesta)
    codigo = str(cuerpo.get("code", ""))
    detalle = str(cuerpo.get("message", respuesta.text))[:500]

    error_de_funcion = ERRORES_DE_FUNCION.get(codigo)
    if error_de_funcion is not None:
        raise error_de_funcion(detalle)

    if codigo == CODIGO_UNICIDAD or respuesta.status_code == 409:
        # El indice unico rechazo la escritura: el estado actual del recurso
        # contradice la operacion. Es 409, no un 500 (CE-08).
        raise ConflictoError(detalle)
    if codigo == CODIGO_SIN_PERMISO:
        raise SesionNoRevocableError(detalle)
    if respuesta.status_code == 401:
        raise NoAutenticadoError(detalle)
    if respuesta.status_code == 403:
        raise ProhibidoError(detalle)
    if respuesta.status_code == 404:
        raise NoEncontradoError(detalle)
    raise ErrorInesperado(detalle=detalle)
