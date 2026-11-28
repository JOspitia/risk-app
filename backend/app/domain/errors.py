"""Errores de dominio.

Cada error lleva **su propia semantica HTTP**: el codigo de estado y el codigo
legible por maquina son parte del error, no una decision que se toma en el
adaptador de entrada. Por eso el manejador global de `adapters/http` solo tiene
que leer `exc.status_http` y `exc.codigo`.

**Los errores de dominio no se reenvuelven.** Capturarlos y relanzarlos como
`RuntimeError` destruye su tipo, el manejador deja de reconocerlos y cada error
de negocio se degrada en 500. La regla es de `SKILL.md` 12.6 y no tiene
excepcion: si hace falta contexto, se anade al error, no se envuelve.

Este modulo no importa nada: es la capa mas interna del nucleo y no conoce
FastAPI, ni Pydantic, ni Supabase.
"""

from __future__ import annotations


class ErrorDominio(Exception):  # noqa: N818 - el nombre lo fija `SKILL.md` 1.10
    """Base de los errores de dominio.

    Los errores de dominio son *unchecked*: no hace falta capturarlos, y el
    manejador global los traduce a la respuesta de la API.
    """

    codigo: str = "error_dominio"
    status_http: int = 500
    mensaje: str = "Error inesperado"

    def __init__(self, mensaje: str | None = None) -> None:
        self.mensaje = mensaje or self.mensaje
        super().__init__(self.mensaje)


class ValidacionError(ErrorDominio):
    """La peticion no cumple una regla de negocio o de formato."""

    codigo = "validacion"
    status_http = 400
    mensaje = "La peticion no es valida"


class NoAutenticadoError(ErrorDominio):
    """No hay credencial valida: falta, esta vencida o es invalida."""

    codigo = "no_autenticado"
    status_http = 401
    mensaje = "No autenticado"


class ProhibidoError(ErrorDominio):
    """El actor esta autenticado pero la accion no le corresponde."""

    codigo = "prohibido"
    status_http = 403
    mensaje = "Operacion no permitida"


class PerfilInexistenteError(ErrorDominio):
    """El usuario esta autenticado pero no tiene fila en `perfiles`.

    No es 404: el recurso que falta es el perfil **del propio actor**, y el
    error dice exactamente eso. Ver `SP-07` de la HU-01.
    """

    codigo = "perfil_inexistente"
    status_http = 403
    mensaje = "El usuario autenticado no tiene perfil"


class NoEncontradoError(ErrorDominio):
    """El recurso no existe, o RLS filtro la fila."""

    codigo = "no_encontrado"
    status_http = 404
    mensaje = "Recurso no encontrado"


class ConflictoError(ErrorDominio):
    """La operacion contradice el estado actual del recurso."""

    codigo = "conflicto"
    status_http = 409
    mensaje = "La operacion entra en conflicto con el estado actual"


class RolDeSistemaError(ErrorDominio):
    """Se intenta tocar un rol que viene con el sistema.

    Los roles `is_system` son intocables desde la aplicacion: no se modifican
    ni se eliminan. Se cambian con una migracion, no con un click (CA-09,
    SP-05 y SP-06 de la HU-02).

    No es 403: el actor **si** tiene permiso para gestionar el catalogo. Lo
    que no se puede es tocar un rol del sistema, y eso es una regla del
    catalogo, no una denegacion de permisos.
    """

    codigo = "rol_de_sistema"
    status_http = 422
    mensaje = "El rol es del sistema y no se puede modificar"

    def __init__(self, mensaje: str | None = None, clave: str | None = None) -> None:
        if mensaje is None and clave is not None:
            mensaje = f"El rol '{clave}' es del sistema y no se puede modificar"
        super().__init__(mensaje)
        self.clave = clave


class RolDuplicadoError(ErrorDominio):
    """Ya existe un rol con esa clave (SP-07 de la HU-02)."""

    codigo = "rol_duplicado"
    status_http = 409
    mensaje = "El rol ya existe"

    def __init__(self, mensaje: str | None = None, clave: str | None = None) -> None:
        if mensaje is None and clave is not None:
            mensaje = f"El rol '{clave}' ya existe"
        super().__init__(mensaje)
        self.clave = clave


