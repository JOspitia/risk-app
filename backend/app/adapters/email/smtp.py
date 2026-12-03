"""SMTP email adapter.

Uses `smtplib` from the standard library, so the backend needs no additional
dependencies to send email. Locally, `supabase start` launches **Mailpit** at
`localhost:1025` without authentication.

**Sending does not block the event loop.** `smtplib` is synchronous and the
server may be slow, so sending runs inside `asyncio.to_thread` while the use
case remains asynchronous.

**Email bodies are never logged.** Logs record that a message was sent, to
whom, and when, but never its contents, which include the credential
(`SKILL.md` 9.3).
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.config import Config

logger = logging.getLogger(__name__)

# Connection timeout for the mail server.
SMTP_TIMEOUT_SECONDS = 30.0


class NotificadorCorreoSMTP:
    """Send temporary credential emails over SMTP."""

    def __init__(self, config: Config) -> None:
        self._host = config.email_smtp_host
        self._puerto = config.email_smtp_port
        self._remitente = config.email_from
        self._username = config.email_smtp_username
        self._password = config.email_smtp_password
        self._tls = config.email_smtp_tls

    async def send_temporary_credential(
        self,
        email: str,
        temporary_password: str,
        confirmation_link: str,
    ) -> None:
        """Send the email containing the credential and confirmation link.

        Propagate provider exceptions on failure; the use case decides how to
        handle them (HU-03, SP-08).
        """
        message = self._compose_credential_email(email, temporary_password, confirmation_link)
        await asyncio.to_thread(self._send, message)
        # The log records **that** a message was sent and to whom, never its
        # contents: the message contains the credential (HU-03, assumption 8).
        logger.info("Credential email sent to %s", email)

    async def enviar_mensaje(self, destinatarios: list[str], asunto: str, body: str) -> None:
        """Send a follow-up message without logging its contents."""
        message = EmailMessage()
        message["Subject"] = asunto
        message["From"] = self._remitente
        message["To"] = ", ".join(destinatarios)
        message.set_content(body)
        try:
            await asyncio.to_thread(self._send, message)
        except smtplib.SMTPAuthenticationError as error:
            logger.error(
                "SMTP follow-up delivery failed: authentication rejected (code=%s)",
                error.smtp_code,
            )
            raise
        except smtplib.SMTPRecipientsRefused as error:
            logger.error(
                "SMTP follow-up delivery failed: recipients rejected (count=%s)",
                len(error.recipients),
            )
            raise
        except smtplib.SMTPResponseException as error:
            logger.error(
                "SMTP follow-up delivery failed: server rejected the message (code=%s)",
                error.smtp_code,
            )
            raise
        except OSError as error:
            logger.error(
                "SMTP follow-up connection failed (host=%s port=%s error_type=%s)",
                self._host,
                self._puerto,
                type(error).__name__,
            )
            raise
        except Exception as error:
            logger.error("SMTP follow-up delivery failed (error_type=%s)", type(error).__name__)
            raise
        logger.info("Follow-up email sent to %s recipients", len(destinatarios))

    def _compose_credential_email(
        self,
        email: str,
        temporary_password: str,
        confirmation_link: str,
    ) -> EmailMessage:
        """Compose the one-time credential email."""
        message = EmailMessage()
        message["Subject"] = "Your access to Risk-app"
        message["From"] = self._remitente
        message["To"] = email
        message.set_content(
            "We created an account for you in Risk-app.\n"
            "\n"
            f"User: {email}\n"
            f"Temporary password: {temporary_password}\n"
            f"Link to confirm your password: {confirmation_link}\n"
            "\n"
            "For security, you will have to change the password on your first "
            "sign in.\n"
            "If you did not receive this email, ask your organization "
            "administrator to resend the credential.\n"
        )
        return message

    def _send(self, message: EmailMessage) -> None:
        """Connect to the mail server and send the message in a worker thread."""
        with smtplib.SMTP(self._host, self._puerto, timeout=SMTP_TIMEOUT_SECONDS) as cliente:
            if self._tls:
                cliente.starttls()
            if self._username:
                cliente.login(self._username, self._password or "")
            cliente.send_message(message)
