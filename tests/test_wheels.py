import base64
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

from ultra import permissions, service, wheels
from ultra.store import Store


def fixture(extra=None):
    meta = "ultra_demo-1.0.dist-info/"
    files = {
        "ultra_demo.py": b"VALUE = 42\n",
        meta + "METADATA": b"Metadata-Version: 2.1\nName: ultra-demo\nVersion: 1.0\n",
        meta + "WHEEL": b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    files.update(extra or {})
    rows = []
    for path, blob in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(blob).digest()).rstrip(b"=").decode()
        rows.append(f"{path},sha256={digest},{len(blob)}\n")
    files[meta + "RECORD"] = ("".join(rows) + meta + "RECORD,,\n").encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, blob in files.items():
            archive.writestr(path, blob)
    return buffer.getvalue()


class WheelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        env = patch.dict(os.environ, XDG_STATE_HOME=str(root / "state"))
        env.start()
        self.addCleanup(env.stop)
        self.project = root / "project"
        self.project.mkdir()
        self.store = Store(self.project)
        self.job = self.store.create("test", quick=True, model=None, timeout=1, retries=0)
        self.job["queue"] = ["ejecucion"]
        self.store.save(self.job)
        directory = self.store.folder / "wheels"
        directory.mkdir(mode=0o700)
        self.path = directory / "ultra_demo-1.0-py3-none-any.whl"
        self.path.write_bytes(fixture())
        self.name, = permissions.catalog(self.store)
        self.target = self.store.folder / permissions.catalog(self.store)[self.name].target

    def request(self, approve, change=False):
        def resolve(_):
            row, = service.list_permissions(self.project)
            self.assertEqual(row["arguments"], ["ultra_demo==1.0", "sha256=" + self.name[6:]])
            self.assertFalse(self.target.exists())
            service.decide_permission(self.project, row["id"], approve)
            if change:
                self.path.write_bytes(fixture({"other.py": b""}))

        with self.store.lock(), patch.object(permissions, "time", wraps=time) as clock:
            clock.sleep.side_effect = resolve
            permissions.request(self.store, self.job, self.name)
        return service.list_permissions(self.project)[0]

    def test_rejected(self):
        with patch.object(wheels, "execute") as execute:
            self.assertEqual(self.request(False)["status"], "rejected")
            execute.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_changed(self):
        with patch.object(wheels, "execute") as execute:
            self.assertEqual(self.request(True, change=True)["status"], "cancelled")
            execute.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_private_source_and_destination(self):
        self.target.symlink_to(self.project)
        self.assertFalse(permissions.catalog(self.store))
        self.target.unlink()
        other = self.project / self.path.name
        self.path.rename(other)
        self.path.symlink_to(other)
        self.assertFalse(permissions.catalog(self.store))

    def test_validation(self):
        self.assertIn("ultra_demo.py", wheels.contents(self.path.name, self.path.read_bytes()))
        for entry in ("../escape.py", "/absolute.py", "startup.pth", "sitecustomize.py",
                      "usercustomize/__init__.py", "native.so", "x.data/scripts/run"):
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                wheels.contents(self.path.name, fixture({entry: b""}))

    def test_invalid_archive_in_real_child(self):
        self.path.write_bytes(fixture({"startup.pth": b"import sys"}))
        self.name, = permissions.catalog(self.store)
        self.target = self.store.folder / permissions.catalog(self.store)[self.name].target
        self.assertEqual(self.request(True)["result"], "failed")
        self.assertFalse(self.target.exists())

    def probe(self, root, code):
        subprocess.run([root / "bin/python", "-I", "-B", "-c", code],
                       env={"PYTHONPATH": str(self.project)}, cwd=self.project,
                       check=True, timeout=10)

    def test_empty_environment(self):
        (self.project / "local_shadow.py").write_text("raise RuntimeError")
        root = self.store.folder / "empty"
        import sys
        subprocess.run([sys.executable, "-I", "-S", "-B", "-c", """
import runpy, sys
from pathlib import Path
prepare = runpy.run_path(sys.argv[1])['prepare']
restrict = runpy.run_path(str(Path(sys.argv[1]).with_name('isolation.py')))['restrict']
stage = Path.cwd() / 'stage'
stage.mkdir()
restrict([stage], deny_tcp=True)
for dest in ('outside', 'wheels/other', 'stage/../outside'):
    try:
        Path(dest).touch()
    except PermissionError:
        continue
    raise AssertionError(dest)
assert not list(prepare(stage / 'empty').iterdir())
""", wheels.__file__], cwd=self.store.folder, env={}, check=True, timeout=10)
        (self.store.folder / "stage/empty").rename(root)
        self.probe(root, """import importlib.util, site, sys
assert sys.prefix != sys.base_prefix and not site.ENABLE_USER_SITE
assert importlib.util.find_spec('local_shadow') is None
assert importlib.util.find_spec('pip') is None
assert all(p.startswith(sys.prefix + '/') for p in sys.path if 'site-packages' in p)
""")

    @unittest.skipUnless(__name__ == "__main__", "Instalación local solo por invocación explícita")
    def test_install(self):
        row = self.request(True)
        self.assertEqual((row["status"], row["result"]), ("consumed", "success"))
        self.assertFalse(permissions.catalog(self.store))
        self.probe(self.target, """import ultra_demo, sys, importlib.metadata
assert ultra_demo.VALUE == 42 and ultra_demo.__file__.startswith(sys.prefix + '/')
assert importlib.metadata.version('ultra-demo') == '1.0'
""")
        self.assertFalse(list(self.project.iterdir()))


if __name__ == "__main__":
    unittest.main()
