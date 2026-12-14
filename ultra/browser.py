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


def _project_lock(server):
    if not hasattr(server, "project_lock"):
        vars(server).setdefault("project_lock", threading.RLock())
    return server.project_lock


def _project_token(server):
    if not getattr(server, "project_token", None):
        server.project_token = secrets.token_urlsafe(32)
    return server.project_token


def _browse(path, current):
    """Permite atravesar carpetas como Inicio sin poder elegirlas como proyecto."""
    private = Store(current, create=False).folder.parent
    if path.is_relative_to(private):
        raise OfficeError("Estado privado.")
    folders = sorted((entry for entry in path.iterdir()
                      if not entry.name.startswith(".") and not entry.is_symlink()
                      and entry != private and entry.is_dir()
                      and os.access(entry, os.R_OK | os.X_OK)
                      and not any(ord(c) < 32 for c in entry.name)),
                     key=lambda entry: entry.name.casefold())
    try:
        Store(path, create=False)
    except OfficeError:
        selectable = False
    else:
        selectable = True
    return dict(path=str(path), parent=str(path.parent) if path.parent != path else None,
                folders=[str(entry) for entry in folders], selectable=selectable)


class _Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *_):
        # No guardar URLs ni cabeceras de las consultas.
        pass

    def _headers(self, code, content_type, size, *, capability=None, director=None, project_token=None):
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
        if project_token:
            self.send_header("X-Ultra-Project", project_token)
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
                with _project_lock(self.server):
                    project = self.server.project
                    visiting = route == "/api/visit"
                    project_token = _project_token(self.server) if visiting else None
                    token = self.server.chat_token if visiting else None
                    director = getattr(self.server, "director", None) if token else None
                office = notion_preview.preview(project)
                if visiting:
                    office = dict(office=office, people=characters.portraits(office))
                    if director:
                        office["director"] = director.state()
                data = json.dumps(office).encode()
                if visiting:
                    with _project_lock(self.server):
                        if project_token != self.server.project_token:
                            return self.send_error(409)
            except Exception:
                # Un registro inválido no debe revelar detalles del proyecto.
                return self.send_error(503)
            self._headers(200, "application/json", len(data), capability=token, director=director,
                          project_token=project_token)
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
        if self.path not in ("/api/dialogue", "/api/director", "/api/project"):
            return self.send_error(404)
        is_order = self.path == "/api/director"
        is_project = self.path == "/api/project"
        with _project_lock(self.server):
            project = self.server.project
            director = getattr(self.server, "director", None)
            chat_token = self.server.chat_token
            project_token = _project_token(self.server)
            if is_project:
                header, token = "X-Ultra-Project", project_token
            elif is_order:
                header, token = "X-Ultra-Director", director.token if director and chat_token else None
            else:
                header, token = "X-Ultra-Dialog", chat_token
        channels = {"X-Ultra-Director", "X-Ultra-Dialog", "X-Ultra-Project"}
        if (not self._local() or not self.headers.get("Origin")
                or self.headers.get_all("Sec-Fetch-Site", ["same-origin"]) != ["same-origin"]
                or not token or any(name in self.headers for name in channels - {header})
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
            if is_project:
                return self._project(payload, project_token)
            if is_order:
                return self._director(director, payload)
            request = characters.validate(payload)
            with _project_lock(self.server):
                if project_token != self.server.project_token:
                    return self.send_error(409)
        except (ValueError, OSError, RecursionError):
            return self.send_error(400)
        # El servidor sigue atendiendo el plano y las lecturas durante la consulta.
        if not self.server.chat_lock.acquire(blocking=False):
            return self.send_error(429)
        try:
            office = notion_preview.preview(project)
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

    def _project(self, payload, token):
        if not isinstance(payload, dict) or set(payload) not in (set(), {"path"}, {"browse"}):
            return self.send_error(400)
        try:
            with _project_lock(self.server):
                if token != self.server.project_token:
                    return self.send_error(409)
                current = self.server.project
                enabled = bool(self.server.chat_token)
            result = dict(path=str(current))
            candidate = None
            change = False
            # Leer el disco fuera del bloqueo. Un directorio lento no debe
            # impedir pausar un encargo ni consultar el estado de la oficina.
            if payload:
                value = next(iter(payload.values()))
                if (not isinstance(value, str) or not Path(value).is_absolute()
                        or any(ord(c) < 32 for c in value)):
                    return self.send_error(400)
                value.encode("utf-8")
                path = Path(value).resolve(strict=True)
                if not path.is_dir() or not os.access(path, os.R_OK | os.X_OK):
                    raise OfficeError("Carpeta inaccesible.")
                if "browse" in payload:
                    result = _browse(path, current)
                elif path != current:
                    path = Store(path, create=False).project
                    candidate = Director(path) if enabled else None
                    notion_preview.preview(path)
                    if candidate:
                        candidate.state()
                    result = dict(path=str(path))
                    change = True
            data = json.dumps(result).encode()
            with _project_lock(self.server):
                if token != self.server.project_token:
                    return self.send_error(409)
                if change:
                    if candidate:
                        candidate.check_project()
                    self.server.project = path
                    self.server.director = candidate
                    self.server.chat_token = secrets.token_urlsafe(32) if enabled else None
                    self.server.project_token = secrets.token_urlsafe(32)
                    self.server.next_check = 0
                token = self.server.project_token
        except (OSError, ValueError, RuntimeError):
            return self.send_error(400)
        except Exception:
            return self.send_error(503)
        self._headers(200, "application/json", len(data), project_token=token)
        self.wfile.write(data)

    def _director(self, director, payload):
        try:
            with _project_lock(self.server):
                if director is not getattr(self.server, "director", None) or not self.server.chat_token:
                    return self.send_error(409)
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
        with _project_lock(self):
            if not self.chat_token or not self.director or time.monotonic() < self.next_check:
                return
            self.next_check = time.monotonic() + 10
            director = self.director
        director.expire()
        try:
            director.check_project()
            service.recover_persistent(director.project)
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
