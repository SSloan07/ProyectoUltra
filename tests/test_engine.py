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
        self.assertEqual(self.job["queue"], ["ejecucion", "revision", "cierre"])

    def test_blocked_turn_remains_pending(self):
        code, calls = self.execute([answer("Falta una decisión", "blocked")])
        self.assertEqual(code, 1)
        self.assertEqual(self.job["queue"], ["director"])
        self.assertEqual(self.job["error"], "Falta una decisión")
        self.assertEqual(len(calls), 1)

    def test_bad_dispatch_stops_before_writing(self):
        for selected in (
            ["ejecucion"],
            ["backend", "backend"],
            ["lector", "analista", "specs", "datos"],
        ):
            with self.assertRaises(runner.RunnerError):
                engine.agenda(selected)
