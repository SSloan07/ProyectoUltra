"""Estado privado por ruta canónica. El árbol de trabajo no necesita Git."""

import fcntl
import hashlib
import json
import os
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class OfficeError(RuntimeError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, project):
        self.project = Path(project).expanduser().resolve()
        if not self.project.is_dir():
            raise OfficeError(f"No existe el directorio {self.project}")
        if self.project in {Path("/"), Path.home().resolve()}:
            raise OfficeError("Selecciona la carpeta específica de un proyecto.")
        root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
        if not root.is_absolute():
            raise OfficeError("XDG_STATE_HOME debe ser una ruta absoluta.")
        key = hashlib.sha256(os.fsencode(self.project)).hexdigest()
        self.folder = (root / "proyectoultra" / key).resolve()
        if self.folder.is_relative_to(self.project):
            raise OfficeError("Usa XDG_STATE_HOME fuera del proyecto.")
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.current = self.folder / "current"

    def stop_marker(self, job):
        return self.folder / f"{int(job['id'])}.stop"

    @contextmanager
    def lock(self):
        # Cerrar, sin LOCK_UN explícito: el worker de fondo hereda el descriptor.
        with (self.folder / "lock").open("a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise OfficeError("Ya hay una tarea activa en este proyecto.") from None
            yield handle.fileno()

    def busy(self):
        try:
            with (self.folder / "lock").open("r") as handle:
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
                return False
        except FileNotFoundError:
            return False
        except BlockingIOError:
            return True

    def history(self):
        for path in sorted(self.folder.glob("*.json"), reverse=True):
            yield self.get(path.stem)

    def get(self, job_id):
        path = self.folder / f"{int(job_id)}.json"
        if not path.is_file():
            raise OfficeError(f"No existe la tarea {job_id} en este proyecto.")
        job = json.loads(path.read_text(encoding="utf-8"))
        if job["id"] != path.stem or job["project"] != str(self.project):
            raise OfficeError("El registro no corresponde a esta tarea.")
        return job

    def latest(self):
        if self.current.is_symlink():
            return self.get(self.current.readlink().stem)
        # También admite registros creados antes de permitir reanudar por ID.
        try:
            return next(self.history())
        except StopIteration:
            raise OfficeError(f"No hay tareas para {self.project}.") from None

    def inspect(self, job):
        if job["status"] == "running" and (
            not self.busy() or job["id"] != self.latest()["id"]
        ):
            job = self.get(job["id"])
            if job["status"] == "running":
                job.update(
                    status="paused",
                    error="El proceso terminó sin guardar el último paso.",
                )
        return job

    def create(self, objective, *, quick, model, timeout, retries):
        if not objective.strip():
            raise OfficeError("Escribe un objetivo concreto.")
        return {
            "id": str(time.time_ns()),
            "project": str(self.project),
            "objective": objective,
            "created": now(),
            "quick": quick,
            "model": model,
            "timeout": timeout,
            "retries": retries,
            "status": "running",
            "steps": [],
            "queue": ["rapido", "ejecucion", "revision"] if quick else ["director"],
            "error": None,
        }

    def save(self, job):
        job["updated"] = now()
        dest = self.folder / f"{int(job['id'])}.json"
        with tempfile.NamedTemporaryFile(dir=self.folder, delete=False) as stream:
            try:
                stream.write(json.dumps(job, ensure_ascii=False, indent=2).encode())
                stream.flush()
                os.fsync(stream.fileno())
                os.replace(stream.name, dest)
            finally:
                Path(stream.name).unlink(missing_ok=True)
        if not self.current.is_symlink() or self.current.readlink().name != dest.name:
            pointer = self.folder / ".next"
            pointer.unlink(missing_ok=True)
            pointer.symlink_to(dest.name)
            os.replace(pointer, self.current)
