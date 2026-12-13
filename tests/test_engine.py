import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ultra import engine, office, runner
from ultra.store import Store


def answer(text="Hecho", verdict="ok", specialists=()):
    return {"summary": text, "verdict": verdict, "specialists": list(specialists)}


class EngineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        project = root / "project"
        project.mkdir()
        with patch.dict(os.environ, XDG_STATE_HOME=str(root / "state")):
            self.store = Store(project)
        self.job = self.store.create(
            "Objetivo", quick=False, model=None, timeout=20, retries=1
        )
        self.job["remaining_fixes"] = 1
        mute = patch("builtins.print")
        mute.start()
        self.addCleanup(mute.stop)

    def execute(self, results):
        self.store.save(self.job)
        with self.store.lock() as fd, patch.object(
            runner, "run", side_effect=results
        ) as run:
            code = engine.work(self.store, self.job, fd)
        self.job = self.store.latest()
        return code, run.call_args_list

    def test_peers_share_same_view_per_round_and_write_after_agreement(self):
        self.job["plan"] = True
        first = [answer("propuesta-" + head) for head in office.HEADS]
        second = [answer("respuesta-" + head) for head in office.HEADS]
        code, calls = self.execute(
            [
                answer("Inicio", specialists=["backend", "specs"]),
                answer("Contrato"),
                *first,
                *second,
                answer("Plan"),
            ]
        )
        self.assertEqual(code, 0)
        self.assertFalse(any(call.kwargs["write"] for call in calls))
        self.assertEqual(self.job["status"], "paused")
        self.assertEqual(self.job["queue"][0], "backend")
        contexts = [json.loads(c.args[1].split("\n\n")[-1])["contexto"] for c in calls]
        self.assertEqual(len(set(contexts[2:8])), 1)
        self.assertEqual(len(set(contexts[8:14])), 1)
        for head in office.HEADS:
            self.assertNotIn("propuesta-" + head, contexts[2])
            self.assertIn("propuesta-" + head, contexts[8])
            self.assertNotIn("respuesta-" + head, contexts[8])
            self.assertIn("respuesta-" + head, contexts[-1])
        self.job.update(status="running", awaiting_approval=False, plan=False)
        code, calls = self.execute([answer()] * 4)
        self.assertEqual(code, 0)
        self.assertEqual([c.kwargs["write"] for c in calls], [True, True, False, False])
        self.assertEqual(self.job["status"], "completed")

    def test_automatic_rework_includes_feedback_and_has_limit(self):
        self.job["queue"] = ["ejecucion", "revision", "cierre"]
        amend = answer("Falta prueba de regresión", "changes")
        code, calls = self.execute([answer(), amend, answer(), amend])
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 4)
        self.assertIn(amend["summary"], calls[2].args[1])
        self.assertEqual(self.job["status"], "blocked")
        self.assertEqual(self.job["queue"], ["cierre"])
        self.assertTrue(self.job["exhausted"])
        self.assertEqual(self.job["remaining_fixes"], 0)
        self.assertEqual(len(self.job["notices"]), 1)

    def test_transient_read_recovers_without_corrections(self):
        clock = [1000.0]
        def sleep(seconds):
            clock[0] += seconds
        self.job.update(plan=True, queue=["rapido", "ejecucion", "revision"])
        with patch.object(engine.time, "time", side_effect=lambda: clock[0]), \
                patch.object(engine.time, "sleep", side_effect=sleep):
            code, calls = self.execute([
                runner.RunnerError("temporal", code="network"),
                runner.RunnerError("temporal", code="network"), answer(),
            ])
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.job["steps"][0]["recoveries"], 2)
        self.assertEqual(self.job["remaining_fixes"], 1)
        self.assertEqual(set(self.job["notices"]), {"plan"})
        self.assertEqual(clock[0], 1015.0)

    def test_invalid_writer_response_recovers_without_repeating_publication(self):
        self.job["queue"] = ["ejecucion", "revision"]
        clock = [1000.0]
        publications = []
        def sleep(seconds):
            clock[0] += seconds
        def invoke(*args, **kwargs):
            if kwargs["write"]:
                if self.job["tasks"][0]["attempts"] < 3:
                    raise runner.InvalidResponse("JSON inválido")
                kwargs["before_publish"]()
                publications.append(self.job["active_task"])
            return answer()
        with patch.object(engine.time, "time", side_effect=lambda: clock[0]), \
                patch.object(engine.time, "sleep", side_effect=sleep):
            code, calls = self.execute(invoke)
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 4)
        self.assertEqual(len(publications), 1)
        self.assertEqual(self.job["steps"][0]["recoveries"], 2)
        self.assertEqual(self.job["remaining_fixes"], 1)
        self.assertEqual(self.job["notices"], {})
        self.assertEqual([event["outcome"] for event in self.job["incidents"]],
                         ["scheduled", "scheduled", "recovered"])
        self.assertIn("objeto JSON válido", calls[1].args[1])

    def test_no_recovery_after_publication_starts(self):
        self.job["queue"] = ["ejecucion", "revision"]
        def interrupted(*args, **kwargs):
            kwargs["before_publish"]()
            raise runner.InvalidResponse("Resultado incierto")
        code, calls = self.execute(interrupted)
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.job["tasks"][0]["reason"], "uncertain")
        self.assertEqual(self.job["tasks"][0]["recoveries"], 0)
        self.assertEqual(len(self.job["notices"]), 1)
        self.assertEqual(self.job["steps"], [])

    def test_invalid_role_exhausts_recoveries_once(self):
        self.job["queue"] = ["rapido", "ejecucion", "revision"]
        clock = [1000.0]
        def sleep(seconds):
            clock[0] += seconds
        with patch.object(engine.time, "time", side_effect=lambda: clock[0]), \
                patch.object(engine.time, "sleep", side_effect=sleep):
            code, calls = self.execute([answer(specialists=["backend"]) for _ in range(3)])
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.job["steps"], [])
        self.assertEqual(self.job["tasks"][0]["recoveries"], 2)
        self.assertEqual(self.job["remaining_fixes"], 1)
        self.assertEqual(len(self.job["notices"]), 1)
        self.assertEqual(self.job["incidents"][-1]["outcome"], "failed")

    def test_long_run_with_virtual_clock_finishes_once(self):
        clock = [1000.0]
        self.job["timeout"] = 900
        def invoke(*args, **kwargs):
            clock[0] += 600
            return answer()
        with patch.object(engine.time, "time", side_effect=lambda: clock[0]):
            code, calls = self.execute(invoke)
        self.assertEqual(code, 0)
        self.assertEqual(clock[0] - 1000, 10200)
        self.assertEqual(len(calls), 17)
        self.assertEqual(len({step["task_id"] for step in self.job["steps"]}), 17)
        self.assertEqual(self.job["status"], "completed")
        self.assertEqual(self.job["notices"], {})
        self.assertEqual(self.job["tasks"], [])

    def test_publication_failure_keeps_one_notice_after_restoration(self):
        from ultra import service
        from ultra.store import OfficeError
        self.job["queue"] = ["ejecucion", "revision"]

        def interrupt(*args, **kwargs):
            kwargs["before_publish"]()
            raise runner.RunnerError("Publicación interrumpida")

        code, calls = self.execute(interrupt)
        self.assertEqual((code, len(calls)), (1, 1))
        saved = self.store.latest()
        key = saved["tasks"][0]["id"]
        self.assertEqual(saved["tasks"][0]["uncertain_operations"], ["publication"])
        self.assertEqual(set(saved["notices"]), {key})
        with patch.dict(os.environ, XDG_STATE_HOME=str(self.store.folder.parent.parent)), \
                patch.object(runner, "run") as run:
            for _ in range(2):
                restored = Store(self.store.project)
                with self.assertRaises(OfficeError):
                    service.resume(restored.project, saved["id"], background=False)
                self.assertEqual(restored.latest(), saved)
                self.assertTrue(service.inspect(restored.project)["unsafe_resume"])
            run.assert_not_called()

    def test_unknown_effect_blocks_two_restarts(self):
        from ultra import service
        from ultra.store import OfficeError
        self.job["queue"] = ["ejecucion", "revision"]
        with patch.object(engine.permissions, "outcomes", return_value=[("demo", "unknown")]), \
                patch.object(engine.permissions, "request") as request:
            code, calls = self.execute([])
            self.assertEqual((code, calls), (1, []))
            saved = self.store.latest()
            with patch.object(service, "Store", return_value=self.store), \
                    patch.object(service, "_spawn") as spawn:
                for _ in range(2):
                    with self.assertRaises(OfficeError):
                        service.resume(self.store.project, saved["id"], note="Reintentar")
                spawn.assert_not_called()
            request.assert_not_called()
            self.assertEqual(self.store.latest(), saved)
            self.assertEqual(len(saved["notices"]), 1)

    def test_cycle_stops_without_invoking_runner(self):
        heads = list(office.HEADS)[:2]
        self.job["queue"] = [head + "/1" for head in heads]
        self.store.save(self.job)
        a, b = self.job["tasks"]
        a["dependencies"] = [b["id"]]
        b["dependencies"] = [a["id"]]
        code, calls = self.execute([])
        self.assertEqual(code, 1)
        self.assertEqual(calls, [])
        self.assertEqual(set(self.job["notices"]), {"dependencies"})

    def test_blocked_heads_do_not_prevent_independent_read(self):
        heads = list(office.HEADS)[:3]
        self.job["queue"] = [*(head + "/1" for head in heads), heads[0] + "/2"]
        code, calls = self.execute([answer("A", "blocked"), answer("B", "blocked"), answer("C")])
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 3)
        self.assertEqual([step["summary"] for step in self.job["steps"]], ["C"])
        self.assertEqual(len(self.job["tasks"]), 3)
        self.assertEqual(len(self.job["notices"]), 2)
        self.assertEqual(len({json.loads(call.args[1].split("\n\n")[-1])["contexto"]
                              for call in calls}), 1)

    def test_blocked_turn_remains_pending(self):
        code, calls = self.execute([answer("Falta una decisión", "blocked")])
        self.assertEqual(code, 1)
        self.assertEqual(self.job["queue"], ["director"])
        self.assertEqual(self.job["error"], "Falta una decisión")
        self.assertEqual(len(calls), 1)

    def test_initial_blocked_review_survives_reload_and_approval(self):
        self.job["queue"] = ["revision"]
        code, _ = self.execute([answer("Necesito una aclaración", "blocked")])
        self.assertEqual(code, 1)
        self.assertEqual(self.job["first_review_verdict"], "blocked")
        self.assertEqual(self.job["steps"], [])
        self.job["tasks"][0].update(state="ready", reason=None)
        self.job.update(status="running", error=None)
        code, _ = self.execute([answer()])
        self.assertEqual(code, 0)
        self.assertEqual(self.job["steps"][0]["verdict"], "ok")
        self.assertEqual(self.job["first_review_verdict"], "blocked")

    def test_legacy_review_is_not_relabelled_after_unknown_attempt(self):
        self.job["queue"] = ["revision"]
        self.store.save(self.job)
        self.job["tasks"][0]["attempts"] = 1
        code, _ = self.execute([answer()])
        self.assertEqual(code, 0)
        self.assertNotIn("first_review_verdict", self.job)

    def test_specialists_outside_director_leave_turn_unchanged(self):
        for turn in ("revision", "ejecucion", "cierre", "backend"):
            for verdict in ("ok", "blocked", "changes"):
                with self.subTest(turn=turn, verdict=verdict):
                    self.job["queue"] = [turn]
                    original = json.loads(json.dumps(self.job))
                    with self.assertRaises(runner.RunnerError):
                        engine.advance(
                            self.job, answer(verdict=verdict, specialists=["backend"])
                        )
                    self.assertEqual(self.job, original)

    def test_bad_dispatch_stops_before_writing(self):
        for selected in (
            ["ejecucion"],
            ["backend", "backend"],
            ["lector", "analista", "specs", "datos"],
        ):
            with self.assertRaises(runner.RunnerError):
                engine.agenda(selected)
