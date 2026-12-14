"""Mandatos locales de Dirección, separados de la conversación con Codex."""

import hashlib
import hmac
import os
import secrets
import threading
import time
from datetime import datetime

from . import permissions, persistence, service
from .office_labels import ROLES, title
from .store import OfficeError, Store

TTL = 300


def _latest(store):
    if store.current.is_symlink():
        return store.latest()
    return next(store.history(), None)


def _validate(payload):
    if not isinstance(payload, dict) or payload.get("role") != "director":
        raise ValueError
    action = payload.get("action")
    fields = {"role", "action"}
    if action == "prepare":
        if payload.keys() != fields | {"objective", "minutes", "max_turns", "plan"}:
            raise ValueError
        value = payload["objective"]
        if (not isinstance(value, str) or not 1 <= len(value) <= 1200 or not value.strip()
                or any(ord(c) < 32 and c not in "\t\r\n" for c in value)
                or type(payload["plan"]) is not bool):
            raise ValueError
        value.encode("utf-8")
        try:
            persistence.validate_limits(payload["minutes"], payload["max_turns"])
        except OfficeError:
            raise ValueError from None
    elif action in ("start", "pause", "resume"):
        key = "ticket" if action == "start" else "ref"
        if (payload.keys() != fields | {key} or not isinstance(payload[key], str)
                or not payload[key].isascii() or not 1 <= len(payload[key]) <= 80):
            raise ValueError
    else:
        raise ValueError
    return action


def _attention(store, job):
    if job.get("awaiting_approval"):
        return "plan"
    with permissions.registry(store, read_only=True) as records:
        for row in records.values():
            if row["job_id"] != job["id"]:
                continue
            if row["status"] in permissions.ACTIVE:
                return "permission"
            if row["status"] == "consumed" and row["result"] not in ("success", "failed"):
                return "uncertain"
    for task in job["tasks"]:
        if task["state"] == "publishing" and job["status"] != "running":
            return "uncertain"
        if task["state"] == "blocked":
            return "decision" if task["reason"] == "decision" else "review"
    if job["notices"] or job["exhausted"] or job["status"] in ("failed", "blocked"):
        return "review"
    return None


class Director:
    """Se crea por servidor y proyecto. Los borradores caducan y solo se usan una vez."""

    def __init__(self, project):
        self.project = Store(project, create=False).project
        self._folder = self.project.stat()
        self.token = secrets.token_urlsafe(32)
        self._secret = secrets.token_bytes(32)
        self._tickets = {}
        self._lock = threading.Lock()

    def check_project(self):
        # Una orden dirigida a una carpeta no se transfiere a otra que ocupe
        # su ruta mientras el navegador sigue abierto.
        if (self.project.resolve() != self.project
                or not os.path.samestat(self._folder, self.project.stat())):
            raise OfficeError("La carpeta ha cambiado. Vuelve a abrir la oficina.")

    def _ref(self, job):
        if job is None:
            return None
        # Una pausa antigua nunca se aplica a un nuevo arranque del mismo encargo.
        launch = job.get("persistent", {}).get("launches", 0)
        message = f"{job['id']}:{launch}:{job['status']}"
        return hmac.new(self._secret, message.encode(), hashlib.sha256).hexdigest()

    def _can_start(self, job):
        # El bloqueo de Store excluye otro trabajador activo. Si se perdió un
        # proceso corriente, solo el modo persistente puede reclamar la plaza.
        return not job or "persistent" not in job or job["status"] != "running"

    def state(self):
        self.check_project()
        store = Store(self.project, create=False)
        current = _latest(store)
        busy = store.busy()
        result = dict(can_start=not busy and self._can_start(current),
                      defaults=dict(minutes=persistence.MINUTES, max_turns=persistence.MAX_TURNS))
        if not current or "persistent" not in current:
            return result
        job = store.inspect(current)
        p = job["persistent"]
        stopping = job["status"] == "running" and store.stop_marker(job).exists()
        issue = persistence.limit(job) if job["status"] == "paused" else p["reason"]
        issue = issue or _attention(store, job)
        role = job["queue"][0] if job["queue"] else ""
        result["current"] = dict(
            ref=self._ref(current), status=job["status"], stopping=stopping, attention=issue,
            title=title(job["objective"], datetime.fromisoformat(job["created"])),
            role=ROLES.get(role), used=persistence.used(job), max_turns=p["max_turns"],
            deadline=p["deadline"], restarts=p["restarts"],
            cycle=max(1, sum(s["turn"] == "director" for s in job["steps"]) + (role == "director")),
            can_pause=job["status"] == "running" and not stopping,
            can_resume=bool(not busy and current["status"] == "paused" and not issue and job["tasks"]),
        )
        return result

    def expire(self):
        with self._lock:
            current = time.monotonic()
            self._tickets = {k: v for k, v in self._tickets.items() if v[0] > current}

    def handle(self, payload):
        action = _validate(payload)
        self.expire()
        with self._lock:
            self.check_project()
            store = Store(self.project, create=False)
            if action == "prepare":
                job = _latest(store)
                if store.busy() or not self._can_start(job):
                    raise OfficeError("Ya hay un encargo en curso.")
                draft = dict(objective=payload["objective"].strip(), minutes=payload["minutes"],
                             max_turns=payload["max_turns"], plan=payload["plan"])
                ticket = secrets.token_urlsafe(32)
                if len(self._tickets) >= 8:
                    self._tickets.pop(next(iter(self._tickets)))
                self._tickets[ticket] = (time.monotonic() + TTL, self._ref(job), draft)
                return dict(ticket=ticket, project=store.project.name, **draft)
            if action == "start":
                record = self._tickets.pop(payload["ticket"], None)
                if record is None:
                    raise OfficeError("Vuelve a revisar el encargo.")
                until, previous, draft = record

                def confirm(locked):
                    self.check_project()
                    current = _latest(locked)
                    if (time.monotonic() >= until or self._ref(current) != previous
                            or not self._can_start(current)):
                        raise OfficeError("El encargo cambió o caducó.")

                service.start(self.project, persistent=True, background=True, guard=confirm, **draft)
            else:
                def check(locked):
                    self.check_project()
                    job = _latest(locked)
                    if (not job or "persistent" not in job
                            or not hmac.compare_digest(self._ref(job), payload["ref"])):
                        raise OfficeError("El encargo cambió.")
                    if action == "resume" and (
                            job["status"] != "paused" or _attention(locked, job)):
                        raise OfficeError("Revisa el encargo antes de continuar.")
                    return job

                job = check(store)
                if action == "pause":
                    service.pause(self.project, job["id"], launch=job["persistent"]["launches"])
                else:
                    service.resume(self.project, job["id"], background=True, guard=check)
            return self.state()
