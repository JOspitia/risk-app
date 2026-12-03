"""A minimal SMTP server for integration tests.

Integration tests need email to **actually be sent**: the adapter speaks SMTP
using `smtplib`, and the test checks the message that arrives. A
`NotificadorCorreo` port double would not test this; it would only test that
the use case calls the port, which the unit suite already covers.

This server implements enough of the protocol for `smtplib` to deliver a
message (`EHLO`, `MAIL FROM`, `RCPT TO`, `DATA`, `QUIT`) and **stores messages
in a list**: that list is the mailbox inspected by tests.

It is a library double, not a double of project code: the adapter (composing
the message, sending it in a thread, and handling failures) runs for real.
"""

from __future__ import annotations

import socketserver
import threading


class SMTPTestServer:
    """An SMTP server on an available port, with the messages it received."""

    def __init__(self) -> None:
        self._server = _SMTPServer(("127.0.0.1", 0), _SMTPHandler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def port(self) -> int:
        """The port on which the server listens."""
        return int(self._server.server_address[1])

    @property
    def messages(self) -> list[str]:
        """Messages received by the server."""
        return self._server.messages

    def latest_message(self) -> str:
        """Return the most recently received message."""
        if not self.messages:
            raise AssertionError("No email was received")
        return self.messages[-1]

    def close(self) -> None:
        """Shut down the server."""
        self._server.shutdown()
        self._server.server_close()


class _SMTPServer(socketserver.ThreadingTCPServer):
    """The server and its message mailbox."""

    daemon_threads = True

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self.messages: list[str] = []


class _SMTPHandler(socketserver.StreamRequestHandler):
    """Implement just enough SMTP to deliver a message."""

    def handle(self) -> None:
        self._respond("220 localhost test ESMTP server")
        while True:
            line = self.rfile.readline()
            if not line:
                return
            command = line.decode("utf-8", "replace").strip()
            upper_command = command.upper()

            if upper_command.startswith("EHLO") or upper_command.startswith("HELO"):
                self._respond("250 localhost")
            elif upper_command.startswith("MAIL FROM") or upper_command.startswith("RCPT TO"):
                self._respond("250 OK")
            elif upper_command == "DATA":
                self._respond("354 End data with <CRLF>.<CRLF>")
                self._receive_data()
                self._respond("250 OK: message accepted")
            elif upper_command == "QUIT":
                self._respond("221 Goodbye")
                return
            else:
                self._respond("250 OK")

    def _receive_data(self) -> None:
        """Read the message body until the terminating dot."""
        lines: list[bytes] = []
        while True:
            data = self.rfile.readline()
            if not data or data in (b".\r\n", b".\n"):
                break
            lines.append(data)
        server = self.server
        assert isinstance(server, _SMTPServer)
        server.messages.append(b"".join(lines).decode("utf-8", "replace"))

    def _respond(self, text: str) -> None:
        self.wfile.write(f"{text}\r\n".encode())
        self.wfile.flush()
