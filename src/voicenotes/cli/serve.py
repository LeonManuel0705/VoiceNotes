from __future__ import annotations

import json
import os
import signal
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import get_args

from ..config import HOST, Paths
from ..errors import VoiceNotesError
from .terminal import CommandError, command_name

TROUBLE_VARIABLE = "VOICENOTES_DEMO_NOTICE"


def serve(*, port: int, demo: bool, open_browser: Callable[[str], object] | None) -> int:
    from ..services import Services
    from ..services.lock import AlreadyRunning, InstanceLock
    from ..web.access import load_key
    from ..web.app import create_app
    from ..web.server import PortTaken, bind, build_server

    url = f"http://{HOST}:{port}"
    paths = (Paths.resolve().demo if demo else Paths.resolve()).ensure()
    try:
        listener = bind(HOST, port)
    except PortTaken as error:
        raise CommandError(explain_taken_port(port, error, paths, demo=demo)) from error
    try:
        lock = InstanceLock(paths.lock)
    except AlreadyRunning as error:
        listener.close()
        raise CommandError(already_running(paths, demo=demo)) from error
    paths.port.write_text(str(port))
    try:
        services = Services(paths, choose_backend(paths, demo=demo))
        services.start()
    except VoiceNotesError as error:
        listener.close()
        lock.release()
        raise CommandError(str(error)) from error
    key = None if demo else load_key(paths.key)
    address = link(url, key)
    server = build_server(create_app(services, key=key), listener)
    for number in ending_signals():
        signal.signal(number, lambda *_: threading.Thread(target=server.shutdown).start())
    print(f"VoiceNotes {'demo ' if demo else ''}is running at\n{address}\nPress Ctrl+C to stop.", flush=True)
    if open_browser is not None:
        open_browser(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.", flush=True)
    finally:
        server.server_close()
        services.close()
        lock.release()
    return 0


def ending_signals() -> list[int]:
    hangup = getattr(signal, "SIGHUP", None)
    started_with_nohup = hangup is None or signal.getsignal(hangup) == signal.SIG_IGN
    return [signal.SIGTERM] if started_with_nohup else [signal.SIGTERM, hangup]


def link(url: str, key: str | None) -> str:
    return f"{url}/?key={key}" if key else f"{url}/"


def choose_backend(paths: Paths, *, demo: bool):
    if demo:
        from ..demo import DemoBackend, seed
        from ..demo.session import Trouble

        trouble = os.environ.get(TROUBLE_VARIABLE)
        if trouble not in (None, *get_args(Trouble)):
            raise CommandError(f"{TROUBLE_VARIABLE} has to be one of {', '.join(get_args(Trouble))}.")
        seed(paths)
        return DemoBackend(trouble=trouble)
    from ..services.local import LocalBackend

    return LocalBackend(paths.models)


def explain_taken_port(port: int, error: OSError, paths: Paths, *, demo: bool) -> str:
    if port == running_port(paths):
        return already_running(paths, demo=demo)
    url = f"http://{HOST}:{port}"
    found = who_answers(url)
    if found is not None:
        other = " with another library or for another user" if found == "VoiceNotes" and not demo else ""
        command = f"{command_name()} serve {'--demo ' if demo else ''}--port {port + 1}"
        return (
            f"{found} is already running at {url}{other}. "
            f"Stop it with Ctrl+C in its terminal window, or choose another port:\n{command}"
        )
    if isinstance(error, PermissionError) or error.errno == 13:
        return (
            f"Port {port} needs administrator rights. Choose a higher one, for example --port {port + 8000}."
        )
    return f"Port {port} is used by another program. Choose another one, for example --port {port + 1}."


def already_running(paths: Paths, *, demo: bool) -> str:
    from ..web.access import load_key

    name = "The VoiceNotes demo" if demo else "VoiceNotes"
    port = noted_port(paths)
    if port is None:
        return f"{name} is already running. Its terminal window shows the address."
    key = None if demo else load_key(paths.key)
    return f"{name} is already running at\n{link(f'http://{HOST}:{port}', key)}"


def running_port(paths: Paths) -> int | None:
    from ..services.lock import AlreadyRunning, InstanceLock

    try:
        InstanceLock(paths.lock).release()
    except AlreadyRunning:
        return noted_port(paths)
    return None


def noted_port(paths: Paths) -> int | None:
    try:
        return int(paths.port.read_text())
    except (OSError, ValueError):
        return None


def who_answers(url: str) -> str | None:
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with direct.open(f"{url}/api/status", timeout=1) as response:
            status = json.load(response)
    except urllib.error.HTTPError as error:
        return "VoiceNotes" if b"key_required" in error.read(1000) else None
    except (OSError, ValueError):
        return None
    if not isinstance(status, dict) or "engine" not in status:
        return None
    return "The VoiceNotes demo" if status.get("demo") else "VoiceNotes"
