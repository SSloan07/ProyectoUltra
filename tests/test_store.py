import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ultra.store import OfficeError, Store


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, XDG_STATE_HOME=str(self.root / "state"))
        env.start()
        self.addCleanup(env.stop)
        self.project = self.root / "mi código"
        self.project.mkdir()
        self.store = Store(self.project)

    def test_migration_is_idempotent_and_rejects_unknown_versions(self):
        import copy
        from ultra.store import upgrade
        job = self.store.create("objetivo", quick=True, model=None, retries=0, timeout=30)
        job.update(queue=["ejecucion", "revision"], remaining_fixes=0,
                   steps=[dict(turn="revision", verdict="changes", summary="pendiente")])
        upgrade(job)
        once = copy.deepcopy(job)
        self.assertEqual(upgrade(job), once)
        self.assertTrue(job["exhausted"])
        self.assertEqual(job["deferred_correction"], ["ejecucion", "revision"])
        self.assertEqual(job["queue"], [])
        with self.assertRaises(OfficeError):
            upgrade(dict(job, schema_version=99))

    def test_legacy_decision_survives_two_reloads(self):
        job = self.store.create("objetivo", quick=True, model=None, retries=2, timeout=30)
        job.update(status="blocked", error="Pregunta", remaining_fixes=1,
                   queue=["ejecucion", "revision"],
                   steps=[dict(turn="rapido", verdict="ok", summary="Plan")])
        self.store.save(job)
        expected = job["tasks"][0].copy()
        notices = job["notices"].copy()
        self.assertEqual(expected["state"], "blocked")
        self.assertEqual(expected["reason"], "decision")
        self.assertEqual(expected["message"], "Pregunta")
        self.assertEqual(set(notices), {expected["id"]})
        for _ in range(2):
            store = Store(self.project)
            restored = store.get(job["id"])
            self.assertEqual(restored["tasks"][0], expected)
            self.assertEqual(restored["notices"], notices)
            self.assertEqual(restored["remaining_fixes"], 1)
            store.save(restored)

    def test_ambiguous_legacy_block_survives_two_reloads(self):
        job = self.store.create("objetivo", quick=True, model=None, retries=2, timeout=30)
        job.update(status="blocked", error="Pregunta pendiente", remaining_fixes=1,
                   queue=["ejecucion", "revision"], active_task=f"{job['id']}-1")
        self.store.save(job)
        first = job["tasks"][0]
        self.assertEqual(first["reason"], "ambiguous")
        self.assertEqual(first["state"], "blocked")
        self.assertEqual(first["message"], "Pregunta pendiente")
        self.assertEqual(set(job["notices"]), {first["id"]})
        self.assertEqual(job["notices"][first["id"]]["category"], "ambiguous")
        for _ in range(2):
            store = Store(self.project)
            restored = store.get(job["id"])
            self.assertEqual(restored["tasks"], job["tasks"])
            self.assertEqual(restored["notices"], job["notices"])
            self.assertEqual(restored["remaining_fixes"], 1)
            self.assertIsNone(restored["active_task"])
            store.save(restored)

    def test_lock_by_real_directory(self):
        link = self.root / "alias"
        link.symlink_to(self.project)
        with self.store.lock():
            self.assertTrue(Store(link).busy())
            other = self.root / "other"
            other.mkdir()
            self.assertFalse(Store(other).busy())
        self.assertFalse(self.store.busy())

    def test_atomic_records(self):
        for objective in ("primera", "última"):
            job = self.store.create(
                objective, quick=True, model=None, retries=1, timeout=30
            )
            self.store.save(job)
        with patch("os.replace", side_effect=OSError), self.assertRaises(OSError):
            self.store.save(dict(job, status="completed"))
        self.assertEqual(self.store.latest(), job)
        self.assertEqual(
            [i["objective"] for i in self.store.history()], ["última", "primera"]
        )
        self.assertFalse(list(self.project.iterdir()))
        self.assertEqual(self.store.folder.stat().st_mode & 0o777, 0o700)

    def test_reject_invalid_projects(self):
        for invalid in (self.root, "/", Path.home(), self.root / "missing"):
            with self.assertRaises(OfficeError):
                Store(invalid)

    def test_reports_abandoned_jobs_without_changing_live_job(self):
        job = self.store.create("old", quick=True, model=None, timeout=2, retries=1)
        self.store.save(job)
        self.assertEqual(self.store.inspect(job)["status"], "paused")
        with self.store.lock():
            current = self.store.create(
                "new", quick=True, model=None, timeout=2, retries=1
            )
            self.store.save(current)
            self.assertEqual(self.store.inspect(job)["status"], "paused")
            self.assertEqual(self.store.inspect(current)["status"], "running")
