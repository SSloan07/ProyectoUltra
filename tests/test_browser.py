import io
import json
import os
import sys
import tempfile
import unittest
from http.client import HTTPConnection, HTTPResponse
from pathlib import Path
from threading import Lock, Thread
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ultra import __main__, browser, runner
from ultra.store import Store


class BrowserTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        self.project = root / "proyecto privado"
        self.web = root / "web"
        self.state = root / "state"
        self.project.mkdir()
        self.web.mkdir()
        self.server = SimpleNamespace(project=self.project, server_port=8765,
                                      chat_token="token", chat_lock=Lock())
        for guard in (
            patch.dict(os.environ, XDG_STATE_HOME=str(self.state)),
            patch.object(browser, "_WEB", self.web),
        ):
            guard.start()
            self.addCleanup(guard.stop)

    def request(self, path, *, method="GET", host="127.0.0.1:8765", extra="", body=b""):
        # Intercambio HTTP en memoria incluso si el entorno bloquea sockets.
        raw = f"{method} {path} HTTP/1.1\r\nHost: {host}\r\n{extra}\r\n"
        connection = Mock()
        connection.makefile.return_value = io.BytesIO(raw.encode() + body)
        output = bytearray()
        connection.sendall.side_effect = output.extend
        browser._Handler(connection, ("127.0.0.1", 12345), self.server)
        connection.makefile.return_value = io.BytesIO(output)
        with HTTPResponse(connection, method=method) as response:
            response.begin()
            self.assertNotIn("Access-Control-Allow-Origin", response.headers)
            return response.status, response.headers, response.read()

    def test_preview_without_history_then_update(self):
        code, headers, data = self.request("/api/office")
        self.assertEqual(code, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(json.loads(data)["cards"], [])
        self.assertFalse(self.state.exists())
        self.assertFalse(list(self.project.iterdir()))
        store = Store(self.project)
        job = store.create("PRIVADO", quick=True, model=None, timeout=10, retries=0)
        store.save(job)
        previous = {p: p.read_bytes() for p in store.folder.iterdir()}
        code, _, data = self.request("/api/office?project=/otro")
        self.assertEqual(code, 200)
        self.assertEqual(len(json.loads(data)["cards"]), 1)
        self.assertNotIn(b"PRIVADO", data)
        self.assertNotIn(str(self.project).encode(), data)
        self.assertNotIn(job["id"].encode(), data)
        self.assertEqual(previous, {p: p.read_bytes() for p in store.folder.iterdir()})

    def test_assets_and_wasm_headers(self):
        (self.web / "index.html").write_bytes(b"index")
        (self.web / "assets").mkdir()
        (self.web / "assets" / "office.wasm").write_bytes(b"wasm")
        code, headers, body = self.request("/", host="localhost:8765")
        self.assertEqual((code, body), (200, b"index"))
        self.assertIn("'wasm-unsafe-eval'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cross-Origin-Opener-Policy"], "same-origin")
        self.assertEqual(headers["Cross-Origin-Embedder-Policy"], "require-corp")
        code, headers, body = self.request("/assets/office.wasm?v=1")
        self.assertEqual((code, body), (200, b"wasm"))
        self.assertEqual(headers["Content-Type"], "application/wasm")
        self.assertEqual(self.request("/", method="HEAD")[2], b"")

    def dialogue(self, body=None, *, origin="http://127.0.0.1:8765", token="token",
                 content="application/json", extra="", **options):
        if body is None:
            body = json.dumps(dict(role="director", question="¿Cómo vamos?",
                                   history=[])).encode()
        headers = (f"Content-Type: {content}\r\nContent-Length: {len(body)}\r\n"
                   f"X-Ultra-Dialog: {token}\r\n" + extra)
        if origin:
            headers += f"Origin: {origin}\r\n"
        return self.request("/api/dialogue", method="POST", body=body, extra=headers, **options)

    @patch.object(runner, "run")
    def test_visit_is_local_and_codex_is_explicit(self, run):
        store = Store(self.project)
        state = store.create("Integrar Notion PRIVADO", quick=True, model=None, timeout=10, retries=0)
        store.save(state)
        code, headers, data = self.request("/api/visit")
        self.assertEqual(code, 200)
        self.assertNotIn(b"PRIVADO", data)
        self.assertEqual(headers["X-Ultra-Dialog"], "token")
        self.assertNotIn("X-Ultra-Dialog", self.request("/api/office")[1])
        self.assertEqual(json.loads(data)["office"]["version"], 1)
        self.assertNotIn("people", json.loads(self.request("/api/office")[2]))
        self.assertEqual(self.request("/api/dialogue")[0], 404)
        run.assert_not_called()
        run.return_value = {"summary": "El equipo está disponible."}
        status, _, data = self.dialogue()
        self.assertEqual((status, json.loads(data)), (200, {"reply": "El equipo está disponible."}))
        run.assert_called_once()
        (cwd, prompt), args = run.call_args
        self.assertFalse(cwd.exists())
        self.assertNotIn("PRIVADO", prompt)
        self.assertNotIn(str(self.project), prompt)
        self.assertNotIn(state["id"], prompt)
        self.assertIn("¿Cómo vamos?", prompt)
        self.assertIn("Director general", prompt)
        self.assertTrue(args["conversation"])
        self.assertFalse(args["write"])
        self.assertFalse(list(self.project.iterdir()))

    @patch.object(runner, "run")
    def test_chat_denies_implicit_cross_origin_malformed_busy_and_disabled_requests(self, run):
        for args in (dict(origin=None), dict(origin="https://example.com"),
                     dict(host="example.com"), dict(token=""), dict(content="text/plain"),
                     dict(extra="Sec-Fetch-Site: cross-site\r\n"),
                     dict(extra="Transfer-Encoding: chunked\r\n"),
                     dict(extra="X-Ultra-Dialog: token\r\n"),
                     dict(extra="Content-Length: 0\r\n"),
                     dict(body=b"{}"), dict(body=b"x" * 65537), dict(body=b"\xff"),
                     dict(body=b'{"role":"director","role":"lector","question":"a","history":[]}')):
            self.assertGreaterEqual(self.dialogue(**args)[0], 400)
        with self.server.chat_lock:
            self.assertEqual(self.dialogue()[0], 429)
        self.server.chat_token = None
        self.assertNotIn("X-Ultra-Dialog", self.request("/api/visit")[1])
        self.assertEqual(self.dialogue()[0], 403)
        run.assert_not_called()

    @patch.object(runner, "run")
    def test_dialogue_never_discloses_codex_errors_or_retries(self, run):
        run.side_effect = runner.RunnerError("PRIVADO", code="timeout")
        code, _, data = self.dialogue()
        self.assertEqual(code, 504)
        self.assertNotIn(b"PRIVADO", data)
        run.assert_called_once()
        self.assertFalse(self.server.chat_lock.locked())

    def test_optional_godot_frame_only(self):
        folder = self.web / "plano"
        folder.mkdir()
        self.assertEqual(self.request("/plano/index.html", method="HEAD")[0], 404)
        (folder / "index.html").write_bytes(b"office")
        (folder / "private.html").write_bytes(b"PRIVADO")
        code, headers, body = self.request("/plano/index.html")
        self.assertEqual((code, body), (200, b"office"))
        self.assertIn("frame-ancestors 'self'", headers["Content-Security-Policy"])
        self.assertIn("frame-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(self.request("/plano/private.html")[0], 404)
        self.assertEqual(self.request("/plano/index.html", method="HEAD")[0], 200)

    def test_does_not_serve_project_files_links_or_hidden_paths(self):
        private = self.project / "private.js"
        private.write_bytes(b"PRIVADO")
        (self.web / "link.js").symlink_to(private)
        (self.web / "outside").symlink_to(self.project)
        (self.web / ".hidden.js").write_bytes(b"PRIVADO")
        (self.web / "hard.js").hardlink_to(private)
        for path in (
            "/%2e%2e/proyecto%20privado/private.js", "/link.js", "/outside/private.js",
            "/hard.js", "/.hidden.js", "/%00.js", "/private.js", "/api/status",
        ):
            with self.subTest(path=path):
                code, _, body = self.request(path)
                self.assertEqual(code, 404)
                self.assertNotIn(b"PRIVADO", body)

    def test_local_read_only_and_generic_errors(self):
        with patch.object(browser.notion_preview, "preview", side_effect=ValueError("PRIVADO")) as get:
            for options in (
                {"host": "external.invalid:8765"}, {"host": "localhost:8766"},
                {"extra": "Host: localhost:8765\r\n"}, {"extra": "Origin: https://external.invalid\r\n"},
                {"method": "POST"}, {"method": "OPTIONS"},
            ):
                self.assertGreaterEqual(self.request("/api/office", **options)[0], 400)
            get.assert_not_called()
            code, _, data = self.request("/api/office")
            self.assertEqual(code, 503)
            self.assertNotIn(b"PRIVADO", data)

    def test_command_and_interrupt(self):
        with patch.object(browser, "create_server") as create:
            server = create.return_value.__enter__.return_value
            server.serve_forever.side_effect = KeyboardInterrupt
            with patch.object(sys, "argv", ["ultra", "oficina"]), patch("builtins.print"):
                self.assertEqual(__main__.main(), 130)
            create.assert_called_once_with(".", 8765)
            create.return_value.__exit__.assert_called_once()
        for invalid in (-1, 65536):
            with self.assertRaises(ValueError):
                browser.create_server(self.project, invalid)

    def test_command_can_refuse_all_codex_traffic(self):
        with patch.object(browser, "create_server") as create:
            server = create.return_value.__enter__.return_value
            server.serve_forever.side_effect = KeyboardInterrupt
            with patch.object(sys, "argv", ["ultra", "oficina", "--sin-codex"]), patch("builtins.print"):
                self.assertEqual(__main__.main(), 130)
            self.assertIsNone(server.chat_token)

    def test_loopback_and_ephemeral_port(self):
        try:
            server = browser.create_server(self.project, 0)
        except PermissionError:
            self.skipTest("El entorno bloquea los sockets locales.")
        with server:
            self.assertEqual(server.server_address, ("127.0.0.1", server.server_port))
            thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            thread.start()
            connection = HTTPConnection(*server.server_address, timeout=5)
            try:
                connection.request("GET", "/api/office")
                with connection.getresponse() as response:
                    self.assertEqual(json.load(response)["cards"], [])
            finally:
                connection.close()
                server.shutdown()
                thread.join(timeout=2)
            self.assertFalse(self.state.exists())
