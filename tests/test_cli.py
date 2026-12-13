"""Pruebas de la CLI con procesos reales y un Codex local simulado."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


REPO = Path(__file__).resolve().parents[1]
OBJECTIVE = "Crea una guía en español"
READ, WRITE = "read-only", "edits"

FAKE_CODEX = r"""#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import time

def option(name):
    return sys.argv[sys.argv.index(name) + 1]

root = Path(__file__).resolve().parent
assert Path.cwd() == Path(option("--cd")) == root / "proyecto local"
assert "--skip-git-repo-check" in sys.argv
assert "Crea una guía en español" in sys.stdin.read()
assert option("--sandbox") == "read-only"
schema = json.loads(Path(option("--output-schema")).read_text())
mode = "edits" if "edits" in schema["required"] else "read-only"
with (root / "calls").open("a") as log:
    print(mode, file=log)

deadline = time.monotonic() + 15
while (root / "wait").exists():
    if time.monotonic() >= deadline:
        sys.exit(9)
    time.sleep(0.05)

guide = Path("guía.md")
if mode != "edits" and guide.exists() and (root / "fail").exists():
    sys.exit(2)

answer = {"summary": "Listo", "specialists": [], "verdict": "ok"}
if (root / "decision").exists():
    answer.update(summary="Falta decidir", verdict="blocked")
if mode == "edits":
    answer["edits"] = [] if guide.exists() else [
        {"path": guide.name, "before": "", "after": "Hecho"}]
