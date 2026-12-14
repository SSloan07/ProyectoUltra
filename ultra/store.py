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


SCHEMA_VERSION = 2


def task_record(job, turn, index, dependencies=()):
    return dict(id=f"{job['id']}-{index}", turn=turn, dependencies=list(dependencies),
                state="ready", attempts=0, recoveries=0, next_attempt=None,
                deadline=None, last_progress=job.get("updated", job["created"]),
                reason=None)


def schedule(job, turns, start, previous=()):
    tasks = []
    group = None
    parents = list(previous)
    peers = []
    for index, turn in enumerate(turns, start):
        phase = turn.partition("/")[2] if "/" in turn else None
        if not phase or phase != group:
            parents = peers or parents
            peers = []
        task = task_record(job, turn, index, parents)
        tasks.append(task)
        peers.append(task["id"])
        group = phase
    return tasks


def upgrade(job):
    version = job.get("schema_version", 1)
    if type(version) is not int or version not in (1, SCHEMA_VERSION):
        raise OfficeError("Versión de registro incompatible.")
    if version == 1:
        steps = job["steps"]
        used = sum(step.get("verdict") == "changes" for step in steps)
        available = max(0, job["retries"] - used)
        job["remaining_fixes"] = min(job.get("remaining_fixes", available), available)
        legacy_active = job.get("active_task")
        job.update(schema_version=SCHEMA_VERSION, active_task=None)
        for key, default in dict(recovery_limit=2, recovery_delay=5, round_contexts={},
                                 incidents=[], notices={}, recovery_history={},
                                 exhausted=False).items():
            job.setdefault(key, default)
        for index, step in enumerate(steps):
            step.setdefault("task_id", f"{job['id']}-{index}")
        if (steps and steps[-1].get("verdict") == "changes"
                and used > job["retries"]
                and job["queue"][:2] == ["ejecucion", "revision"]):
            job["exhausted"] = True
            job["deferred_correction"] = job["queue"][:2]
            job["queue"] = job["queue"][2:]
            job.update(status="blocked", error="Se agotaron las correcciones automáticas.")
            job["notices"]["corrections"] = dict(category="corrections", at=job.get("updated", job["created"]))
        start = len(steps)
        occupied = {step["task_id"] for step in steps}
        prefix = f"{job['id']}-"
        for identifier in occupied:
            if isinstance(identifier, str) and identifier.startswith(prefix):
                suffix = identifier[len(prefix):]
                if suffix.isascii() and suffix.isdecimal():
                    start = max(start, int(suffix) + 1)
        while any(f"{job['id']}-{i}" in occupied
                  for i in range(start, start + len(job["queue"]))):
            start += 1
        job["tasks"] = schedule(job, job["queue"], start)
        job["next_task_id"] = max(job.get("next_task_id", 0), start + len(job["tasks"]))
        if job["status"] == "blocked" and job["tasks"] and not job["exhausted"]:
            # En v1 advance conservaba el turno bloqueado al frente de la cola.
            task = job["tasks"][0]
            message = job.get("error") or "Se necesita una aclaración para continuar."
            reason = job.get("reason") or "decision"
            if legacy_active is not None and legacy_active != task["id"]:
                reason = "ambiguous"
            task.update(state="blocked", reason=reason, message=message)
            job["notices"].setdefault(task["id"], dict(
                category=reason, at=job.get("updated", job["created"])))
    try:
        tasks = job["tasks"]
        identifiers = [t["id"] for t in tasks] + [s["task_id"] for s in job["steps"]]
        if (not isinstance(tasks, list) or len(set(identifiers)) != len(identifiers)
                or [t["turn"] for t in tasks] != job["queue"]
                or type(job["remaining_fixes"]) is not int
                or not 0 <= job["remaining_fixes"] <= job["retries"]
                or type(job["recovery_limit"]) is not int
                or not 0 <= job["recovery_limit"] <= 5
                or type(job["recovery_delay"]) is not int
                or not 1 <= job["recovery_delay"] <= 300
                or type(job["next_task_id"]) is not int
                or job["next_task_id"] < len(identifiers)
                or not isinstance(job["notices"], dict)
                or not isinstance(job["incidents"], list)
                or not isinstance(job["round_contexts"], dict)
                or not isinstance(job["recovery_history"], dict)
                or type(job["exhausted"]) is not bool
                or any(not isinstance(t["dependencies"], list)
                       or not set(t["dependencies"]) <= set(identifiers)
                       or t["state"] not in ("ready", "running", "waiting", "blocked", "publishing")
                       or type(t["attempts"]) is not int or t["attempts"] < 0
                       or type(t["recoveries"]) is not int
                       or not 0 <= t["recoveries"] <= job["recovery_limit"]
                       or any(t[k] is not None and (type(t[k]) not in (int, float)
                              or not 0 <= t[k] < 253402300800)
                              for k in ("next_attempt", "deadline"))
                       for t in tasks)):
            raise ValueError
        if "persistent" in job:
            from . import persistence
            persistence.validate(job)
    except (KeyError, TypeError, ValueError) as exc:
        raise OfficeError("Registro de tareas incompatible o incompleto.") from exc
    return job


class Store:
    def __init__(self, project, *, create=True):
        self.project = Path(project).expanduser().resolve()
        if not self.project.is_dir():
            raise OfficeError(f"No existe el directorio {self.project}")
        if self.project in {Path("/"), Path.home().resolve()}:
            raise OfficeError("Selecciona la carpeta específica de un proyecto.")
        root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
        if not root.is_absolute():
            raise OfficeError("XDG_STATE_HOME debe ser una ruta absoluta.")
        key = hashlib.sha256(os.fsencode(self.project)).hexdigest()
        self.folder = root / "proyectoultra" / key
        self.validate_folder()
        if create:
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.validate_folder()
        self.current = self.folder / "current"

    def validate_folder(self):
        if ".." in self.folder.parts or any(
            path.is_symlink() for path in (self.folder, *self.folder.parents)
        ):
            raise OfficeError("El estado no admite enlaces ni redirecciones.")
        state_root = self.folder.parent
        if (state_root.is_relative_to(self.project)
                or self.project.is_relative_to(state_root)):
            raise OfficeError("El proyecto y el estado privado no pueden solaparse.")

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
            with self.coordinator(handle.fileno()) as fd:
                yield fd

    @contextmanager
    def coordinator(self, fd):
        # El proceso de fondo recibe el mismo descriptor bloqueado del lanzador.
        if not os.path.samestat(os.fstat(fd), (self.folder / "lock").stat()):
            raise OfficeError("El bloqueo no corresponde a este proyecto.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise OfficeError("El coordinador no posee el bloqueo del proyecto.") from None
        self._coordinator_fd = fd
        try:
            yield fd
        finally:
            self._coordinator_fd = None

    def owns_lock(self):
        return getattr(self, "_coordinator_fd", None) is not None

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
        return upgrade(job)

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
            # Solo los trabajos nuevos tienen trazabilidad desde su creación.
            "interventions": [],
            "quick": quick,
            "model": model,
            "timeout": timeout,
            "retries": retries,
            "status": "running",
            "steps": [],
            "queue": ["rapido", "ejecucion", "revision"] if quick else ["director"],
            "error": None,
        }

    def save(self, job, *, make_current=True):
        upgrade(job)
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
        if not make_current:
            return
        if not self.current.is_symlink() or self.current.readlink().name != dest.name:
            pointer = self.folder / ".next"
            pointer.unlink(missing_ok=True)
            pointer.symlink_to(dest.name)
            os.replace(pointer, self.current)
