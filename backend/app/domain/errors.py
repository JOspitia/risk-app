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


class DocumentoDuplicadoError(ConflictoError):
    """El usuario ya registro un documento vivo con el mismo hash."""

    codigo = "documento_duplicado"
    mensaje = "Ya existe un documento con el mismo contenido"

    def __init__(self, documento_existente_id: str) -> None:
        super().__init__(self.mensaje)
        self.documento_existente_id = documento_existente_id


class TamanoArchivoExcedidoError(ErrorDominio):
    """El archivo excede el limite configurado antes de registrarlo."""

    codigo = "tamano_archivo_excedido"
    status_http = 413
    mensaje = "El archivo supera el limite de 50 MB"


class TipoArchivoNoAdmitidoError(ErrorDominio):
    """El tipo declarado no esta permitido para el bucket privado."""

    codigo = "tipo_archivo_no_admitido"
    status_http = 415
    mensaje = "Solo se permite archivar archivos PDF"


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


class ConfiguracionInvalidaError(OperacionInvalidaError):
    """La configuracion del motor no es valida.

    Es 422: la peticion esta bien formada, pero los **valores** no describen
    una configuracion posible. Todos los errores de la configuracion del
    motor cuelgan de este, para que el cliente pueda distinguirlos por su
    codigo y no por el texto del mensaje (HU-04, SP-02 y SP-04 a SP-06).
    """

    codigo = "configuracion_invalida"
    mensaje = "La configuracion del motor no es valida"


class ModeloDesconocidoError(ConfiguracionInvalidaError):
    """El modelo no esta en el catalogo vigente (SP-02 y SP-08).

    No se guarda nada: el modelo se valida **antes** de escribir, contra una
    lista cerrada. Un modelo que se retiro del catalogo tambien se rechaza
    al guardar, pero la configuracion que ya estaba guardada se sigue
    leyendo (SP-08).
    """

    codigo = "modelo_desconocido"
    mensaje = "El modelo no existe en el catalogo"

    def __init__(self, mensaje: str | None = None, clave: str | None = None) -> None:
        if mensaje is None and clave is not None:
            mensaje = f"El modelo '{clave}' no existe en el catalogo"
        super().__init__(mensaje)
        self.clave = clave


class ModoEjecucionInvalidoError(ConfiguracionInvalidaError):
    """El modo de ejecucion no existe en la v1 (CA-11, CE-08).

    En la v1 el motor corre en el navegador: no hay servidor de modelos
    (ADR-06, ADR-19). `servidor_python` no describe nada real, asi que se
    rechaza.
    """

    codigo = "modo_ejecucion_invalido"
    mensaje = "El modo de ejecucion no es valido"

    def __init__(self, mensaje: str | None = None, valor: str | None = None) -> None:
        if mensaje is None and valor is not None:
            mensaje = f"El modo de ejecucion '{valor}' no existe en esta version"
        super().__init__(mensaje)
        self.valor = valor


class TemperaturaFueraDeRangoError(ConfiguracionInvalidaError):
    """La temperatura esta fuera del rango permitido (SP-04)."""

    codigo = "temperatura_fuera_de_rango"
    mensaje = "La temperatura esta fuera de rango"


class VentanaDeContextoInvalidaError(ConfiguracionInvalidaError):
    """La ventana de contexto no es compatible con el modelo (SP-06, EC-02).

    La ventana **pertenece al modelo**: no se le puede pedir a un modelo de
    4K una ventana de 200.000 tokens.
    """

    codigo = "ventana_de_contexto_invalida"
    mensaje = "La ventana de contexto no es compatible con el modelo"


class SolapamientoInvalidoError(ConfiguracionInvalidaError):
    """El solapamiento no permite dividir el documento (SP-05, CE-07).

    El solapamiento tiene que ser menor que el tamano de bloque derivado: si
    no, el troceador no avanza y el chunking falla en tiempo de ejecucion.
    """

    codigo = "solapamiento_invalido"
    mensaje = "El solapamiento no es valido para el tamano de bloque derivado"


