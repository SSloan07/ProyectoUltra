"""Las acciones de Rafael requieren una confirmación local de un solo uso."""

import json
import os
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from threading import Thread
from unittest.mock import patch

from ultra import browser, director, service
from ultra.store import OfficeError, Store
from . import test_browser, test_cli


class DirectorTests(unittest.TestCase):
    def setUp(self):
        self.http = test_browser.BrowserTests()
        self.http.setUp()
        self.addCleanup(self.http.doCleanups)
        self.project = self.http.project
        self.server = self.http.server
        self.control = self.server.director = director.Director(self.project)
        self.draft = dict(role="director", action="prepare", objective="Revisa el API PRIVADO",
                          minutes=30, max_turns=6, plan=False)

    def post(self, payload, *, origin="http://127.0.0.1:8765", token=None, extra="", **kwargs):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        headers = (f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n"
                   f"X-Ultra-Director: {self.control.token if token is None else token}\r\n" + extra)
        if origin:
            headers += f"Origin: {origin}\r\n"
        return self.http.request("/api/director", method="POST", body=body, extra=headers, **kwargs)

    def start_order(self):
        status, _, body = self.post(self.draft)
        self.assertEqual(status, 200)
        return dict(action="start", role="director", ticket=json.loads(body)["ticket"])

    def project_request(self, token, payload):
        body = json.dumps(payload).encode()
        headers = (f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n"
                   f"X-Ultra-Project: {token}\r\nOrigin: http://127.0.0.1:8765\r\n")
        return self.http.request("/api/project", method="POST", body=body, extra=headers)

    def test_project_selection_rejects_invalid_paths_without_switching(self):
        token = self.http.request("/api/visit")[1]["X-Ultra-Project"]
        self.assertNotIn("X-Ultra-Project", self.http.request("/api/office")[1])
        self.assertEqual(self.project_request(self.control.token, {})[0], 403)
        file = self.http.web / "archivo"
        file.touch()
        link = self.http.web / "enlace"
        link.symlink_to("/", target_is_directory=True)
        for path in ("/", os.path.expanduser("~"), str(file), str(link),
                     str(self.http.web / "ausente"), "relativa"):
            with self.subTest(path=path):
                self.assertEqual(self.project_request(token, {"path": path})[0], 400)
                self.assertEqual(self.server.project, self.project)
        status, _, body = self.project_request(token, {"browse": str(self.project.parent)})
        self.assertEqual(status, 200)
        self.assertIn(str(self.project), json.loads(body)["folders"])
        self.assertEqual(json.loads(self.project_request(token, {})[2])["path"], str(self.project))
        self.assertIs(self.server.director, self.control)
        self.assertFalse(self.http.state.exists())

    def test_project_browser_lists_only_folders_and_keeps_paths_local(self):
        _, headers, visit = self.http.request("/api/visit")
        token = headers["X-Ultra-Project"]
        self.assertNotIn(str(self.project), visit.decode())
        self.assertNotIn(str(self.project), self.http.request("/api/office")[2].decode())
        for name in ("Carpeta <uno>", "datos", ".oculta"):
            (self.project / name).mkdir()
        (self.project / "secreto.txt").touch()
        (self.project / "acceso directo").symlink_to(self.http.web)
        status, response, body = self.project_request(token, {"browse": str(self.project)})
        self.assertEqual(status, 200)
        self.assertEqual(response["X-Ultra-Project"], token)
        self.assertEqual(json.loads(body), {
            "path": str(self.project), "parent": str(self.project.parent), "selectable": True,
            "folders": [str(self.project / "Carpeta <uno>"), str(self.project / "datos")]})
        # Un antecesor del estado permite explorar otros proyectos, sin poder
        # usarlo como destino ni exponer los registros privados de la oficina.
        private = self.http.state / "proyectoultra"
        private.mkdir(parents=True)
        state = json.loads(self.project_request(token, {"browse": str(self.http.state)})[2])
        self.assertFalse(state["selectable"])
        self.assertEqual(state["folders"], [])
        for key in ("path", "browse"):
            self.assertEqual(self.project_request(token, {key: str(private)})[0], 400)
        self.assertIs(self.control, self.server.director)

    def test_switch_while_codex_is_disabled_cannot_enable_orders_or_recovery(self):
        self.server.chat_token = self.server.director = None
        first = self.http.request("/api/visit")[1]["X-Ultra-Project"]
        status, headers, _ = self.project_request(first, {"path": str(self.http.web)})
        self.assertEqual(status, 200)
        self.assertNotEqual(first, headers["X-Ultra-Project"])
        _, latest, _ = self.http.request("/api/visit")
        self.assertEqual(latest["X-Ultra-Project"], headers["X-Ultra-Project"])
        self.assertNotIn("X-Ultra-Dialog", latest)
        self.assertNotIn("X-Ultra-Director", latest)
        self.assertEqual(self.post(self.draft)[0], 403)
        with patch.object(service, "recover_persistent") as recover:
            browser._OfficeServer.service_actions(self.server)
            recover.assert_not_called()
        self.assertFalse(self.http.state.exists())

    def test_slow_change_cannot_replace_a_newer_selection(self):
        token = self.http.request("/api/visit")[1]["X-Ultra-Project"]
        other = self.http.web / "otro"
        other.mkdir()
        preview = browser.notion_preview.preview

        def switch_during_validation(project):
            if project == self.http.web:
                self.assertEqual(self.project_request(token, {"path": str(other)})[0], 200)
            return preview(project)

        with patch.object(browser.notion_preview, "preview", switch_during_validation):
            self.assertEqual(self.project_request(token, {"path": str(self.http.web)})[0], 409)
        self.assertEqual(self.server.project, other)
        self.assertEqual(self.server.director.project, other)
        self.assertFalse(self.http.state.exists())

    @patch.object(service, "_spawn")
    def test_switch_same_name_isolates_history_orders_and_running_job(self, spawn):
        other = self.http.web / self.project.name
        other.mkdir()
        first = self.http.request("/api/visit")[1]["X-Ultra-Project"]
        old_order = self.start_order()
        self.assertEqual(self.project_request(first, {"path": str(other)})[0], 200)
        second = self.http.request("/api/visit")[1]["X-Ultra-Project"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.project_request(first, {"path": str(self.project)})[0], 403)
        self.assertEqual(self.post(old_order)[0], 403)
        self.control = self.server.director
        self.assertEqual(self.post(old_order)[0], 409)
        self.assertEqual(self.post(self.start_order())[0], 200)
        store = Store(other, create=False)
        job = store.latest()
        self.assertEqual(job["project"], str(other))
        self.assertEqual(job["status"], "running")
        visit = json.loads(self.http.request("/api/visit")[2])
        self.assertEqual(len(visit["office"]["cards"]), 1)
        pause = dict(role="director", action="pause", ref=visit["director"]["current"]["ref"])
        self.assertEqual(self.project_request(second, {"path": str(self.project)})[0], 200)
        self.control = self.server.director
        self.assertEqual(self.post(old_order)[0], 409)
        self.assertEqual(self.post(pause)[0], 409)
        self.assertEqual(json.loads(self.http.request("/api/office")[2])["cards"], [])
        self.assertEqual(store.latest(), job)
        self.assertFalse(store.stop_marker(job).exists())
        spawn.assert_called_once()

    def test_switch_keeps_detached_workers_and_histories_independent(self):
        first, second = test_cli.CliTests(), test_cli.CliTests()
        for fixture in (first, second):
            fixture.setUp()
            self.addCleanup(fixture.doCleanups)
        self.assertEqual(first.project.name, second.project.name)

        def switch(fixture):
            token = self.http.request("/api/visit")[1]["X-Ultra-Project"]
            status, _, body = self.project_request(token, {"path": str(fixture.project)})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["path"], str(fixture.project))
            self.control = self.server.director
            return json.loads(self.http.request("/api/visit")[2])["office"]["cards"]

        def launch(fixture, suffix):
            self.draft["objective"] = f"{test_cli.OBJECTIVE} {suffix}"
            # Cada proceso hereda únicamente el ejecutable simulado de su carpeta.
            with patch.dict(os.environ, PATH=fixture.env["PATH"]):
                self.assertEqual(self.post(self.start_order())[0], 200)
            fixture.wait_for(lambda: bool(fixture.calls()))

        with patch.dict(os.environ, first.env, clear=True):
            a = Store(first.project, create=False)
            b = Store(second.project, create=False)
            self.assertEqual(switch(first), [])
            latch = first.root / "wait"
            latch.touch()
            try:
                launch(first, "A")
                ref = self.control.state()["current"]["ref"]
                self.assertTrue(a.busy())
                self.assertEqual(switch(second), [])
                pause = dict(role="director", action="pause", ref=ref)
                self.assertEqual(self.post(pause)[0], 409)
                self.assertTrue(a.busy())
                self.assertFalse(a.stop_marker(a.latest()).exists())
            finally:
                latch.unlink(missing_ok=True)
                first.wait_for(lambda: not a.busy())
            self.assertEqual(a.latest()["status"], "completed")
            self.assertEqual(json.loads(self.http.request("/api/office")[2])["cards"], [])
            launch(second, "B")
            second.wait_for(lambda: not b.busy())
            self.assertEqual(b.latest()["status"], "completed")
            cards_b = json.loads(self.http.request("/api/office")[2])["cards"]
            cards_a = switch(first)
            self.assertEqual((len(cards_a), len(cards_b)), (1, 1))
            self.assertNotEqual(cards_a[0]["key"], cards_b[0]["key"])
            self.assertEqual(switch(second), cards_b)
            for fixture, store, suffix in ((first, a, "A"), (second, b, "B")):
                self.assertEqual([job["objective"] for job in store.history()],
                                 [f"{test_cli.OBJECTIVE} {suffix}"])
                self.assertEqual(store.latest()["project"], str(fixture.project))
                self.assertEqual((fixture.project / "guía.md").read_text(), "Hecho")
                with browser.notion_preview.permissions.registry(store, read_only=True) as records:
                    self.assertEqual(records, {})

    def test_delayed_visit_does_not_return_previous_project(self):
        token = self.http.request("/api/visit")[1]["X-Ultra-Project"]
        preview = browser.notion_preview.preview

        def switch_during_preview(project):
            result = preview(project)
            if project == self.project:
                self.assertEqual(self.project_request(token, {"path": str(self.http.web)})[0], 200)
            return result

        with patch.object(browser.notion_preview, "preview", switch_during_preview):
            status, headers, _ = self.http.request("/api/visit")
        self.assertEqual(status, 409)
        self.assertNotIn("X-Ultra-Project", headers)
        self.assertEqual(self.server.project, self.http.web)
        self.assertEqual(self.http.request("/api/visit")[0], 200)

    def test_separate_capability_read_only_preview_and_no_private_history(self):
        _, headers, data = self.http.request("/api/visit")
        self.assertEqual(headers["X-Ultra-Director"], self.control.token)
        self.assertNotEqual(headers["X-Ultra-Director"], headers["X-Ultra-Dialog"])
        self.assertTrue(json.loads(data)["director"]["can_start"])
        self.assertNotIn("X-Ultra-Director", self.http.request("/api/office")[1])
        self.assertNotIn("director", json.loads(self.http.request("/api/office")[2]))
        self.assertEqual(self.http.request("/api/director")[0], 404)
        self.assertFalse(self.http.state.exists())
        self.server.chat_token = None
        _, headers, data = self.http.request("/api/visit")
        self.assertNotIn("X-Ultra-Director", headers)
        self.assertNotIn("director", json.loads(data))
        self.assertEqual(self.post(self.draft)[0], 403)
        self.assertFalse(self.http.state.exists())

    @patch.object(service, "_spawn")
    def test_no_action_for_foreign_or_malformed_inputs(self, spawn):
        for opts in (dict(origin=None), dict(origin="https://example.org"), dict(token="token"),
                     dict(extra="X-Ultra-Dialog: token\r\n"), dict(host="localhost:8766"),
                     dict(extra=f"X-Ultra-Director: {self.control.token}\r\n"),
                     dict(extra="Sec-Fetch-Site: same-origin\r\nSec-Fetch-Site: cross-site\r\n")):
            self.assertEqual(self.post(self.draft, **opts)[0], 403)
        for change in (dict(role="analista"), dict(action="resume"), dict(approve=True),
                       dict(max_turns=True), dict(minutes=1441), dict(max_turns=2),
                       dict(path="/otro"), dict(note="Sí"), dict(plan=1), dict(objective="  "),
                       dict(objective="\x00"), dict(objective="\ud800"), dict(objective="a"*1201)):
            with self.subTest(change=change):
                self.assertEqual(self.post({**self.draft, **change})[0], 400)
        for bad in ([], None, b'{"role":"director","role":"director"}',
                    dict(role="director", action="start", ticket=[])):
            self.assertEqual(self.post(bad)[0], 400)
        self.assertFalse(self.http.state.exists())
        spawn.assert_not_called()

    @patch.object(service, "_spawn")
    def test_prepare_is_read_only_then_confirm_exactly_once(self, spawn):
        order = self.start_order()
        self.assertFalse(self.http.state.exists())
        self.assertEqual(self.post({**order, "minutes": 10})[0], 400)
        self.assertEqual(self.post({**order, "objective": "otro"})[0], 400)
        spawn.assert_not_called()
        status, _, body = self.post(order)
        self.assertEqual(status, 200)
        store = Store(self.project)
        job = store.latest()
        self.assertEqual(job["objective"], self.draft["objective"])
        self.assertEqual(job["persistent"]["max_turns"], 6)
        self.assertFalse(job["plan"])
        self.assertEqual(self.post(order)[0], 409)
        self.assertEqual(self.post(self.draft)[0], 409)
        spawn.assert_called_once()
        for public in (body, self.http.request("/api/visit")[2], self.http.request("/api/office")[2]):
            for secret in ("PRIVADO", str(self.project), job["id"], order["ticket"]):
                self.assertNotIn(secret, public.decode())
        self.assertEqual(self.http.request("/api/office")[0], 200)
        self.assertEqual(len(list(store.history())), 1)

    def test_ticket_is_bound_to_server_current_job_and_expiry(self):
        order = self.start_order()
        other = director.Director(self.project)
        with self.assertRaises(OfficeError):
            other.handle(order)
        with patch("time.monotonic", return_value=time.monotonic() + director.TTL + 1):
            self.assertEqual(self.post(order)[0], 409)
        self.assertFalse(self.http.state.exists())
        order = self.start_order()
        store = Store(self.project)
        old = store.create("Otra", quick=True, model=None, timeout=2, retries=0)
        old.update(status="paused")
        store.save(old)
        self.assertEqual(self.post(order)[0], 409)
        self.assertEqual(store.latest()["id"], old["id"])

    def test_parallel_confirmation_only_spawns_one_worker(self):
        order = self.start_order()
        def attempt(_):
            try:
                self.control.handle(order)
                return True
            except OfficeError:
                return False
        with patch.object(service, "_spawn") as spawn, ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(4))), 1)
            spawn.assert_called_once()

    def test_replacing_directory_invalidates_draft_and_recovery(self):
        order = self.start_order()
        self.project.rename(self.project.with_name("anterior"))
        self.project.mkdir()
        self.server.next_check = 0
        with patch.object(service, "_spawn") as spawn, patch.object(service, "recover_persistent") as recover:
            self.assertEqual(self.post(order)[0], 409)
            self.assertEqual(self.http.request("/api/visit")[0], 503)
            browser._OfficeServer.service_actions(self.server)
            spawn.assert_not_called()
            recover.assert_not_called()
        self.assertFalse(self.http.state.exists())

    def test_web_resume_never_approves_a_plan_or_bypasses_a_clarification(self):
        with patch.object(service, "_spawn"):
            self.control.handle(self.start_order())
        store = Store(self.project)
        job = store.latest()
        job.update(status="paused", plan=True, awaiting_approval=True)
        store.save(job)
        for action in ("resume", "pause", "approve"):
            current = self.control.state()["current"]
            self.assertFalse(current["can_resume"])
            self.assertEqual(current["attention"], "plan")
            self.assertGreaterEqual(self.post(dict(action=action, role="director", ref=current["ref"]))[0], 400)
        job.update(plan=False, awaiting_approval=False)
        job["tasks"][0].update(state="blocked", reason="decision", message="SECRETO")
        store.save(job)
        current = self.control.state()["current"]
        self.assertEqual(current["attention"], "decision")
        self.assertNotIn("SECRETO", json.dumps(current))
        self.assertEqual(self.post(dict(action="resume", role="director", ref=current["ref"]))[0], 409)
        self.assertEqual(self.http.request("/api/office")[0], 200)
        self.assertEqual(json.loads(self.http.request("/api/office")[2])["weekly"]["pending_decisions"], 1)

    def test_old_controls_cannot_pause_or_resume_a_later_launch(self):
        with patch.object(service, "_spawn"):
            self.control.handle(self.start_order())
            store = Store(self.project)
            with store.lock():
                pause = dict(action="pause", role="director", ref=self.control.state()["current"]["ref"])
            job = store.latest()
            job.update(status="paused")
            store.save(job)
            resume = dict(action="resume", role="director", ref=self.control.state()["current"]["ref"])
            self.assertEqual(self.post(resume)[0], 200)
            with store.lock():
                self.assertEqual(self.post(pause)[0], 409)
                self.assertFalse(store.stop_marker(job).exists())
            self.assertEqual(self.post(resume)[0], 409)

    def test_supervisor_is_independent_of_get_and_disabled_in_read_only_mode(self):
        self.server.next_check = 0
        with patch.object(service, "recover_persistent") as recover:
            self.http.request("/api/visit")
            self.http.request("/api/office")
            recover.assert_not_called()
            browser._OfficeServer.service_actions(self.server)
            browser._OfficeServer.service_actions(self.server)
            recover.assert_called_once_with(self.project)
            self.server.chat_token = None
            self.server.next_check = 0
            browser._OfficeServer.service_actions(self.server)
            recover.assert_called_once()


