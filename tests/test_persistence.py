"""Encargos acotados con Codex simulado y el bloqueo real del proyecto."""

import os
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from ultra import engine, permissions, persistence, runner, service
from ultra.store import OfficeError, Store
from . import test_cli
from .test_cli import OBJECTIVE, READ, WRITE


def answer(verdict="ok", summary="Comprobado", chosen=()):
    return dict(summary=summary, verdict=verdict, specialists=list(chosen))


class PersistentTests(unittest.TestCase):
    def setUp(self):
        self.cli = test_cli.CliTests()
        self.cli.setUp()
        self.addCleanup(self.cli.doCleanups)
        env = patch.dict(os.environ, self.cli.env, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.project = self.cli.project
        self.store = Store(self.project)

    def create(self, **kwargs):
        with patch.object(service, "_spawn"):
            service.start(self.project, OBJECTIVE, persistent=True, **kwargs)
        return self.store.latest()

    def run_job(self, replies, **options):
        self.create(**options)
        with self.store.lock() as fd, patch.object(engine.runner, "run", side_effect=replies) as run:
            engine.work(self.store, self.store.latest(), fd)
        return self.store.latest(), run

    def test_cli_completes_as_soon_as_verified(self):
        self.cli.cli("run", self.project, OBJECTIVE, "--persistente", "--minutes", "1",
                     "--max-turns", "3", "-b")
        self.cli.wait_for(lambda: not self.store.busy())
        job = self.cli.status()
        self.assertEqual(job["status"], "completed")
        self.assertEqual(job["persistent"]["minutes"], 1)
        self.assertEqual(job["persistent"]["launches"], 1)
        self.assertEqual(persistence.used(job), 3)
        self.assertEqual(self.cli.calls(), [READ, WRITE, READ])
        self.assertEqual((self.project / "guía.md").read_text(), "Hecho")
        self.assertTrue(job["steps"][1]["edited"])
        self.assertIn("Persistente", self.cli.cli("status", self.project))
        self.assertFalse(service.recover_persistent(self.project))

    def test_invalid_options_and_tampered_budget_never_launch(self):
        for options in (dict(quick=True), dict(minutes=False), dict(minutes=1441),
                        dict(minutes=0), dict(max_turns=True), dict(max_turns=2),
                        dict(max_turns=61)):
            with self.assertRaises(OfficeError):
                self.create(**options)
        with self.assertRaises(OfficeError):
            service.start(self.project, OBJECTIVE, max_turns=9)
        self.assertFalse(self.store.current.exists())
        job = self.create()
        job["persistent"]["deadline"] += 1
        with self.assertRaises(OfficeError):
            self.store.save(job)

    def test_review_returns_to_director_with_evidence_and_no_redundant_rounds(self):
        job, run = self.run_job([
            answer(chosen=["frontend", "specs"]), answer(), answer(), answer(),
            answer("changes", "Falta comprobar el carrito"), answer(), answer(), answer()
        ])
        self.assertEqual(job["status"], "completed")
        self.assertEqual([s["turn"] for s in job["steps"]], [
            "director", "specs", "frontend", "ejecucion", "revision",
            "director", "ejecucion", "revision"])
        self.assertIn("Falta comprobar el carrito", run.call_args_list[5].args[1])
        self.assertIn("alternativa", run.call_args_list[5].args[1])
        self.assertEqual(job["steps"][5]["dependencies"], [job["steps"][4]["task_id"]])
        self.assertEqual(job["first_review_verdict"], "changes")
        self.assertEqual(job["remaining_fixes"], 4)

    def test_two_reviews_without_progress_stop_even_with_budget_left(self):
        job, run = self.run_job([
            answer(), answer(), answer("changes", "Falta A"),
            answer(), answer(), answer("changes", "Sigue faltando A")
        ])
        self.assertEqual(job["persistent"]["reason"], "stalled")
        self.assertEqual(job["status"], "blocked")
        self.assertTrue(job["exhausted"])
        self.assertEqual(run.call_count, 6)
        with self.assertRaises(OfficeError):
            service.resume(self.project, job["id"])

    def test_edits_in_second_cycle_allow_more_work(self):
        count = 0
        def act(*args, **kwargs):
            nonlocal count
            count += 1
            if count == 5:
                kwargs["before_publish"]()
            return answer("changes", f"Reparo {count}") if count in (3, 6) else answer()
        job, run = self.run_job(act)
        self.assertEqual(run.call_count, 9)
        self.assertEqual(job["status"], "completed")
        self.assertEqual(job["persistent"]["stalls"], 0)

    def test_budget_reserves_review_counts_failed_attempts_and_cannot_be_renewed(self):
        job, run = self.run_job([answer(chosen=["specs", "backend"]), answer(),
                                 answer("changes")], max_turns=3)
        self.assertEqual(job["persistent"]["reason"], "turn_limit")
        self.assertEqual([s["turn"] for s in job["steps"]], ["director", "ejecucion", "revision"])
        with self.assertRaises(OfficeError):
            service.resume(self.project, job["id"], note="Otra vez")
        job, run = self.run_job([answer(), runner.InvalidResponse("Descartada")], max_turns=3)
        self.assertEqual(job["persistent"]["reason"], "turn_limit")
        self.assertEqual(run.call_count, 2)
        self.assertEqual(persistence.used(job), 2)

    def test_expiry_before_publication_never_writes_or_resumes(self):
        clock = time.time()
        def act(*args, **kwargs):
            self.assertLessEqual(kwargs["timeout"], 60)
            if kwargs["write"]:
                current.return_value = clock + 61
                kwargs["before_publish"]()
                self.fail("No debía publicar")
            return answer()
        with patch("time.time", return_value=clock) as current:
            job, run = self.run_job(act, minutes=1)
            with self.assertRaises(OfficeError):
                service.resume(self.project, job["id"])
        self.assertEqual(run.call_count, 2)
        self.assertEqual(job["persistent"]["reason"], "time_limit")
        self.assertEqual(job["notices"]["persistent"]["category"], "time_limit")
        self.assertFalse(list(self.project.iterdir()))

    def test_explicit_pause_stays_paused_and_resume_keeps_counters(self):
        (self.cli.root / "wait").touch()
        started = service.start(self.project, OBJECTIVE, persistent=True)
        self.cli.wait_for(lambda: self.cli.calls() == [READ])
        service.pause(self.project, started["id"])
        self.cli.wait_for(lambda: not self.store.busy())
        self.assertFalse(service.recover_persistent(self.project))
        self.assertEqual(self.store.latest()["status"], "paused")
        (self.cli.root / "wait").unlink()
        service.resume(self.project, started["id"])
        self.cli.wait_for(lambda: not self.store.busy())
        job = self.store.latest()
        self.assertEqual(job["status"], "completed")
        self.assertEqual(job["persistent"]["deadline"], started["persistent"]["deadline"])
        self.assertEqual(persistence.used(job), 4)
        self.assertEqual(job["persistent"]["launches"], 2)

    def test_sigterm_recovers_the_same_job_from_the_last_saved_turn(self):
        # La primera ejecución se interrumpe en revisión, con la guía ya publicada.
        script = test_cli.FAKE_CODEX.replace('while (root / "wait").exists():',
            'while Path("guía.md").exists() and (root / "wait").exists():')
        (self.cli.root / "codex").write_text(script)
        latch = self.cli.root / "wait"
        latch.touch()
        with subprocess.Popen(
            [sys.executable, "-B", "-m", "ultra", "run", str(self.project), OBJECTIVE,
             "--persistent", "--max-turns", "4"], env=self.cli.env,
            cwd=test_cli.REPO, stdout=subprocess.DEVNULL, start_new_session=True,
        ) as process:
            try:
                self.cli.wait_for(lambda: self.cli.calls() == [READ, WRITE, READ])
            finally:
                process.terminate()
                process.wait(timeout=7)
        interrupted = self.store.latest()
        self.assertTrue(interrupted["process_interrupted"])
        self.assertEqual(interrupted["queue"], ["revision"])
        self.assertEqual(interrupted["status"], "paused")
        latch.unlink()
        self.assertTrue(service.recover_persistent(self.project))
        self.cli.wait_for(lambda: not self.store.busy())
        final = self.store.latest()
        self.assertEqual(self.cli.calls(), [READ, WRITE, READ, READ])
        self.assertEqual(final["id"], interrupted["id"])
        self.assertEqual(final["status"], "completed")
        self.assertEqual(final["persistent"]["restarts"], 1)
        self.assertEqual(final["persistent"]["deadline"], interrupted["persistent"]["deadline"])
        self.assertEqual(persistence.used(final), 4)
        self.assertEqual(final["interventions"], [])

    def test_expiry_while_waiting_cancels_permission_without_executing_it(self):
        job = self.create(minutes=1)
        call = permissions.Operation("external", "example.invalid", (), "Prueba",
                                     lambda _: self.fail("Se ejecutó el permiso"))
        request = dict(answer("blocked"), permission="demo")
        with patch.dict(permissions.OPERATIONS, demo=call), self.store.lock() as fd:
            with patch("time.time", return_value=job["persistent"]["started"]) as clock:
                def decide(_):
                    entry = service.list_permissions(self.project)[0]
                    service.decide_permission(self.project, entry["id"], True)
                    clock.return_value = job["persistent"]["deadline"] + 1
                with patch.object(runner, "run", side_effect=[answer(), request]), \
                        patch("time.sleep", side_effect=decide):
                    engine.work(self.store, job, fd)
            self.assertEqual(service.list_permissions(self.project)[0]["status"], "cancelled")
            self.assertEqual(self.store.latest()["persistent"]["reason"], "time_limit")

    def test_no_recovery_on_decision_plan_failed_run_or_explicit_stop(self):
        job, _ = self.run_job([answer("blocked", "Necesito información")])
        self.assertFalse(service.recover_persistent(self.project))
        with self.assertRaises(OfficeError):
            service.resume(self.project, job["id"])
        job, _ = self.run_job([answer()], plan=True)
        self.assertTrue(job["awaiting_approval"])
        self.assertFalse(service.recover_persistent(self.project))
        with self.assertRaises(OfficeError):
            service.resume(self.project, job["id"])
        job, _ = self.run_job([runner.RunnerError("Cuota agotada")])
        self.assertEqual(job["status"], "failed")
        self.assertFalse(service.recover_persistent(self.project))
        job = self.create()
        self.store.stop_marker(job).touch()
        self.assertFalse(service.recover_persistent(self.project))
        self.assertEqual(self.store.latest()["status"], "paused")
        self.assertTrue(self.store.stop_marker(job).exists())

    def test_recovery_requires_free_lock_and_keeps_budget_then_stops_crash_loop(self):
        job = self.create()
        with self.store.lock():
            self.assertFalse(service.recover_persistent(self.project))
        with patch.object(service, "_spawn") as spawn:
            self.assertTrue(service.recover_persistent(self.project))
            interrupted = self.store.latest()
            interrupted.update(status="paused", process_interrupted=True)
            self.store.save(interrupted)
            self.assertTrue(service.recover_persistent(self.project))
            self.assertFalse(service.recover_persistent(self.project))
            self.assertEqual(spawn.call_count, 2)
        final = self.store.latest()
        self.assertEqual(final["status"], "paused")
        self.assertFalse(final["process_interrupted"])
        self.assertEqual(job["persistent"]["deadline"], final["persistent"]["deadline"])

    def test_no_automatic_replay_of_publication_or_live_permission_or_expired_job(self):
        job = self.create()
        job["tasks"][0].update(turn="ejecucion", state="publishing", attempts=1)
        job["queue"] = ["ejecucion"]
        self.store.save(job)
        self.assertFalse(service.recover_persistent(self.project))
        self.assertEqual(self.store.latest()["tasks"][0]["reason"], "uncertain")
        for status in permissions.ACTIVE:
            job = self.create()
            with patch.object(permissions, "registry") as registry:
                registry.return_value.__enter__.return_value = {
                    "permiso": dict(job_id=job["id"], status=status)}
                self.assertFalse(service.recover_persistent(self.project))
            self.assertTrue(self.store.latest()["manual_restart"])
            self.assertFalse(service.recover_persistent(self.project))
        job = self.create()
        with patch("time.time", return_value=job["persistent"]["deadline"]):
            self.assertFalse(service.recover_persistent(self.project))
        self.assertEqual(self.store.latest()["persistent"]["reason"], "time_limit")

    def test_no_recovery_for_ordinary_or_missing_project_history(self):
        self.assertFalse(service.recover_persistent(self.project))
        with patch.object(service, "_spawn"):
            service.start(self.project, OBJECTIVE)
        self.assertFalse(service.recover_persistent(self.project))