class AnalisisInvalidoError(OperacionInvalidaError):
    """El resultado del analisis no cumple el contrato.

    Es 422 y no 400: la peticion esta bien formada, pero **lo que trae**
    no es un analisis valido. Se rechaza el conjunto entero: no queda ni un
    bloque a medias (HU-07, CA-04, CA-05 y SP-06 a SP-13).
    """

    codigo = "analisis_invalido"
    mensaje = "El resultado del analisis no cumple el contrato"


class EsquemaAnalisisInvalidoError(AnalisisInvalidoError):
    """Un bloque o un riesgo no cumple el esquema de la plantilla (CA-04).

    Es el fallo de EC-08: un campo que la plantilla no define no se
    acepta en silencio.
    """

    codigo = "esquema_analisis_invalido"
    mensaje = "El resultado no cumple el esquema de la plantilla activa"


class BloquesAnalisisInvalidosError(AnalisisInvalidoError):
    """Los bloques no coinciden con el troceado esperado (SP-06 y SP-07).

    O sobran, o faltan, o sus rangos de pagina no son los que produce la
    funcion de chunking del dominio.
    """

    codigo = "bloques_analisis_invalidos"
    mensaje = "Los bloques no coinciden con el troceado esperado"


class RiesgoAnalisisInvalidoError(AnalisisInvalidoError):
    """El riesgo no cumple el envoltorio del contrato (CA-13, SP-11 a SP-13)."""

    codigo = "riesgo_analisis_invalido"
    mensaje = "El riesgo no cumple el contrato del resultado"


class PlantillaNoActivaError(AnalisisInvalidoError):
    """La plantilla del resultado no es la activa de la organizacion.

    SP-08 y CE-05: el cliente no inventa la plantilla. O no es la que esta
    activa, o es una version que ya no lo es.
    """

    codigo = "plantilla_no_activa"
    mensaje = "La plantilla no es la activa de la organizacion"


class PlantillaActivaInexistenteError(NoEncontradoError):
    """La organizacion no tiene ninguna plantilla activa.

    Es 404 y no 422: el recurso que falta es la plantilla, y no hay
    ninguna que devolver (HU-07, 7.3).
    """

    codigo = "plantilla_activa_inexistente"
    mensaje = "La organizacion no tiene una plantilla activa"


class PlantillaSinVersionActivaError(OperacionInvalidaError):
    """La plantilla existe, pero ninguna de sus versiones esta activa (SP-11).

    Es 422 y no 404: el recurso **si** existe, lo que no se puede es usarlo.
    El mensaje dice que falta la version activa, para que el que pregunta
    sepa que hay que activar una version y no que la plantilla se borro
    (CA-08, EC-06).

    La plantilla de la organizacion **tapona** la del sistema: si la
    organizacion tiene plantilla y ninguna de sus versiones esta activa, el
    analisis falla con este error y **no** cae en silencio a la del sistema.
    """

    codigo = "plantilla_sin_version_activa"
    mensaje = "La plantilla no tiene ninguna version activa"


class PlantillaDuplicadaError(ConflictoError):
    """Ya existe una plantilla con ese nombre en la organizacion (SP-09).

    La identidad de una plantilla es el par **(organizacion, nombre)**: dos
    plantillas de la misma organizacion no pueden llamarse igual. La del
    sistema no cuenta: es de otra organizacion (EC-02).
    """

    codigo = "plantilla_duplicada"
    mensaje = "Ya existe una plantilla con ese nombre en la organizacion"

    def __init__(self, nombre: str | None = None) -> None:
        if nombre is not None:
            self.mensaje = (
                f"Ya existe una plantilla con el nombre '{nombre}' en la organizacion"
            )
        super().__init__(self.mensaje)


