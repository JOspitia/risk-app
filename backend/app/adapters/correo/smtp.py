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

    async def enviar_mensaje(self, destinatarios: list[str], asunto: str, cuerpo: str) -> None:
        """Envia un mensaje de seguimiento sin registrar su contenido."""
        mensaje = EmailMessage()
        mensaje["Subject"] = asunto
        mensaje["From"] = self._remitente
        mensaje["To"] = ", ".join(destinatarios)
        mensaje.set_content(cuerpo)
        try:
            await asyncio.to_thread(self._enviar, mensaje)
        except smtplib.SMTPAuthenticationError as fallo:
            logger.error(
                "SMTP follow-up delivery failed: authentication rejected (code=%s)",
                fallo.smtp_code,
            )
            raise
        except smtplib.SMTPRecipientsRefused as fallo:
            logger.error(
                "SMTP follow-up delivery failed: recipients rejected (count=%s)",
                len(fallo.recipients),
            )
            raise
        except smtplib.SMTPResponseException as fallo:
            logger.error(
                "SMTP follow-up delivery failed: server rejected the message (code=%s)",
                fallo.smtp_code,
            )
            raise
        except OSError as fallo:
            logger.error(
                "SMTP follow-up connection failed (host=%s port=%s error_type=%s)",
                self._host,
                self._puerto,
                type(fallo).__name__,
            )
            raise
        except Exception as fallo:
            logger.error("SMTP follow-up delivery failed (error_type=%s)", type(fallo).__name__)
            raise
        logger.info("Correo de seguimiento enviado a %s destinatarios", len(destinatarios))

    def _componer(
        self,
        correo: str,
        contrasena_temporal: str,
        enlace_confirmacion: str,
    ) -> EmailMessage:
        """El mensaje con la credencial de un solo uso."""
        mensaje = EmailMessage()
        mensaje["Subject"] = "Your access to Risk-app"
        mensaje["From"] = self._remitente
        mensaje["To"] = correo
        mensaje.set_content(
            "We created an account for you in Risk-app.\n"
            "\n"
            f"User: {correo}\n"
            f"Temporary password: {contrasena_temporal}\n"
            f"Link to confirm your password: {enlace_confirmacion}\n"
            "\n"
            "For security, you will have to change the password on your first "
            "sign in.\n"
            "If you did not receive this email, ask your organization "
            "administrator to resend the credential.\n"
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
