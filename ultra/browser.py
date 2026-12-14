"""Oficina en bucle local. Consultas, conversaciones y mandatos independientes."""

import json
import os
import secrets
import shutil
import stat
import threading
import time
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from . import characters, notion_preview, runner, service
from .director import Director
from .store import OfficeError, Store


_WEB = Path(__file__).resolve().with_name("web")
_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".wasm": "application/wasm",
    ".pck": "application/octet-stream",
}
_CSP = (
    "default-src 'none'; base-uri 'none'; frame-ancestors 'self'; frame-src 'self'; form-action 'none'; "
    "script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; font-src 'self'; "
    "img-src 'self' data: blob:; media-src 'self' blob:; "
    "connect-src 'self'; worker-src 'self' blob:"
)


@contextmanager
def _asset(route):
    if not route.startswith("/"):
        raise FileNotFoundError
    name = "index.html" if route == "/" else unquote(route[1:], errors="strict")
    parts = name.split("/")
    if len(parts) > 16 or "\\" in name or any(not p or p.startswith(".") for p in parts):
        raise FileNotFoundError
    extension = Path(name).suffix.lower()
    if extension not in _TYPES or (extension == ".html" and name not in ("index.html", "plano/index.html")):
        raise FileNotFoundError

    # Abrir cada tramo relativo al directorio ya abierto evita seguir enlaces
    # incluso si el recurso cambia entre la comprobación y su lectura.
    with ExitStack() as stack:
        parent = None
        for part in (_WEB, *parts[:-1]):
            parent = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            stack.callback(os.close, parent)
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        stream = stack.enter_context(os.fdopen(fd, "rb"))
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise FileNotFoundError
        yield stream, _TYPES[extension], info.st_size


class _Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *_):
        # No guardar URLs ni cabeceras de las consultas.
        pass

    def _headers(self, code, content_type, size, *, capability=None, director=None):
        self.send_response_only(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if capability:
            self.send_header("X-Ultra-Dialog", capability)
        if director:
            self.send_header("X-Ultra-Director", director.token)
        self.end_headers()

    def send_error(self, code, message=None, explain=None):
        data = b'{"error":"Recurso no disponible."}'
        self._headers(code, "application/json", len(data))
        if self.command != "HEAD":
            self.wfile.write(data)

    def _local(self):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if port == 80:
            hosts.update(("127.0.0.1", "localhost"))
        names = self.headers.get_all("Host", [])
        if len(names) != 1 or names[0] not in hosts:
            return False
        origins = self.headers.get_all("Origin", [])
        return not origins or origins == ["http://" + names[0]]

    def do_GET(self):
        if not self._local():
            return self.send_error(403)
        route = self.path.partition("?")[0]
        if route in ("/api/office", "/api/visit"):
            try:
                office = notion_preview.preview(self.server.project)
                token = None
                director = None
                if route == "/api/visit":
                    token = self.server.chat_token
                    office = dict(office=office, people=characters.portraits(office))
                    director = getattr(self.server, "director", None) if token else None
                    if director:
                        office["director"] = director.state()
                data = json.dumps(office).encode()
            except Exception:
                # Un registro inválido no debe revelar detalles del proyecto.
                return self.send_error(503)
            self._headers(200, "application/json", len(data), capability=token, director=director)
            if self.command != "HEAD":
                self.wfile.write(data)
            return

        with ExitStack() as stack:
            try:
                stream, content_type, size = stack.enter_context(_asset(route))
            except (OSError, ValueError):
                return self.send_error(404)
            self._headers(200, content_type, size)
            if self.command != "HEAD":
                shutil.copyfileobj(stream, self.wfile)

    do_HEAD = do_GET

    def do_POST(self):
        if self.path not in ("/api/dialogue", "/api/director"):
            return self.send_error(404)
        is_order = self.path == "/api/director"
        director = getattr(self.server, "director", None)
        if is_order:
            header, token = "X-Ultra-Director", director.token if director else None
            other = "X-Ultra-Dialog"
        else:
            header, token = "X-Ultra-Dialog", self.server.chat_token
            other = "X-Ultra-Director"
        if (not self._local() or not self.headers.get("Origin")
                or self.headers.get_all("Sec-Fetch-Site", ["same-origin"]) != ["same-origin"]
                or not self.server.chat_token or not token or other in self.headers
                or self.headers.get_all(header) != [token]):
            return self.send_error(403)
        if (self.headers.get_all("Content-Type") != ["application/json"]
                or "Transfer-Encoding" in self.headers
                or len(self.headers.get_all("Content-Length", [])) != 1):
            return self.send_error(400)
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 65536:
                return self.send_error(413)
            raw = self.rfile.read(length)
            if len(raw) != length:
                return self.send_error(400)
            payload = json.loads(raw.decode("utf-8"), object_pairs_hook=runner._unique_object)
            if is_order:
                return self._director(director, payload)
            request = characters.validate(payload)
        except (ValueError, OSError, RecursionError):
            return self.send_error(400)
        # El servidor sigue atendiendo el plano y las lecturas durante la consulta.
        if not self.server.chat_lock.acquire(blocking=False):
            return self.send_error(429)
        try:
            office = notion_preview.preview(self.server.project)
            reply = characters.ask(office, *request)
            data = json.dumps(dict(reply=reply)).encode()
        except runner.RunnerError as error:
            return self.send_error(504 if error.code == "timeout" else 502)
        except Exception:
            return self.send_error(503)
        finally:
            self.server.chat_lock.release()
        self._headers(200, "application/json", len(data))
        self.wfile.write(data)

    def _director(self, director, payload):
        try:
            data = json.dumps(director.handle(payload)).encode()
        except ValueError:
            return self.send_error(400)
        except OfficeError:
            return self.send_error(409)
        except Exception:
            return self.send_error(503)
        self._headers(200, "application/json", len(data))
        self.wfile.write(data)


class _OfficeServer(ThreadingHTTPServer):
    next_check = 0

    def service_actions(self):
        # El coordinador vive aparte. La recuperación no depende de peticiones
        # de la pestaña ni se dispara al consultar el contrato de Notion.
        if not self.chat_token or not self.director or time.monotonic() < self.next_check:
            return
        self.next_check = time.monotonic() + 10
        self.director.expire()
        try:
            self.director.check_project()
            service.recover_persistent(self.project)
        except (OfficeError, OSError, ValueError, TypeError, KeyError):
            # Otro proceso puede haber tomado el bloqueo durante la comprobación.
            pass


def create_server(project=".", port=8765):
    """El puerto asignado con port=0 se consulta en server.server_port."""
    if not 0 <= port <= 65535:
        raise ValueError("El puerto debe estar entre 0 y 65535.")
    path = Store(project, create=False).project
    server = _OfficeServer(("127.0.0.1", port), _Handler)
    server.project = path
    server.chat_token = secrets.token_urlsafe(32)
    server.chat_lock = threading.Lock()
    server.director = Director(path)
    return server


def serve(project=".", port=8765, *, chat=True):
    with create_server(project, port) as server:
        if not chat:
            server.chat_token = None
            server.director = None
        print(f"Oficina en http://127.0.0.1:{server.server_port}/ · Ctrl+C para salir", flush=True)
        if (_WEB / "plano" / "index.html").is_file():
            print(f"Recorrido 3D en http://127.0.0.1:{server.server_port}/#visita/planificacion", flush=True)
        if not chat:
            print("Solo consultas locales · Codex desactivado", flush=True)
        else:
            print(f"Director general en http://127.0.0.1:{server.server_port}/#sala/direccion", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 130
    return 0
