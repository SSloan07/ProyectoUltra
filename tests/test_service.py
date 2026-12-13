"""Interoperabilidad con la CLI y el Codex simulado en una carpeta sin Git."""

import json
import os
import unittest
from unittest.mock import patch

from ultra import service
from ultra.store import OfficeError, Store
from . import test_cli


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.cli = test_cli.CliTests()
        self.cli.setUp()
        self.addCleanup(self.cli.doCleanups)
        env = patch.dict(os.environ, self.cli.env, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.project = self.cli.project
        self.store = Store(self.project)

    def wait_status(self, state):
        self.cli.wait_for(
            lambda: not self.store.busy()
            and service.inspect(self.project)["status"] == state
        )

    def test_validation(self):
        for path in ("/", self.cli.root, self.project / "missing"):
            with self.assertRaises(OfficeError):
                service.start(path, test_cli.OBJECTIVE)
        for options in ({"timeout": 0}, {"retries": 6}):
            with self.assertRaises(OfficeError):
                service.start(self.project, test_cli.OBJECTIVE, **options)
        with self.assertRaises(OfficeError):
            service.start(self.project, "  ")
        self.assertEqual(service.history(self.project), [])

    def test_service_to_cli(self):
        job = service.start(self.project, test_cli.OBJECTIVE, quick=True, plan=True)
        self.wait_status("paused")
        plan = service.inspect(self.project, job["id"])
        self.assertTrue(plan["awaiting_approval"])
        with self.assertRaises(OfficeError):
            service.resume(self.project, job["id"])
        self.assertEqual(self.cli.calls(), [test_cli.READ])
        self.cli.cli("resume", self.project, "--id", job["id"], "--approve-plan")
        done = service.inspect(self.project, job["id"])
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["steps"][:1], plan["steps"])
        self.assertEqual(done, json.loads(self.cli.cli(
            "status", self.project, "--id", job["id"], "--json"
        )))
        self.assertEqual(service.history(self.project), [done])

    def test_cli_to_service(self):
        self.cli.cli("run", self.project, test_cli.OBJECTIVE, "--quick", "--plan")
        job = self.cli.status()
        service.resume(self.project, job["id"], approve=True, note="Solo Markdown")
        self.wait_status("completed")
        done = self.cli.status()
        self.assertFalse(done["awaiting_approval"])
        self.assertEqual(done["notes"][0]["note"], "Solo Markdown")
        self.assertEqual(self.cli.calls(), [test_cli.READ, test_cli.WRITE, test_cli.READ])

    def test_pause_only_current(self):
        alias = self.cli.root / "alias"
        alias.symlink_to(self.project)
        with self.store.lock():
            old, current = [
                self.store.create(name, quick=True, model=None, timeout=5, retries=1)
                for name in ("old", "current")
            ]
            self.store.save(old)
            self.store.save(current)
            with self.assertRaises(OfficeError):
                service.start(alias, test_cli.OBJECTIVE)
            with self.assertRaises(OfficeError):
                service.pause(alias, old["id"])
            self.assertFalse(self.store.stop_marker(old).exists())
            self.assertFalse(self.store.stop_marker(current).exists())
            requested = service.pause(alias, current["id"])
            self.assertEqual(requested["status"], "running")
            self.assertTrue(requested["pause_requested"])
            self.assertNotIn("pause_requested", self.store.latest())
        paused = service.inspect(alias, current["id"])
        self.assertEqual(paused["status"], "paused")
        self.assertFalse(paused["pause_requested"])

    def test_legacy_decision_requires_selected_task_and_note(self):
        job = self.store.create("objetivo", quick=True, model=None, timeout=10, retries=1)
        job.update(status="blocked", error="Pregunta", queue=["ejecucion", "revision"])
        self.store.save(job)
        task_id = job["tasks"][0]["id"]
        with patch.object(service, "_spawn") as spawn:
            for options in ({"task_id": "incorrecto", "note": "Sí"}, {"task_id": task_id}):
                with self.assertRaises(OfficeError):
                    service.resume(self.project, job["id"], **options)
                self.assertEqual(Store(self.project).latest(), job)
            spawn.assert_not_called()
            service.resume(self.project, job["id"], task_id=task_id, note="Sí")
            spawn.assert_called_once()
        resumed = Store(self.project).latest()
        self.assertEqual(resumed["notes"], [dict(task_id=task_id, previous_error="Pregunta", note="Sí")])
        self.assertEqual(resumed["notices"], {})

    def test_ambiguous_migration_rejects_every_selection(self):
        job = self.store.create("objetivo", quick=True, model=None, timeout=10, retries=2)
        job.update(status="blocked", error="Pregunta", remaining_fixes=1,
                   queue=["ejecucion", "revision"], active_task=f"{job['id']}-1")
        self.store.save(job)
        with patch.object(service, "_spawn") as spawn:
            for _ in range(2):
                snapshot = service.inspect(self.project, job["id"])
                self.assertTrue(snapshot["unsafe_resume"])
                self.assertEqual(snapshot["resume_tasks"], [])
                self.assertEqual(snapshot["tasks"][0]["reason"], "ambiguous")
                for target in (None, *[task["id"] for task in job["tasks"]], "incorrecto"):
                    with self.assertRaisesRegex(OfficeError, "identificar con seguridad"):
                        service.resume(self.project, job["id"], task_id=target, note="Sí")
                    saved = Store(self.project).get(job["id"])
                    self.assertEqual(saved, job)
                    self.assertEqual(saved["remaining_fixes"], 1)
            spawn.assert_not_called()

    def test_abandoned_running_job_requires_explicit_block_selection(self):
        from ultra import office
        job = self.store.create("objetivo", quick=False, model=None, timeout=10, retries=2)
        job["queue"] = [head + "/1" for head in list(office.HEADS)[:2]]
        self.store.save(job)
        first, second = job["tasks"]
        for task, message in zip(job["tasks"], ("Pregunta A", "Pregunta B")):
            task.update(state="blocked", reason="decision", message=message)
            job["notices"][task["id"]] = dict(category="decision", at=job["created"])
        self.store.save(job)
        saved = Store(self.project).latest()
        self.assertEqual(saved["status"], "running")
        snapshot = service.inspect(self.project, job["id"])
        self.assertEqual(snapshot["status"], "paused")
        self.assertTrue(snapshot["selection_required"])
        self.assertEqual(snapshot["resume_tasks"], [first["id"], second["id"]])
        with patch.object(service, "_spawn") as spawn:
            for options in ({}, {"note": "Sin selección"}):
                with self.assertRaisesRegex(OfficeError, "--task"):
                    service.resume(self.project, job["id"], **options)
                self.assertEqual(Store(self.project).latest(), saved)
            spawn.assert_not_called()
            service.resume(self.project, job["id"], task_id=second["id"], note="Respuesta B")
            spawn.assert_called_once()
        resumed = Store(self.project).latest()
        self.assertEqual(resumed["tasks"][0], first)
        self.assertEqual(resumed["tasks"][1]["id"], second["id"])
        self.assertEqual(resumed["tasks"][1]["state"], "ready")
        self.assertIsNone(resumed["tasks"][1]["reason"])
        self.assertEqual(resumed["notices"], {first["id"]: saved["notices"][first["id"]]})
        self.assertEqual(resumed["remaining_fixes"], saved["remaining_fixes"])
        self.assertEqual(resumed["notes"], [dict(task_id=second["id"],
                                                 previous_error="Pregunta B", note="Respuesta B")])

    def test_interrupted_publication_is_durable_before_resume(self):
        job = self.store.create("objetivo", quick=True, model=None, timeout=10, retries=1)
        job["queue"] = ["ejecucion", "revision"]
        self.store.save(job)
        task = job["tasks"][0]
        task["state"] = "publishing"
        job["active_task"] = task["id"]
        self.store.save(job)
        with patch.object(service, "_spawn") as spawn:
            for _ in range(2):
                with self.assertRaises(OfficeError):
                    service.resume(self.project, job["id"])
                saved = Store(self.project).get(job["id"])
                self.assertEqual(saved["status"], "blocked")
                self.assertEqual(saved["tasks"][0]["reason"], "uncertain")
                self.assertEqual(set(saved["notices"]), {task["id"]})
                self.assertIsNone(saved["active_task"])
            spawn.assert_not_called()

    def test_exhaustion_survives_three_resumes(self):
        job = self.store.create("objetivo", quick=True, model=None, timeout=10, retries=0)
        job.update(status="blocked", steps=[dict(turn="revision", verdict="changes")],
                   remaining_fixes=0, queue=["ejecucion", "revision"])
        self.store.save(job)
        with patch.object(service, "_spawn") as spawn:
            for _ in range(3):
                with self.assertRaises(OfficeError):
                    service.resume(self.project, job["id"])
            spawn.assert_not_called()
        self.assertEqual(self.store.latest(), job)
        self.assertEqual(len(job["notices"]), 1)

    def test_learning_uses_only_aggregate_outcomes(self):
        old = self.store.create("anterior", quick=True, model=None, timeout=10, retries=1)
        self.store.save(old)
        old["incidents"].append(dict(category="network", strategy="backoff",
                                     outcome="recovered", at="anterior"))
        self.store.save(old)
        with patch.object(service, "_spawn"):
            current = service.start(self.project, "nuevo")
        self.assertEqual(current["recovery_history"], {"network": {"recovered": 1}})
        self.assertEqual(current["incidents"], [])

    def test_invalid_response_history_is_aggregated(self):
        old = self.store.create("anterior", quick=True, model=None, timeout=10, retries=1)
        self.store.save(old)
        old["incidents"].append(dict(category="invalid_response", strategy="backoff",
                                     outcome="recovered", at="anterior"))
        self.store.save(old)
        with patch.object(service, "_spawn"):
            current = service.start(self.project, "nuevo")
        self.assertEqual(current["recovery_history"], {"invalid_response": {"recovered": 1}})
        self.assertEqual(current["recovery_limit"], 2)
        self.assertEqual(current["incidents"], [])

    def test_resume_one_decision_preserves_other_and_round_context(self):
        from ultra import engine, office, runner
        from .test_engine import answer
        heads = list(office.HEADS)[:3]
        job = self.store.create("objetivo", quick=False, model=None, timeout=30, retries=1)
        job["queue"] = [head + "/1" for head in heads] + [heads[0] + "/2", "revision"]
        self.store.save(job)
        first, second, independent, dependent, _ = job["tasks"]
        dependent["dependencies"] = [first["id"]]
        self.store.save(job)
        with self.store.lock() as fd, patch.object(runner, "run", side_effect=[
                answer("Pregunta A", "blocked"), answer("Pregunta B", "blocked"),
                answer("C")]) as run, patch("builtins.print"):
            self.assertEqual(engine.work(self.store, job, fd), 1)
        frozen = json.loads(run.call_args_list[0].args[1].split("\n\n")[-1])["contexto"]
        saved = self.store.latest()
        self.assertEqual([step["task_id"] for step in saved["steps"]], [independent["id"]])
        self.assertEqual(set(saved["notices"]), {first["id"], second["id"]})
        snapshot = service.inspect(self.project, job["id"])
        self.assertIsNone(snapshot["resume_task"])
        self.assertTrue(snapshot["selection_required"])
        self.assertEqual(set(snapshot["resume_tasks"]), {first["id"], second["id"]})
        with patch.object(service, "_spawn") as spawn:
            for options in ({}, {"note": "Ambigua"}, {"task_id": first["id"], "note": "  "},
                            {"task_id": independent["id"], "note": "Incorrecta"}):
                with self.assertRaises(OfficeError):
                    service.resume(self.project, job["id"], **options)
            spawn.assert_not_called()
        self.assertEqual(self.store.latest(), saved)
        with patch.object(service.signal, "signal"), patch("builtins.print"), patch.object(
                runner, "run", return_value=answer("A")) as retry:
            self.assertEqual(service.resume(self.project, job["id"], task_id=first["id"],
                                            note="Respuesta A", background=False), 1)
        retry.assert_called_once()
        payload = json.loads(retry.call_args.args[1].split("\n\n")[-1])
        self.assertEqual(payload["contexto"], frozen)
        self.assertIn("Respuesta A", payload["objetivo"])
        current = service.inspect(self.project, job["id"])
        self.assertEqual(current["resume_task"], second["id"])
        self.assertEqual(current["notices"], {second["id"]: saved["notices"][second["id"]]})
        self.assertEqual(current["tasks"][0], next(t for t in saved["tasks"] if t["id"] == second["id"]))
        with patch.object(service.signal, "signal"), patch("builtins.print"), patch.object(
                runner, "run", side_effect=[answer("B"), answer("D"), answer()]) as finish:
            self.assertEqual(service.resume(self.project, job["id"], note="Respuesta B",
                                            background=False), 0)
        last = json.loads(finish.call_args_list[0].args[1].split("\n\n")[-1])
        self.assertEqual(last["contexto"], frozen)
        self.assertNotIn("Respuesta A", last["objetivo"])
        done = self.store.latest()
        self.assertEqual([step["summary"] for step in done["steps"]], ["C", "A", "B", "D", "Hecho"])
        self.assertEqual(done["notices"], {})

    def test_history_changes_delay_without_extending_budget(self):
        from ultra import engine, runner
        old = self.store.create("anterior", quick=True, model=None, timeout=10, retries=1)
        self.store.save(old)
        for outcomes, expected in ((["recovered"], 5), (["failed", "failed", "recovered"], 10)):
            old["incidents"] = [dict(category="network", strategy="backoff", outcome=value)
                                for value in outcomes]
            self.store.save(old)
            with patch.object(service, "_spawn"):
                current = service.start(self.project, "nuevo")
            task = current["tasks"][0]
            task.update(state="running", deadline=2000)
            with patch.object(engine.time, "time", return_value=1000):
                self.assertTrue(engine._recover(current, task, runner.RunnerError("temporal", code="network")))
            self.assertEqual(task["next_attempt"], 1000 + expected)
            self.assertEqual(current["recovery_limit"], 2)
            self.assertEqual(current["remaining_fixes"], 1)

    def test_spawn_failure(self):
        with patch.object(service, "_spawn", side_effect=OSError("sin recursos")):
            with self.assertRaises(OSError):
                service.start(self.project, test_cli.OBJECTIVE)
        job = service.inspect(self.project)
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["error"], "sin recursos")
        self.assertFalse(self.store.busy())
