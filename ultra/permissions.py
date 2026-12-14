"""Permisos de un uso. Solo el coordinador define operaciones y ejecutores."""

import fcntl
import hashlib
import json
import os
import secrets
import stat
import tempfile
import time
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Callable

from . import persistence, wheels
from .store import OfficeError


@dataclass(frozen=True)
class Operation:
    category: str
    target: str
    arguments: tuple[str, ...]
    reason: str
    execute: Callable[[Path], bool]

    def scope(self):
        return dict(category=self.category, target=self.target,
                    arguments=list(self.arguments), reason=self.reason)


# Solo entradas fijas y revisadas, sin argumentos libres del modelo. Cada
# ejecutor debe garantizar aislamiento y tiempo límite antes de habilitarlo.
OPERATIONS: dict[str, Operation] = {}
TTL = 300
ACTIVE = ("pending", "approved")


def notion_authorized(store, scope, destination, operation):
    """Consulta una concesión externa del coordinador sin crearla ni modificarla."""
    operations = {'read', 'create', 'update'}
    if scope != store.folder.name or operation not in operations:
        return False
    try:
        store.validate_folder()
        path = store.folder.parent / 'notion.grant'
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1 or info.st_mode & 0o077 or info.st_size > 4096):
                return False
            grant = json.loads(stream.read(4097))
        if not isinstance(grant, dict) or set(grant) != {
                'version', 'enabled', 'project', 'destination', 'operations',
                'valid_from', 'expires_at'}:
            return False
        start, end = grant['valid_from'], grant['expires_at']
        return (type(grant['version']) is int and grant['version'] == 1
                and grant['enabled'] is True and grant['project'] == scope
                and grant['destination'] == destination
                and isinstance(grant['operations'], list)
                and len(grant['operations']) == len(operations)
                and set(grant['operations']) == operations
                and type(start) is int and type(end) is int
                and 0 <= start <= time.time() < end < 253402300800)
    except (OfficeError, OSError, ValueError, TypeError, OverflowError, RecursionError):
        return False


def catalog(store):
    available = OPERATIONS.copy()
    candidate = wheels.candidate(store)
    if candidate:
        requirement, digest, target = candidate
        available["wheel-" + digest] = Operation(
            "install", target, (requirement, "sha256=" + digest),
            "Instalar solo este wheel local en un entorno nuevo del proyecto, sin red.",
            partial(wheels.execute, store, requirement, digest),
        )
    return available


