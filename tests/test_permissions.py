import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from ultra import engine, permissions, runner, service
from ultra.store import OfficeError, Store


class PermissionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.project = root / "project"
        self.project.mkdir()
        self.start_patch(patch.dict(os.environ, XDG_STATE_HOME=str(root / "state")))
        self.start_patch(patch("builtins.print"))
        self.store = Store(self.project)
        self.job = self.store.create("test", quick=True, model=None, timeout=1, retries=0)
        self.job["queue"] = ["ejecucion"]
        self.store.save(self.job)
        self.execute = Mock(return_value=True)
        self.start_patch(patch.dict(permissions.OPERATIONS, {
            category: permissions.Operation(category, "example.invalid", ("demo==1.0",),
                                            "Prueba", self.execute)
            for category in ("internet", "install", "external")
        }))

    def start_patch(self, context):
        self.addCleanup(context.stop)
        return context.start()

    def latest(self):
        return service.list_permissions(self.project, self.job["id"])[0]

    def decide(self, approve):
        return service.decide_permission(self.project, self.latest()["id"], approve)

    def request(self, action, name="internet"):
        with self.store.lock(), patch.object(permissions.time, "sleep", side_effect=action):
            permissions.request(self.store, self.job, name)
        return self.latest()

    def test_private_state_cannot_be_selected_as_project(self):
        def review(_):
            state_root = self.store.folder.parent
            folder = self.store.folder / "permissions"
            registry = folder / "registry.json"
            original = registry.read_bytes()
            entries = set(state_root.iterdir())
            alias = self.project.parent / "alias"
            alias.symlink_to(folder)
            with patch.object(service, "_launch") as launch:
                for project in (state_root.parent, state_root, self.store.folder,
                                folder, alias):
                    with self.subTest(project=project), self.assertRaisesRegex(
                            OfficeError, "solaparse"):
                        service.start(project, "Actualizar registro", quick=True,
                                      background=False)
                launch.assert_not_called()
            self.assertEqual(set(state_root.iterdir()), entries)
            self.assertEqual(registry.read_bytes(), original)
            self.assertEqual(self.latest()["status"], "pending")
            self.decide(False)

        self.assertEqual(self.request(review, "install")["status"], "rejected")
        self.execute.assert_not_called()

    def test_project_state_cannot_redirect_permissions(self):
        other = self.project.parent / "other"
        other.mkdir()
        stale = Store(other)
        stale.folder.rmdir()
        stale.folder.symlink_to(self.store.folder)

        def review(_):
            key = self.latest()["id"]
            for attempt in (
                lambda: service.list_permissions(other),
                lambda: service.get_permission(other, key),
                lambda: service.decide_permission(other, key, True),
                lambda: permissions.request(stale, self.job, "install"),
            ):
                with self.assertRaisesRegex(OfficeError, "enlaces"):
                    attempt()
            self.assertEqual(self.latest()["status"], "pending")
            self.decide(False)

        self.assertEqual(self.request(review, "install")["status"], "rejected")
        self.execute.assert_not_called()
        with patch.dict(os.environ, XDG_STATE_HOME=str(stale.folder / "nested")):
            with self.assertRaises(OfficeError):
                Store(self.project)
        self.assertFalse((self.store.folder / "nested").exists())

    def test_permission_request_cannot_publish_edits(self):
        path = self.project / "response"
        answer = dict(summary="test", specialists=[], verdict="blocked", permission="install",
                      edits=[dict(path="app.py", before="", after="test")])
        path.write_text(json.dumps(answer))
        with self.assertRaises(runner.RunnerError):
            runner._read_result(path, ("install",), write=True)
        path.write_text(json.dumps(dict(answer, edits=[])))
        self.assertEqual(runner._read_result(path, ("install",), write=True)["permission"],
                         "install")

    def test_concurrent_decisions(self):
        def choose(value):
            try:
                return self.decide(value)["status"]
            except OfficeError:
                return None

        def race(_):
            self.execute.assert_not_called()
            with self.assertRaises(OfficeError), self.store.lock():
                self.fail()
            with ThreadPoolExecutor(2) as pool:
                decisions = list(pool.map(choose, [True, False]))
            self.assertEqual(decisions.count(None), 1)

        row = self.request(race)
        self.assertIn(row["status"], ("consumed", "rejected"))
        self.assertEqual(self.execute.call_count, int(row["status"] == "consumed"))
        with self.assertRaises(OfficeError):
            self.decide(True)
        self.assertEqual(len(list(self.store.history())), 1)

    def test_denial_pause_and_expiration(self):
        with self.assertRaises(OfficeError):
            service.decide_permission(self.project, "missing", "yes")
        self.assertEqual(self.request(lambda _: self.decide(False))["status"], "rejected")
        with patch.object(permissions.time, "time", return_value=1000) as clock:
            def expire(_):
                self.decide(True)
                clock.return_value += permissions.TTL
            self.assertEqual(self.request(expire, "install")["status"], "expired")
        row = self.request(lambda _: service.pause(self.project, self.job["id"]), "external")
        self.assertEqual(row["status"], "cancelled")
        self.execute.assert_not_called()

    def test_scope_changed_after_decision(self):
        def change(_):
            row = self.decide(True)
            with permissions.registry(self.store) as records:
                records[row["id"]]["arguments"] = ["other"]
        self.assertEqual(self.request(change)["status"], "cancelled")
        self.execute.assert_not_called()

    def test_invalid_decision_time_never_consumed(self):
        def change(_):
            row = self.decide(True)
            with permissions.registry(self.store) as records:
                records[row["id"]]["decided_at"] = timestamp

        with patch.object(permissions.time, "time", return_value=1000):
            for timestamp in (None, True, 999, 1001, 1000 + permissions.TTL):
                with self.subTest(timestamp=timestamp):
                    self.assertEqual(self.request(change)["status"], "cancelled")
        self.execute.assert_not_called()

    def test_expiry_between_refresh_and_decision(self):
        def expire(_):
            row = self.latest()
            with patch.object(permissions.time, "time",
                              side_effect=[row["created_at"], row["expires_at"]]):
                with self.assertRaises(OfficeError):
                    service.decide_permission(self.project, row["id"], True)

        self.assertEqual(self.request(expire)["status"], "expired")
        self.execute.assert_not_called()

    def test_interruption_after_approval_before_consumption(self):
        def interrupt(_):
            self.decide(True)
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.request(interrupt)
        self.assertEqual(self.latest()["status"], "cancelled")
        self.assertEqual(self.request(lambda _: self.decide(False))["status"], "rejected")
        self.execute.assert_not_called()

    def test_runner_rejects_extra_fields_and_unknown_actions(self):
        path = self.project / "result"
        answer = dict(summary="test", specialists=[], verdict="blocked", permission="install")
        path.write_text(json.dumps(answer))
        self.assertEqual(runner._read_result(path, ("install",)), answer)
        for extra in (dict(permission="other"), dict(approve=True), dict(verdict="ok")):
            path.write_text(json.dumps({**answer, **extra}))
            with self.assertRaises(runner.RunnerError):
                runner._read_result(path, ("install",))

    def test_same_turn_until_all_results(self):
        answers = [dict(summary="test", specialists=[], verdict="blocked", permission=name)
                   for name in permissions.OPERATIONS]
        answers.append(dict(summary="done", specialists=[], verdict="ok"))
        # El turno aislado de esta prueba carece de revisión final.
        with self.store.lock() as fd, patch.object(runner, "run", side_effect=answers) as run, \
                patch.object(permissions.time, "sleep", side_effect=lambda _: self.decide(True)):
            self.assertEqual(engine.work(self.store, self.job, fd), 1)
        self.assertEqual(self.store.latest()["status"], "blocked")
        self.assertEqual(self.execute.call_count, 3)
        self.assertEqual(len(self.store.latest()["steps"]), 1)
        self.assertIn("success", run.call_args.args[1])
        self.assertEqual(run.call_args.kwargs["operations"], ())
        self.assertEqual(self.latest()["result"], "success")

    def test_registered_request_survives_restart_without_new_model_call(self):
        with self.store.lock():
            key = permissions.register(self.store, self.job, "install")
        self.assertEqual(self.latest()["status"], "pending")
        restored = Store(self.project)
        with restored.lock():
            job = restored.latest()
            self.assertEqual(permissions.pending(restored, job)[0]["id"], key)
            service.decide_permission(self.project, key, True)
            self.assertTrue(permissions.consume(restored, job, key))
            self.assertTrue(permissions.consume(restored, job, key))
        self.execute.assert_called_once_with(self.project)
        self.assertEqual(self.latest()["result"], "success")

    def test_engine_reuses_registered_request_after_interrupted_wait(self):
        request = dict(summary="Solicitud", specialists=[], verdict="blocked", permission="install")
        done = dict(summary="Hecho", specialists=[], verdict="ok")
        with self.store.lock() as fd, patch.object(runner, "run", return_value=request) as model, \
                patch.object(permissions, "wait", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                engine.work(self.store, self.job, fd)
            model.assert_called_once()
        rows = service.list_permissions(self.project, self.job["id"])
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["task_id"], self.job["tasks"][0]["id"])
        self.assertEqual(row["operation"], "install")
        self.execute.assert_not_called()

        with patch.object(service.signal, "signal"), patch.object(runner, "run") as model, \
                patch.object(permissions.time, "sleep", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                service.resume(self.project, self.job["id"], background=False)
            model.assert_not_called()
        self.assertEqual(service.list_permissions(self.project, self.job["id"]), rows)
        self.assertEqual(Store(self.project).latest()["steps"], [])
        self.execute.assert_not_called()
        service.decide_permission(self.project, row["id"], True)
        with self.assertRaises(OfficeError):
            service.decide_permission(self.project, row["id"], False)
        with patch.object(service.signal, "signal"), \
                patch.object(runner, "run", side_effect=[done]) as model:
            # El turno aislado termina sin revisión final.
            self.assertEqual(service.resume(self.project, self.job["id"], background=False), 1)
            model.assert_called_once()
            self.assertIn("success", model.call_args.args[1])
            self.assertNotIn("install", model.call_args.kwargs["operations"])
        self.execute.assert_called_once_with(self.project)
        saved = Store(self.project).latest()
        self.assertEqual([step["task_id"] for step in saved["steps"]], [row["task_id"]])
        final = service.list_permissions(self.project, self.job["id"])
        self.assertEqual(len(final), 1)
        self.assertEqual((final[0]["id"], final[0]["status"], final[0]["result"]),
                         (row["id"], "consumed", "success"))
        with self.assertRaises(OfficeError):
            service.decide_permission(self.project, row["id"], True)
        self.execute.assert_called_once_with(self.project)

    def test_sigterm_preserves_one_request_across_two_restarts(self):
        request = dict(summary="Solicitud", specialists=[], verdict="blocked",
                       permission="install")
        done = dict(summary="Hecho", specialists=[], verdict="ok")
        job_id = self.job["id"]

        with patch.object(service.signal, "signal") as install_handler:
            def terminate(_):
                signum, handler = install_handler.call_args.args
                self.assertEqual(signum, service.signal.SIGTERM)
                self.assertIs(handler, service.interrupt)
                handler(signum, None)

            with patch.object(runner, "run", side_effect=[request]) as model, \
                    patch.object(permissions.time, "sleep", side_effect=terminate):
                self.assertEqual(service.resume(self.project, job_id, background=False), 130)
                model.assert_called_once()
                rows = service.list_permissions(self.project, job_id)
                self.assertEqual(len(rows), 1)
                row = rows[0]
                self.assertEqual(row["status"], "pending")
                self.assertEqual(row["task_id"], self.job["tasks"][0]["id"])
                self.assertEqual(row["operation"], "install")
                self.assertEqual(service.resume(self.project, job_id, background=False), 130)
                model.assert_called_once()
                self.assertEqual(service.list_permissions(self.project, job_id), rows)
                saved = Store(self.project).latest()
                self.assertEqual(saved["status"], "paused")
                self.assertEqual(saved["steps"], [])
                self.execute.assert_not_called()

            service.decide_permission(self.project, row["id"], True)
            with self.assertRaises(OfficeError):
                service.decide_permission(self.project, row["id"], False)
            with patch.object(runner, "run", side_effect=[done]) as model:
                # El turno aislado carece de revisión final.
                self.assertEqual(service.resume(self.project, job_id, background=False), 1)
                model.assert_called_once()
                self.assertIn("success", model.call_args.args[1])
                self.assertNotIn("install", model.call_args.kwargs["operations"])

        self.execute.assert_called_once_with(self.project)
        final = service.list_permissions(self.project, job_id)
        self.assertEqual(len(final), 1)
        self.assertEqual((final[0]["id"], final[0]["status"], final[0]["result"]),
                         (row["id"], "consumed", "success"))
        saved = Store(self.project).latest()
        self.assertNotIn("process_interrupted", saved)
        self.assertEqual([step["task_id"] for step in saved["steps"]], [row["task_id"]])

    def test_only_lock_owner_can_consume_after_restart(self):
        with self.store.lock():
            key = permissions.register(self.store, self.job, "install")
            self.decide(True)
            other = Store(self.project)
            with self.assertRaises(OfficeError):
                permissions.consume(other, other.latest(), key)
            self.execute.assert_not_called()
            self.assertEqual(self.latest()["status"], "approved")
        restored = Store(self.project)
        with restored.lock(), ThreadPoolExecutor(2) as pool:
            job = restored.latest()
            results = list(pool.map(lambda _: permissions.consume(restored, job, key), range(2)))
        self.assertEqual(results, [True, True])
        self.execute.assert_called_once_with(self.project)
        self.assertEqual(self.latest()["result"], "success")
        with self.assertRaises(OfficeError):
            service.decide_permission(self.project, key, False)

    def test_changed_catalog_before_registration_is_rejected(self):
        scope = permissions.catalog(self.store)["install"].scope()
        scope["target"] = "otro destino"
        with self.store.lock(), self.assertRaises(OfficeError):
            permissions.register(self.store, self.job, "install", expected_scope=scope)
        self.assertEqual(service.list_permissions(self.project), [])
        self.execute.assert_not_called()

    def test_restored_job_does_not_reuse_consumed_approval(self):
        checkpoint = json.loads(json.dumps(self.job))
        row = self.request(lambda _: self.decide(True), "install")
        self.assertEqual(row["result"], "success")
        restored = Store(self.project)
        with restored.lock():
            restored.save(checkpoint)
        for _ in range(2):
            restored = Store(self.project)
            with restored.lock():
                job = restored.latest()
                self.assertEqual(permissions.pending(restored, job), [])
                self.assertEqual(permissions.outcomes(restored, job), [("install", "success")])
                with self.assertRaises(OfficeError):
                    permissions.register(restored, job, "install")
                self.assertTrue(permissions.consume(restored, job, row["id"]))
        self.execute.assert_called_once_with(self.project)

    def test_same_turn_name_does_not_transfer_permission(self):
        from ultra.store import schedule
        self.job["queue"] = ["ejecucion", "ejecucion"]
        self.job["tasks"] = schedule(self.job, self.job["queue"], 0)
        self.job["next_task_id"] = 2
        self.store.save(self.job)
        with self.store.lock():
            key = permissions.register(self.store, self.job, "install")
            self.job["tasks"].reverse()
            self.store.save(self.job)
            self.assertEqual(permissions.pending(self.store, self.job), [])
            with self.assertRaises(OfficeError):
                permissions.consume(self.store, self.job, key)
            self.execute.assert_not_called()
            self.job["tasks"].reverse()
            self.store.save(self.job)
            self.assertEqual(permissions.pending(self.store, self.job)[0]["id"], key)
            service.decide_permission(self.project, key, False)

    def test_unknown_consumption_blocks_two_fresh_resumes(self):
        self.execute.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.request(lambda _: self.decide(True))
        with patch.object(service, "_spawn") as spawn, patch.object(runner, "run") as run:
            for _ in range(2):
                with self.assertRaises(OfficeError):
                    service.resume(self.project, self.job["id"], note="Reintentar")
                saved = Store(self.project).latest()
                self.assertEqual(saved["status"], "blocked")
                self.assertEqual(saved["tasks"][0]["reason"], "uncertain")
                self.assertEqual(saved["tasks"][0]["uncertain_operations"], ["internet"])
                self.assertEqual(len(saved["notices"]), 1)
            spawn.assert_not_called()
            run.assert_not_called()
        self.execute.assert_called_once_with(self.project)

    def test_interruption_after_consumption(self):
        self.execute.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.request(lambda _: self.decide(True))
        row = self.latest()
        self.assertEqual(service.get_permission(self.project, row["id"])["result"], "unknown")
        with self.assertRaises(OfficeError):
            self.request(lambda _: self.fail())
        self.execute.assert_called_once_with(self.project)

    def test_pause_then_resume_requires_new_decision(self):
        request = dict(summary="test", specialists=[], verdict="blocked", permission="install")
        done = dict(summary="done", specialists=[], verdict="ok")
        with self.store.lock() as fd, patch.object(runner, "run", return_value=request.copy()), \
                patch.object(permissions.time, "sleep",
                             side_effect=lambda _: service.pause(self.project, self.job["id"])):
            self.assertEqual(engine.work(self.store, self.job, fd), 130)
        self.execute.assert_not_called()
        old = self.latest()
        self.assertEqual(old["status"], "cancelled")
        self.assertEqual(self.store.latest()["steps"], [])
        with patch.object(runner, "run", side_effect=[request, done]), \
                patch.object(permissions.time, "sleep", side_effect=lambda _: self.decide(False)), \
                patch.object(service.signal, "signal"):
            self.assertEqual(service.resume(self.project, self.job["id"], background=False), 1)
        self.assertEqual(self.store.latest()["error"], "Falta una revisión satisfactoria.")
        self.assertNotEqual(old["id"], self.latest()["id"])
        self.assertEqual(self.latest()["status"], "rejected")
        self.execute.assert_not_called()

    def test_cli_decisions(self):
        from ultra import __main__ as cli

        def command(action, *args, code=0):
            with patch("sys.argv", ["ultra", "permissions", action, *args, str(self.project)]), \
                    patch("builtins.print") as output:
                self.assertEqual(cli.main(), code)
                if action == "list":
                    return output.call_args_list[1].args[0]
                return output.call_args.args[0]

        def review(_):
            row = self.latest()
            self.execute.assert_not_called()
            key = row["id"]
            self.assertEqual(command("list"), key)
            self.assertEqual(json.loads(command("show", key)), row)
            approve = row["operation"] != "external"
            action = "approve" if approve else "reject"
            self.assertEqual(json.loads(command(action, key))["status"],
                             "approved" if approve else "rejected")
            command(action, key, code=1)
            self.execute.assert_not_called()

        for category in permissions.OPERATIONS:
            self.execute.reset_mock()
            self.request(review, category)
            self.assertEqual(self.execute.call_count, int(category != "external"))

    def test_panel_decisions_and_poll_without_task_changes(self):
        try:
            from ultra import gui
        except ModuleNotFoundError:
            self.skipTest("Sin Tkinter")
        from concurrent.futures import Future

        panel = gui.PermissionPanel.__new__(gui.PermissionPanel)
        office = gui.Office.__new__(gui.Office)
        with self.store.lock():
            office.job = service.inspect(self.project)
        office.project = self.project
        office.pending = None
        office.poll_error = False
        office.show = Mock()
        office.controls = Mock()
        office.permissions = panel
        panel.office = office
        panel.tree, panel.button = Mock(), Mock()
        panel.tree.get_children.return_value = ()
        panel.rows = {}
        panel.detail = Mock()

        def submit(key, function, *args):
            future = Future()
            future.set_result(function(*args))
            office.pending = key, future

        office.submit = submit

        def review(_):
            row = self.latest()
            panel.tree.selection.return_value = ()
            office.check = Future()
            office.check.set_result(gui.poll_project(self.project, self.job["id"]))
            office.finish_poll()
            office.show.assert_not_called()
            panel.button.configure.assert_called_with(text="Permisos (1)")
            panel.decide(True)
            self.assertIsNone(office.pending)
            panel.tree.selection.return_value = (row["id"],)
            panel.decide(row["category"] != "internet")
            office.finish()
            panel.button.configure.assert_called_with(text="Permisos (0)")
            self.execute.assert_not_called()

        for category in permissions.OPERATIONS:
            self.execute.reset_mock()
            self.request(review, category)
            self.assertEqual(self.execute.call_count, int(category != "internet"))

    def test_private_registry_and_interrupted_wait(self):
        with self.assertRaises(KeyboardInterrupt):
            self.request(Mock(side_effect=KeyboardInterrupt))
        self.assertEqual(self.latest()["status"], "cancelled")
        folder = self.store.folder / "permissions"
        registry = folder / "registry.json"
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        self.assertEqual(registry.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(str(self.project), registry.read_text())
        with self.assertRaises(OfficeError):
            self.decide(True)
        registry.write_text('{"version":2,"records":{}}')
        with self.assertRaises(OfficeError):
            self.latest()
        self.execute.assert_not_called()

    def test_cannot_grant_by_status_alone(self):
        def tamper(_):
            key = self.latest()["id"]
            with permissions.registry(self.store) as records:
                records[key]["status"] = "approved"
        self.assertEqual(self.request(tamper)["status"], "cancelled")
        self.execute.assert_not_called()

    def test_default_denial_and_disabled_catalogue(self):
        with patch.dict(permissions.OPERATIONS, {}, clear=True):
            with self.assertRaises(OfficeError):
                permissions.request(self.store, self.job, "install")
            self.assertNotIn("permission", runner._schema(())["properties"])

        def disable(_):
            self.decide(True)
            permissions.OPERATIONS.clear()

        self.assertEqual(self.request(disable)["status"], "cancelled")
        self.execute.assert_not_called()

    def test_cross_channel_latency(self):
        import time
        from ultra import __main__ as cli
        try:
            from ultra import gui
        except ModuleNotFoundError:
            self.skipTest("Sin Tkinter")

        office = gui.Office.__new__(gui.Office)
        office.root = gui.tk.Tcl()
        office.viewer = Mock()
        office.viewer.flush.return_value = None
        office.permissions = Mock(rows={})
        office.pending = office.check = None
        office.project = self.project
        office.poll_error = False
        office.show = Mock()
        with self.store.lock(), ThreadPoolExecutor(2) as pool:
            office.job = service.inspect(self.project)
            office.pool = pool
            office.timer = office.root.after(500, office.poll)
            worker = pool.submit(permissions.request, self.store, self.job, "external")

            def wait_for(state):
                start = time.monotonic()
                while time.monotonic() - start < 2:
                    office.root.update()
                    call = office.permissions.update.call_args
                    if call and call.args[0] and call.args[0][0]["status"] == state:
                        return call.args[0][0]["id"]
                    time.sleep(.01)
                self.fail("Permiso sin sincronizar en dos segundos")

            try:
                key = wait_for("pending")
                self.execute.assert_not_called()
                with patch("sys.argv", ["ultra", "permissions", "reject", key, str(self.project)]):
                    self.assertEqual(cli.main(), 0)
                self.assertEqual(wait_for("rejected"), key)
                worker.result(timeout=2)
                office.show.assert_not_called()
                self.execute.assert_not_called()
            finally:
                office.root.after_cancel(office.timer)
                permissions.cancel(self.store)