class DetachedWorkerTests(unittest.TestCase):
    def test_close_browser_and_server_then_release_worker_and_reopen(self):
        fixture = test_cli.CliTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with patch.dict(os.environ, fixture.env, clear=True):
            try:
                server = browser.create_server(fixture.project, 0)
            except PermissionError:
                self.skipTest("El entorno bloquea los sockets locales.")
            store = Store(fixture.project, create=False)
            latch = fixture.root / "wait"
            latch.touch()
            with server:
                thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
                thread.start()
                origin = f"http://127.0.0.1:{server.server_port}"

                def send(method, path, payload=None, token=None):
                    conn = HTTPConnection(*server.server_address, timeout=5)
                    headers = {"Origin": origin, "Content-Type": "application/json"}
                    if token:
                        headers["X-Ultra-Director"] = token
                    try:
                        conn.request(method, path, None if payload is None else json.dumps(payload), headers)
                        with conn.getresponse() as response:
                            self.assertEqual(response.status, 200)
                            return response.headers, json.loads(response.read())
                    finally:
                        conn.close()

                try:
                    headers, _ = send("GET", "/api/visit")
                    token = headers["X-Ultra-Director"]
                    _, draft = send("POST", "/api/director", dict(
                        role="director", action="prepare", objective=test_cli.OBJECTIVE,
                        minutes=10, max_turns=6, plan=False), token)
                    _, view = send("POST", "/api/director", dict(
                        role="director", action="start", ticket=draft["ticket"]), token)
                    self.assertEqual(view["current"]["status"], "running")
                    fixture.wait_for(lambda: len(fixture.calls()) == 1)
                finally:
                    server.shutdown()
                    thread.join(timeout=3)
            self.assertTrue(store.busy())
            latch.unlink()
            fixture.wait_for(lambda: not store.busy())
            with browser.create_server(fixture.project, 0) as other:
                state = other.director.state()["current"]
                self.assertEqual((state["status"], state["used"]), ("completed", 3))
                self.assertNotEqual(other.director.token, token)
                self.assertEqual((fixture.project / "guía.md").read_text(), "Hecho")
