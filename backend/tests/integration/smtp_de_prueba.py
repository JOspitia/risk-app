"""Un servidor SMTP minimo para las pruebas de integracion.

Las pruebas de integracion necesitan que el correo **sale de verdad**: el
adaptador habla SMTP con `smtplib`, y lo que se comprueba es el mensaje que
llega. Un doble del puerto (`NotificadorCorreo`) no probaria eso: probaria
que el caso de uso llama al puerto, que ya lo prueba la suite unitaria.

Este servidor habla el protocolo suficiente para que `smtplib` entregue un
mensaje (`EHLO`, `MAIL FROM`, `RCPT TO`, `DATA`, `QUIT`) y **guarda los
mensajes en una lista**: esa lista es el buzon que las pruebas miran.

Es un doble de la biblioteca, no del codigo del proyecto: el adaptador
(componer el mensaje, enviarlo en un hilo, manejar el fallo) se ejecuta de
verdad.
"""

from __future__ import annotations

import socketserver
import threading


class ServidorSmtpDePrueba:
    """Un servidor SMTP en un puerto libre, con los mensajes que recibio."""

    def __init__(self) -> None:
        self._servidor = _ServidorSmtp(("127.0.0.1", 0), _Manejador)
        self._hilo = threading.Thread(target=self._servidor.serve_forever, daemon=True)
        self._hilo.start()

    @property
    def puerto(self) -> int:
        """El puerto en el que escucha."""
        return int(self._servidor.server_address[1])

    @property
    def mensajes(self) -> list[str]:
        """Los mensajes que han llegado."""
        return self._servidor.mensajes

    def ultimo_mensaje(self) -> str:
        """El ultimo mensaje que llego."""
        if not self.mensajes:
            raise AssertionError("No llego ningun correo")
        return self.mensajes[-1]

    def cerrar(self) -> None:
        """Apaga el servidor."""
        self._servidor.shutdown()
        self._servidor.server_close()


class _ServidorSmtp(socketserver.ThreadingTCPServer):
    """El servidor, con la bandeja de mensajes."""

    daemon_threads = True

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self.mensajes: list[str] = []


class _Manejador(socketserver.StreamRequestHandler):
    """El protocolo SMTP, lo justo para entregar un mensaje."""

    def handle(self) -> None:
        self._responder("220 localhost ESMTP de prueba")
        while True:
            linea = self.rfile.readline()
            if not linea:
                return
            comando = linea.decode("utf-8", "replace").strip()
            arriba = comando.upper()

            if arriba.startswith("EHLO") or arriba.startswith("HELO"):
                self._responder("250 localhost")
            elif arriba.startswith("MAIL FROM") or arriba.startswith("RCPT TO"):
                self._responder("250 OK")
            elif arriba == "DATA":
                self._responder("354 Fin de los datos con <CRLF>.<CRLF>")
                self._recibir_datos()
                self._responder("250 OK: mensaje aceptado")
            elif arriba == "QUIT":
                self._responder("221 Adios")
                return
            else:
                self._responder("250 OK")

    def _recibir_datos(self) -> None:
        """Lee el cuerpo del mensaje, hasta el punto final."""
        lineas: list[bytes] = []
        while True:
            dato = self.rfile.readline()
            if not dato or dato in (b".\r\n", b".\n"):
                break
            lineas.append(dato)
        servidor = self.server
        assert isinstance(servidor, _ServidorSmtp)
        servidor.mensajes.append(b"".join(lineas).decode("utf-8", "replace"))

    def _responder(self, texto: str) -> None:
        self.wfile.write(f"{texto}\r\n".encode())
        self.wfile.flush()
