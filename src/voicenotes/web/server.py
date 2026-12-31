from __future__ import annotations

import logging
import socket
import sys

from flask import Flask
from werkzeug.serving import BaseWSGIServer, make_server


class PortTaken(OSError):
    pass


def bind(host: str, port: int) -> socket.socket:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform != "win32":
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind((host, port))
        listener.listen(128)
    except OSError as error:
        listener.close()
        raise PortTaken(error.errno, error.strerror) from error
    return listener


def build_server(app: Flask, listener: socket.socket) -> BaseWSGIServer:
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    host, port = listener.getsockname()[:2]
    server = make_server(host, port, app, threaded=True, fd=listener.fileno())
    listener.close()
    return server
