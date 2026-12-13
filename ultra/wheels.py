"""Instalador sin red para un subconjunto estricto de wheels de Python puro."""

import base64
import csv
import hashlib
import io
import os
import re
import resource
import runpy
import stat
import subprocess
import sys
import tempfile
import venv
import zipfile
from email.parser import BytesParser
from pathlib import Path


FILENAME = re.compile(r"([a-z][a-z0-9_]{0,63})-([0-9]{1,5}(?:\.[0-9]{1,5}){0,3})-py3-none-any\.whl")
LIMIT = 4 * 1024 * 1024


def _private(path):
    info = path.lstat()
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and not info.st_mode & 0o077)


def snapshot(folder):
    """Solo el usuario provisiona este directorio, fuera del proyecto."""
    source = folder / "wheels"
    if not _private(folder) or not _private(source):
        raise ValueError
    with os.scandir(source) as files:
        entry = next(files, None)
        if not entry or next(files, None) or not FILENAME.fullmatch(entry.name):
            raise ValueError
    fd = os.open(entry.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.getuid() or info.st_mode & 0o022):
            raise ValueError
        data = stream.read(LIMIT + 1)
    if not 0 < len(data) <= LIMIT:
        raise ValueError
    return entry.name, hashlib.sha256(data).hexdigest(), data


def candidate(store):
    try:
        if (any(Path(path).resolve().is_relative_to(store.project)
                for path in (__file__, sys.executable, sys.base_prefix))
                or Path(sys.executable).is_relative_to(store.project)
                or store.folder.resolve() != store.folder
                or store.project.is_relative_to(store.folder)):
            return None
        filename, digest, _ = snapshot(store.folder)
        target = "venv-" + digest
        if os.path.lexists(store.folder / target):
            return None
        name, version = FILENAME.fullmatch(filename).groups()
        return name + "==" + version, digest, target
    except (OSError, ValueError):
        return None


def contents(filename, data):
    name, version = FILENAME.fullmatch(filename).groups()
    meta = f"{name}-{version}.dist-info/"
    required = {meta + key for key in ("WHEEL", "METADATA", "RECORD")}
    files = {}
    size = 0
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for item in archive.infolist():
            path = item.filename
            size += item.file_size
            if (len(files) >= 512 or size > 4 * LIMIT or len(path) > 240
                    or item.orig_filename != path or path in files
                    or stat.S_IFMT(item.external_attr >> 16) not in (0, stat.S_IFREG)
                    or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    or not (path in required or re.fullmatch(
                        r"(?:[A-Za-z_]\w*/)*[A-Za-z_]\w*\.py", path, re.ASCII))
                    or path in ("sitecustomize.py", "usercustomize.py")
                    or path.startswith(("sitecustomize/", "usercustomize/"))):
                raise ValueError
            files[path] = archive.read(item)
    if not required < files.keys():
        raise ValueError
    wheel = BytesParser().parsebytes(files[meta + "WHEEL"])
    package = BytesParser().parsebytes(files[meta + "METADATA"])
    if (wheel["Wheel-Version"] != "1.0" or wheel["Root-Is-Purelib"] != "true"
            or wheel.get_all("Tag") != ["py3-none-any"]
            or package.get("Name", "").lower().replace("-", "_") != name
            or package["Version"] != version or "Requires-Dist" in package
            or "Requires-Python" in package):
        raise ValueError
    record = meta + "RECORD"
    expected = {path: ("sha256=" + base64.urlsafe_b64encode(
        hashlib.sha256(blob).digest()).decode().rstrip("="), str(len(blob)))
        for path, blob in files.items()}
    expected[record] = ("", "")
    for path, checksum, length in csv.reader(io.StringIO(files[record].decode())):
        if expected.pop(path, None) != (checksum, length):
            raise ValueError
    if expected:
        raise ValueError
    return files


class Environment(venv.EnvBuilder):
    def setup_scripts(self, context):
        # No generar scripts de activación con rutas temporales.
        pass


def prepare(root):
    Environment(with_pip=False, symlinks=False).create(root)
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    purelib = root / "lib" / version / "site-packages"
    if not purelib.is_dir() or purelib.resolve() != purelib:
        raise ValueError
    return purelib


def install(folder, requirement, digest, stage):
    restrict = runpy.run_path(str(Path(__file__).with_name("isolation.py")))["restrict"]
    restrict([stage], deny_tcp=True)
    filename, actual, data = snapshot(folder)
    if actual != digest or "==".join(FILENAME.fullmatch(filename).groups()) != requirement:
        raise ValueError
    files = contents(filename, data)
    purelib = prepare(Path(stage) / "env")
    for path, blob in files.items():
        dest = purelib / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(blob)


def execute(store, requirement, digest, project):
    target = "venv-" + digest
    if store.project != project or candidate(store) != (requirement, digest, target):
        return False
    with tempfile.TemporaryDirectory(dir=store.folder) as stage:
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(Path(__file__).resolve()),
             requirement, digest, stage],
            cwd=store.folder, env={}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=30, close_fds=True,
        )
        if result.returncode or os.path.lexists(store.folder / target):
            return False
        (Path(stage) / "env").rename(store.folder / target)
        return True


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024**2,) * 2)
    install(Path.cwd(), *sys.argv[1:])
