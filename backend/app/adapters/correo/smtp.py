"""Adaptador de correo por SMTP.

Usa `smtplib`, de la biblioteca estandar: el backend no anade dependencias
por enviar un correo. En local el servidor es **Mailpit**, que `supabase start`
levanta en `localhost:1025` y sin autenticacion.

**El envio no bloquea el bucle de eventos.** `smtplib` es sincrono y el
servidor puede tardar: por eso el envio va dentro de `asyncio.to_thread`, y el
caso de uso sigue siendo asincrono de verdad.

**El cuerpo del correo nunca se registra.** El log dice que se envio, a quien
y cuando; nunca lo que dice el mensaje, que lleva la credencial (SKILL.md
9.3).
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.config import Config

logger = logging.getLogger(__name__)

# El tiempo de espera de la conexion con el servidor de correo.
TIEMPO_DE_ESPERA = 30.0


class NotificadorCorreoSMTP:
    """Envia el correo de la credencial temporal por SMTP."""

    def __init__(self, config: Config) -> None:
        self._host = config.email_smtp_host
        self._puerto = config.email_smtp_port
        self._remitente = config.email_from
        self._usuario = config.email_smtp_usuario
        self._contrasena = config.email_smtp_contrasena
        self._tls = config.email_smtp_tls

    async def enviar_credencial_temporal(
        self,
        correo: str,
        contrasena_temporal: str,
        enlace_confirmacion: str,
    ) -> None:
        """Envia el correo con la credencial y el enlace de confirmacion.

        Levanta la excepcion del proveedor si el envio falla: el caso de uso
        decide que hacer con ese fallo (SP-08 de la HU-03).
        """
        mensaje = self._componer(correo, contrasena_temporal, enlace_confirmacion)
        await asyncio.to_thread(self._enviar, mensaje)
        # El log dice **que** se envio y a quien. Nunca el contenido: el
        # mensaje lleva la credencial (supuesto 8 de la HU-03).
        logger.info("Correo de credencial enviado a %s", correo)

    def _componer(
        self,
        correo: str,
        contrasena_temporal: str,
        enlace_confirmacion: str,
    ) -> EmailMessage:
        """El mensaje con la credencial de un solo uso."""
        mensaje = EmailMessage()
        mensaje["Subject"] = "Tu acceso a Risk-app"
        mensaje["From"] = self._remitente
        mensaje["To"] = correo
        mensaje.set_content(
            "Te creamos una cuenta en Risk-app.\n"
            "\n"
            f"Usuario: {correo}\n"
            f"Contrasena temporal: {contrasena_temporal}\n"
            f"Enlace para confirmar tu clave: {enlace_confirmacion}\n"
            "\n"
            "Por seguridad, tendras que cambiar la contrasena en tu primer "
            "inicio de sesion.\n"
            "Si no recibes este correo, pide al administrador de tu "
            "organizacion que te reenvie la credencial.\n"
        )
        return mensaje

    def _enviar(self, mensaje: EmailMessage) -> None:
        """La conexion con el servidor de correo. Va en un hilo."""
        with smtplib.SMTP(self._host, self._puerto, timeout=TIEMPO_DE_ESPERA) as cliente:
            if self._tls:
                cliente.starttls()
            if self._usuario:
                cliente.login(self._usuario, self._contrasena or "")
            cliente.send_message(mensaje)