def _save(folder, records):
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
        try:
            stream.write(json.dumps({"version": 1, "records": records}).encode())
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(stream.name, folder / "registry.json")
            fd = os.open(folder, os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            Path(stream.name).unlink(missing_ok=True)


def _matches(record, job, task=None):
    if record["job_id"] != job["id"] or not job.get("tasks"):
        return False
    if task is None:
        task = job["tasks"][0]
    if record["turn"] != task["turn"]:
        return False
    if record.get("task_id") is not None:
        return record["task_id"] == task["id"]
    # Los registros anteriores solo sirven como evidencia de resultados.
    return (record["step"] == len(job["steps"])
            and sum(t["turn"] == record["turn"] for t in job["tasks"]) == 1)


def _fingerprint(row):
    fields = ("id", "project", "job_id", "task_id", "turn", "agent", "operation",
              "category", "target", "arguments", "reason", "created_at", "expires_at")
    payload = json.dumps([row.get(key) for key in fields], separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _refresh(store, records):
    active = [r for r in records.values() if r["status"] in ACTIVE]
    if not active:
        return
    available = catalog(store)
    jobs = {}
    for record in active:
        operation = available.get(record["operation"])
        if not record["created_at"] <= time.time() < record["expires_at"]:
            record["status"] = "expired"
            continue
        job_id = record["job_id"]
        if job_id not in jobs:
            try:
                jobs[job_id] = store.get(job_id)
            except OfficeError:
                jobs[job_id] = None
        job = jobs[job_id]
        task = next((t for t in job["tasks"] if t["id"] == record.get("task_id")),
                    None) if job else None
        if (not task or not _matches(record, job, task) or not operation
                or not (job["status"] == "running" or (
                    job["status"] == "paused" and job.get("process_interrupted") is True))
                or job.get("awaiting_approval") or job.get("plan")
                or ("persistent" in job and persistence.time_left(job) <= 0)
                or store.stop_marker(job).exists()
                or task["state"] not in ("ready", "running", "waiting")
                or record.get("fingerprint") != _fingerprint(record)
                or record["agent"] != record["turn"].split("/")[0]
                or record["expires_at"] != record["created_at"] + TTL
                or not operation.scope().items() <= record.items()):
            record["status"] = "cancelled"


@contextmanager
def registry(store, *, refresh=True, read_only=False):
    store.validate_folder()
    folder = store.folder / "permissions"
    if read_only:
        if not os.path.lexists(folder):
            yield {}
            return
        if (folder / 'registry.json').is_symlink():
            raise OfficeError('Registro de permisos incompatible.')
    else:
        folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077):
        raise OfficeError("El directorio de permisos debe ser privado.")
    # El registro se publica mediante reemplazo atómico. La lectura de una
    # instantánea no crea bloqueos ni persiste las caducidades calculadas.
    with (nullcontext() if read_only else (folder / 'lock').open('a')) as lock:
        if not read_only:
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            raw = (folder / "registry.json").read_bytes()
        except FileNotFoundError:
            raw = b'{"version":1,"records":{}}'
        try:
            data = json.loads(raw)
            records = data["records"]
            if data["version"] != 1 or not isinstance(records, dict):
                raise ValueError
            for key, record in records.items():
                if (not isinstance(record, dict) or key != record["id"]
                        or record["project"] != store.folder.name
                        or record["status"] not in (*ACTIVE, "consumed", "rejected",
                                                    "expired", "cancelled")
                        or not {"category", "target", "reason", "arguments", "turn", "agent",
                                "step", "job_id", "operation", "created_at", "expires_at",
                                "result"} <= record.keys()
                        or not isinstance(record["turn"], str)
                        or type(record["step"]) is not int
                        or type(record["expires_at"]) not in (float, int)
                        or not 0 <= record["expires_at"] < 253402300800):
                    raise ValueError
            before = {key: row.copy() for key, row in records.items()}
            if refresh:
                _refresh(store, records)
        except (KeyError, TypeError, ValueError) as exc:
            raise OfficeError("Registro de permisos inválido.") from exc
        yield records
        if not read_only and before != records:
            _save(folder, records)


def cancel(store, job=None, *, pause=False, launch=None):
    with registry(store) as records:
        if pause:
            if launch is not None:
                current = store.latest()
                if (current["id"] != job["id"] or current["status"] != "running"
                        or current.get("persistent", {}).get("launches") != launch):
                    raise OfficeError("El encargo ya cambió.")
            store.stop_marker(job).touch(mode=0o600)
        for row in records.values():
            if job is None or row["job_id"] == job["id"]:
                if row["status"] in ACTIVE:
                    row["status"] = "cancelled"


def lookup(records, permission_id):
    if not isinstance(permission_id, str) or permission_id not in records:
        raise OfficeError("Permiso desconocido en este proyecto.")
    return records[permission_id]


def decide(store, permission_id, approve):
    if type(approve) is not bool:
        raise OfficeError("Se requiere una decisión explícita.")
    with registry(store) as records:
        row = lookup(records, permission_id)
        accepted = row["status"] == "pending"
        if accepted:
            decided = time.time()
            if row["created_at"] <= decided < row["expires_at"]:
                row.update(status="approved" if approve else "rejected", decided_at=decided)
            else:
                row["status"] = "expired"
                accepted = False
    if not accepted:
        raise OfficeError("El permiso ya no está pendiente.")
    return row


def outcomes(store, job):
    with registry(store) as records:
        return [(r["operation"], r["result"] or r["status"])
                for r in records.values() if _matches(r, job)]


def uncertain_effects(store, job):
    """Consulta sin caducar ni cancelar solicitudes durante una validación."""
    if not (store.folder / "permissions").exists():
        return []
    with registry(store, refresh=False) as records:
        return [row.copy() for row in records.values()
                if row["job_id"] == job["id"] and row["status"] == "consumed"
                and row["result"] not in ("success", "failed")]


def pending(store, job):
    with registry(store) as records:
        return [row.copy() for row in records.values()
                if _matches(row, job) and row["status"] in ACTIVE]


def register(store, job, name, *, expected_scope=None):
    store.validate_folder()
    operation = catalog(store).get(name)
    if not operation or operation.category not in ("install", "internet", "external"):
        raise OfficeError("Operación no habilitada.")
    if expected_scope is not None and operation.scope() != expected_scope:
        raise OfficeError("El alcance cambió desde la consulta del catálogo.")
    created = time.time()
    task = job["tasks"][0]
    turn = task["turn"]
    key = secrets.token_hex(16)
    expected = dict(id=key, project=store.folder.name, job_id=job["id"],
                    task_id=task["id"], step=len(job["steps"]), turn=turn,
                    agent=turn.split("/")[0], operation=name, **operation.scope(),
                    created_at=created, expires_at=created + TTL)
    expected["fingerprint"] = _fingerprint(expected)
    with registry(store) as records:
        if store.stop_marker(job).exists():
            raise KeyboardInterrupt
        current = store.latest()
        persistence.check_time(current)
        if (not store.owns_lock() or job.get("project") != str(store.project)
                or not _matches(expected, current) or current["status"] != "running"
                or current.get("plan") or current.get("awaiting_approval")
                or current.get("active_task") not in (None, task["id"])
                or current["tasks"][0]["state"] not in ("running", "ready")
                or not set(current["tasks"][0]["dependencies"]) <= {
                    step["task_id"] for step in current["steps"]}):
            raise OfficeError("El turno no está habilitado para solicitar permisos.")
        if any(_matches(r, job) and r["operation"] == name and r["status"] != "cancelled"
               for r in records.values()):
            raise OfficeError("Operación ya solicitada en este turno.")
        records[key] = dict(expected, status="pending", result=None)
    print(f"Permiso pendiente {key} ({name})", flush=True)
    return key


def consume(store, job, key):
    """El coordinador llama bajo el bloqueo del proyecto. False indica espera."""
    with registry(store) as records:
        row = lookup(records, key)
        persistence.check_time(job)
        if not _matches(row, job) or row.get("task_id") != job["tasks"][0]["id"]:
            raise OfficeError("El permiso no corresponde al turno seleccionado.")
        if row["status"] == "pending":
            return False
        if row["status"] != "approved":
            return True
        current = store.latest()
        if (not store.owns_lock() or job.get("project") != str(store.project)
                or current["id"] != job["id"] or current["status"] != "running"
                or not _matches(row, current) or current.get("awaiting_approval")
                or current.get("plan") or current["exhausted"]
                or current["tasks"][0]["state"] not in ("ready", "running")
                or not set(current["tasks"][0]["dependencies"]) <= {
                    step["task_id"] for step in current["steps"]}
                or current.get("active_task") not in (None, row["task_id"])
                or store.stop_marker(current).exists()):
            raise OfficeError("El turno no está habilitado para consumir el permiso.")
        operation = catalog(store).get(row["operation"])
        decided = row.get("decided_at")
        consumed = time.time()
        if (not operation or operation.category not in ("install", "internet", "external")
                or not operation.scope().items() <= row.items()
                or row.get("fingerprint") != _fingerprint(row)
                or type(decided) not in (int, float)
                or not row["created_at"] <= decided <= consumed < row["expires_at"]
                or row["result"] is not None
                or any(other["id"] != key and _matches(other, job)
                       and other["operation"] == row["operation"]
                       and other["status"] == "consumed" for other in records.values())):
            row["status"] = "cancelled"
            return True
        persistence.check_time(current)
        row.update(status="consumed", consumed_at=consumed, result="unknown")

    # El consumo ya es duradero. Si hay interrupción, nunca repetir la llamada.
    try:
        success = operation.execute(store.project)
    except Exception:
        return True
    with registry(store) as records:
        lookup(records, key)["result"] = "success" if success is True else "failed"
    return True


def wait(store, job, key):
    while not consume(store, job, key):
        if store.stop_marker(job).exists():
            raise KeyboardInterrupt
        time.sleep(0.25)


def request(store, job, name):
    """Adaptador síncrono para llamadas directas del coordinador."""
    key = register(store, job, name)
    try:
        wait(store, job, key)
    except KeyboardInterrupt:
        with registry(store) as records:
            row = lookup(records, key)
            if row["status"] in ACTIVE:
                row["status"] = "cancelled"
        raise
