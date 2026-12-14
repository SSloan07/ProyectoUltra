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