class OperacionInvalidaError(ErrorDominio):
    """La operacion no se puede hacer en el estado actual del recurso.

    Es 422 y no 400: la peticion esta bien formada, pero el **estado** no
    permite la operacion. Un rol que no existe en la matriz, un usuario
    desactivado al que se le quiere cambiar el rol y una organizacion que se
    quedaria sin administrador son todos el mismo tipo de problema.
    """

    codigo = "operacion_invalida"
    status_http = 422
    mensaje = "La operacion no es valida en el estado actual"


class RolDesconocidoError(OperacionInvalidaError):
    """El rol enviado no existe en el catalogo (SP-06 de la HU-03).

    No se crea el usuario: el rol se valida **antes** de crear nada.
    """

    codigo = "rol_desconocido"
    mensaje = "El rol no existe en el catalogo"

    def __init__(self, mensaje: str | None = None, clave: str | None = None) -> None:
        if mensaje is None and clave is not None:
            mensaje = f"El rol '{clave}' no existe en el catalogo"
        super().__init__(mensaje)
        self.clave = clave


class UltimoAdministradorError(OperacionInvalidaError):
    """La organizacion se quedaria sin un administrador activo (SP-09).

    Es 422: la peticion es valida, pero dejaria a la organizacion sin quien
    la administre.
    """

    codigo = "ultimo_administrador"
    mensaje = "La organizacion no puede quedar sin un administrador activo"


class CambioDeRolPropioError(OperacionInvalidaError):
    """Un administrador no se quita permisos a si mismo (SP-10).

    El permiso se comprueba en el caso de uso, y el rol nuevo tiene que
    incluir **todos** los permisos del rol actual: si no, es un rol con menos
    permisos.
    """

    codigo = "cambio_de_rol_propio"
    mensaje = "Un administrador no puede cambiarse a si mismo un rol con menos permisos"


class UsuarioDesactivadoError(OperacionInvalidaError):
    """Un usuario desactivado no se edita sin reactivarlo (SP-12)."""

    codigo = "usuario_desactivado"
    mensaje = "El usuario esta desactivado: reactivalo antes de cambiar su rol"


class CorreoDuplicadoError(ConflictoError):
    """El correo ya esta en uso (SP-02, SP-03 y SP-14 de la HU-03).

    El mensaje es **el mismo** en los tres casos: si dijera "ese correo
    pertenece a otra organizacion", confirmaria que el correo existe en el
    sistema y filtraria la base de usuarios (SP-03).
    """

    codigo = "correo_duplicado"
    status_http = 409
    mensaje = "Ya existe un usuario con ese correo"


class NotificacionFallidaError(ErrorDominio):
    """El proveedor de correo fallo (SP-08 de la HU-03).

    Es 500 y no un error de negocio: la cuenta **si** quedo creada, y lo que
    fallo es el envio. El mensaje lo dice, porque el administrador tiene que
    poder reenviar la credencial.
    """

    codigo = "notificacion_fallida"
    status_http = 500
    mensaje = (
        "La cuenta del usuario se creo, pero el correo con la credencial no pudo "
        "enviarse. Reenvia la credencial al usuario."
    )


class ServicioNoDisponibleError(ErrorDominio):
    """El servicio no puede atender peticiones en este momento.

    Lo levanta la sonda de disponibilidad: la base de datos no responde, o el
    esquema todavia no esta aplicado. Es 503 y no 500 porque **no es un fallo
    del proceso**: el proceso esta vivo y por eso `/health` sigue respondiendo
    200.
    """

    codigo = "no_disponible"
    status_http = 503
    mensaje = "El servicio no esta disponible"


class ErrorInesperado(ErrorDominio):
    """Fallo que no tiene semantica de negocio propia.

    Se usa cuando no hay un error de dominio mas preciso: el mensaje del
    original viaja en `detalle` para que la depuracion no lo pierda.
    """

    codigo = "error_inesperado"
    status_http = 500
    mensaje = "Error inesperado"

    def __init__(self, mensaje: str | None = None, detalle: str | None = None) -> None:
        super().__init__(mensaje)
        self.detalle = detalle


class SesionNoRevocableError(ErrorDominio):
    """La sesion que se pide revocar no pertenece al usuario autenticado."""

    codigo = "sesion_no_revocable"
    status_http = 403
    mensaje = "La sesion no pertenece al usuario autenticado"
