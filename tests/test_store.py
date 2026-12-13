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