class EsquemaPlantillaInvalidoError(OperacionInvalidaError):
    """El esquema de la plantilla cae fuera del subconjunto del motor (SP-03).

    Es 422: la peticion esta bien formada, pero el esquema **no describe algo
    que el motor pueda usar**. Un esquema con `oneOf` no es un fallo de
    ejecucion posterior: es una plantilla que no se puede guardar.

    El mensaje **nombra la construccion** que no se admite y donde esta
    ("la construccion `oneOf` no es soportada, en `properties.monto`"): un 422
    que solo dice "invalido" no dice que corregir. El detalle vive en
    `detalle`, que es donde el manejador global lo lee.
    """

    codigo = "esquema_plantilla_invalido"
    mensaje = "El esquema de la plantilla no es valido"

    def __init__(self, detalle: str) -> None:
        super().__init__(detalle)
        self.detalle = detalle


class InstruccionPlantillaInvalidaError(OperacionInvalidaError):
    """La instruccion de la plantilla es demasiado larga (SP-05).

    Es 422: la peticion esta bien formada, pero el valor no describe una
    instruccion posible. La instruccion viaja en cada prompt, asi que su
    largo es un tope, no una preferencia.
    """

    codigo = "instruccion_plantilla_invalida"
    mensaje = "La instruccion de la plantilla es demasiado larga"

    def __init__(self, detalle: str | None = None) -> None:
        super().__init__(detalle)
        self.detalle = detalle or self.mensaje


class VentanaDeContextoInsuficienteError(ConfiguracionInvalidaError):
    """La ventana de contexto no permite ni una pagina por bloque (EC-05).

    Es un error de **configuracion**, no del documento: con una ventana
    demasiado corta el troceador no puede avanzar, y el sintoma es un
    analisis que no arranca (CE-05 de la HU-07).
    """

    codigo = "ventana_de_contexto_insuficiente"
    mensaje = "La ventana de contexto no permite ni una pagina por bloque"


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


class DocumentoNoArchivadoError(ConflictoError):
    """El documento no tiene el archivo en el almacenamiento privado (SP-01).

    Sin el archivo en el bucket no hay reanálisis: el reanálisis vuelve a
    leer el PDF en el navegador, y el PDF no esta. Es 409: el estado actual
    del documento contradice la operacion.

    El mensaje dice que hacer (volver a subir el archivo), porque el usuario
    no puede resolverlo solo con el codigo.
    """

    codigo = "documento_no_archivado"
    status_http = 409
    mensaje = "El documento no está archivado: hay que volver a subir el archivo para reanalizarlo"


class PlantillaSinCambioError(ConflictoError):
    """La plantilla vigente es la misma del analisis anterior (SP-02).

    Si la plantilla no cambio, no hay nada que actualizar: el reananalysis
    seria el mismo analisis con el mismo trabajo. Es 409.
    """

    codigo = "plantilla_sin_cambio"
    status_http = 409
    mensaje = "La plantilla no cambió desde el análisis anterior: no hay nada que actualizar"


class DocumentoEnProcesoError(ConflictoError):
    """El documento se esta analizando ahora mismo (SP-03).

    No se reananaliza un documento que ya tiene un trabajo vivo: el
    reanálisis leeria un resultado a medio hacer. Es 409.
    """

    codigo = "documento_en_proceso"
    status_http = 409
    mensaje = "El documento se está analizando: no se puede reanalizar ahora"


class ComparacionEntreDocumentosError(OperacionInvalidaError):
    """Se quieren comparar los riesgos de dos documentos distintos (CA-13).

    La `clave` de un riesgo es **opaca**: la genera el pipeline y solo
    significa algo dentro del analisis que la produjo. Emparejar por clave
    dos analisis de documentos distintos compararia cosas que no tienen
    relacion. Es 422: la peticion es valida, lo que no tiene sentido es la
    comparacion.
    """

    codigo = "comparacion_entre_documentos"
    status_http = 422
    mensaje = "No se puede comparar el análisis de dos documentos distintos"