Path(option("-o")).write_text(json.dumps(answer))
"""


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "proyecto local"
        self.project.mkdir()
        fake = self.root / "codex"
        fake.write_text(FAKE_CODEX)
        fake.chmod(0o700)
        (self.root / "python3").symlink_to(sys.executable)
        # Un PATH privado evita invocar el Codex instalado o usar credenciales reales.
        self.env = {
            "PATH": str(self.root),
            "HOME": str(self.root),
            "XDG_STATE_HOME": str(self.root / "state"),
            "PYTHONUTF8": "1",
        }

    def cli(self, *args, success=True):
        result = subprocess.run(
            [sys.executable, "-m", "ultra", *args],
            env=self.env,
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode == 0, success, result)
        return result.stdout

    def status(self):
        return json.loads(self.cli("status", self.project, "--json"))

    def calls(self):
        path = self.root / "calls"
        return path.read_text().splitlines() if path.exists() else []

    def wait_for(self, predicate):
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.05)
        self.fail(f"Tiempo agotado. Estado: {self.status()}. Llamadas: {self.calls()}")

    def test_reject_empty_objective_before_starting_codex(self):
        self.cli("run", self.project, "   ", "--quick", success=False)
        self.assertEqual(self.calls(), [])

    def test_quick_in_directory_without_git(self):
        self.cli("run", self.project, OBJECTIVE, "--quick")
        state = self.status()
        self.assertEqual(state["status"], "completed")
        self.assertEqual(state["objective"], OBJECTIVE)
        self.assertEqual(state["project"], str(self.project))
        self.assertEqual(len(state["steps"]), 3)
        self.assertEqual(self.calls(), [READ, WRITE, READ])
        self.assertEqual((self.project / "guía.md").read_text(), "Hecho")
        self.assertEqual(list(self.project.iterdir()), [self.project / "guía.md"])

    def test_launcher_from_project_runs_full_office(self):
        launcher = self.root / "ultra"
        launcher.symlink_to(REPO / "bin" / "ultra")
        # El módulo de un proyecto ajeno no debe ocultar la oficina instalada.
        (self.project / "ultra.py").write_text("raise AssertionError()")
        result = subprocess.run(
            [launcher, "run", ".", OBJECTIVE],
            env=self.env,
            cwd=self.project,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.status()["status"], "completed")
        self.assertIn(OBJECTIVE, self.cli("history", self.project))
        self.cli("resume", self.project, success=False)
        # Director, dos rondas de seis jefes, acuerdo, ejecución, revisión y cierre.
        self.assertEqual(self.calls(), [READ] * 14 + [WRITE, READ, READ])

    def restored_snapshots(self):
        from ultra.store import Store

        store = Store(self.project)
        job = store.create(OBJECTIVE, quick=True, model=None, timeout=10, retries=2)
        job.update(status="blocked", error="Elegir formato", remaining_fixes=1,
                   queue=["ejecucion", "revision"],
                   steps=[dict(turn="rapido", verdict="ok", summary="Plan confirmado")])
        store.save(job)
        backup = store.current.read_bytes()
        for _ in range(2):
            restored = Store(self.project).get(job["id"])
            self.assertEqual(restored, job)
            yield restored, self.status(), self.cli("status", self.project, "--all")
        changed = Store(self.project).get(job["id"])
        changed["tasks"][0]["message"] = "Otro mensaje"
        store.save(changed)
        self.assertNotEqual(self.status()["tasks"], job["tasks"])
        # Restaurar únicamente el registro del trabajo, sin tocar autorizaciones.
        store.current.resolve().write_bytes(backup)
        restored = Store(self.project).get(job["id"])
        self.assertEqual(restored, job)
        yield restored, self.status(), self.cli("status", self.project, "--all")

    def test_status_after_two_restarts_and_restore(self):
        import os
        from unittest.mock import patch
        from ultra import views

        with patch.dict(os.environ, self.env, clear=True):
            snapshots = list(self.restored_snapshots())
        self.assertEqual(len(snapshots), 3)
        for saved, status, listing in snapshots:
            self.assertEqual(status, snapshots[0][1])
            self.assertEqual(listing, snapshots[0][2])
            task = saved["tasks"][0]
            step = saved["steps"][0]
            self.assertEqual(status["id"], saved["id"])
            self.assertEqual(status["tasks"], saved["tasks"])
            self.assertEqual(status["steps"], saved["steps"])
            self.assertEqual(status["notices"], saved["notices"])
            self.assertEqual(status["resume_task"], task["id"])
            self.assertEqual(status["note_required"], [task["id"]])
            self.assertEqual(views.action(status), "resume")
            self.assertIn(views.agenda(status), listing)
            self.assertIn(f"{step['task_id']} ({step['verdict']})", listing)
            self.assertIn(step["summary"], listing)
            self.assertIn("Motivo · decision", listing)
            self.assertIn("--note", listing)
            self.assertNotIn("--approve-plan", listing)
        self.assertEqual(self.calls(), [])

    def test_multiple_blocks_require_explicit_task(self):
        import os
        from unittest.mock import patch
        from ultra import views
        from ultra.store import Store
        with patch.dict(os.environ, self.env, clear=True):
            store = Store(self.project)
            job = store.create(OBJECTIVE, quick=False, model=None, timeout=10, retries=1)
            job.update(queue=["analisis/1", "diseno/1", "revision"], status="blocked",
                       error="Pregunta A")
            store.save(job)
            first, second = job["tasks"][:2]
            second.update(state="blocked", reason="decision", message="Pregunta B")
            job["notices"][second["id"]] = dict(category="decision", at=job["created"])
            store.save(job)
        blocked = self.status()
        listing = self.cli("status", self.project, "--all")
        self.assertIn(views.agenda(blocked), listing)
        self.assertIn("--task", listing)
        self.cli("resume", self.project, "--note", "Ambigua", success=False)
        self.assertEqual(self.status(), blocked)
        self.cli("resume", self.project, "--task", second["id"], "--note", "Respuesta B",
                 success=False)
        remaining = self.status()
        self.assertEqual(remaining["resume_task"], first["id"])
        self.assertEqual(remaining["notes"][-1]["task_id"], second["id"])
        self.assertEqual(set(remaining["notices"]), {first["id"]})
        self.assertEqual(self.calls(), [READ])

    def test_decision_requires_targeted_clarification(self):
        marker = self.root / "decision"
        marker.touch()
        self.cli("run", self.project, OBJECTIVE, "--quick", success=False)
        blocked = self.status()
        task_id = blocked["resume_task"]
        self.assertEqual(set(blocked["notices"]), {task_id})
        self.assertIn(task_id, self.cli("status", self.project, "--all"))
        self.cli("resume", self.project, success=False)
        self.cli("resume", self.project, "--task", "incorrecto", "--note", "Sí", success=False)
        self.assertEqual(self.status(), blocked)
        self.assertEqual(self.calls(), [READ])
        marker.unlink()
        self.cli("resume", self.project, "--task", task_id, "--note", "Solo Markdown")
        done = self.status()
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["notices"], {})
        self.assertEqual(done["notes"][0]["task_id"], task_id)
        self.assertEqual(self.calls(), [READ, READ, WRITE, READ])

    def test_resume_failed_review_does_not_repeat_edits(self):
        failure = self.root / "fail"
        failure.touch()
        self.cli("run", self.project, OBJECTIVE, "--quick", success=False)
        failed = self.status()
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(self.calls(), [READ, WRITE, READ])
        failure.unlink()
        self.cli("resume", self.project)
        resumed = self.status()
        self.assertEqual(resumed["status"], "completed")
        self.assertEqual(resumed["id"], failed["id"])
        self.assertEqual(self.calls(), [READ, WRITE, READ, READ])

    def test_background_lock_and_stop(self):
        alias = self.root / "alias"
        alias.symlink_to(self.project)
        waiting = self.root / "wait"
        waiting.touch()
        try:
            self.cli("run", self.project, OBJECTIVE, "--quick", "--background")
            self.wait_for(self.calls)
            self.assertEqual(self.status()["status"], "running")
            self.cli("run", alias, OBJECTIVE, "--quick", success=False)
            self.cli("stop", self.project)
            self.wait_for(lambda: self.status()["status"] == "paused")
            self.assertEqual(self.calls(), [READ])
        finally:
            waiting.unlink(missing_ok=True)
        self.cli("resume", self.project)
        self.assertEqual(self.status()["status"], "completed")
        self.assertEqual(self.calls(), [READ, READ, WRITE, READ])

    def test_plan_approval_and_resume_by_id(self):
        self.cli("run", self.project, OBJECTIVE, "--quick", "--plan")
        plan = self.status()
        self.assertEqual(plan["status"], "paused")
        self.assertTrue(plan["awaiting_approval"])
        self.assertEqual(self.calls(), [READ])
        self.assertFalse((self.project / "guía.md").exists())
        self.cli("run", self.project, OBJECTIVE, "--quick", "--plan")
        second = self.status()["id"]
        self.cli("resume", self.project, "--id", plan["id"], success=False)
        self.cli("resume", self.project, "--id", plan["id"], "--approve-plan", "--note", "Solo Markdown")
        self.assertEqual(self.status()["id"], plan["id"])
        self.assertEqual(self.status()["status"], "completed")
        self.assertEqual(self.status()["notes"][0]["note"], "Solo Markdown")
        self.assertEqual(self.calls(), [READ, READ, WRITE, READ])
        previous = json.loads(
            self.cli("status", self.project, "--id", second, "--json")
        )
        self.assertTrue(previous["awaiting_approval"])
        self.cli("resume", self.project, "--id", "123", success=False)
