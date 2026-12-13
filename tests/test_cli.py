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
READ, WRITE = "read-only", "workspace-write"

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
mode = option("--sandbox")
with (root / "calls").open("a") as log:
    print(mode, file=log)

deadline = time.monotonic() + 15
while (root / "wait").exists():
    if time.monotonic() >= deadline:
        sys.exit(9)
    time.sleep(0.05)

guide = Path("guía.md")
if mode == "workspace-write":
    guide.write_text("Hecho")
elif guide.exists() and (root / "fail").exists():
    sys.exit(2)

answer = {"summary": "Listo", "specialists": [], "verdict": "ok"}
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
        self.cli("resume", self.project, "--id", plan["id"], "--note", "Solo Markdown")
        self.assertEqual(self.status()["id"], plan["id"])
        self.assertEqual(self.status()["status"], "completed")
        self.assertEqual(self.status()["notes"][0]["note"], "Solo Markdown")
        self.assertEqual(self.calls(), [READ, READ, WRITE, READ])
        previous = json.loads(
            self.cli("status", self.project, "--id", second, "--json")
        )
        self.assertTrue(previous["awaiting_approval"])
        self.cli("resume", self.project, "--id", "123", success=False)
