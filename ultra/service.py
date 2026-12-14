"""Servicio local compartido. start y resume devuelven una instantánea en
segundo plano o el código de salida en primer plano (CLI, hilo principal).
"""

import signal
import subprocess
import sys
from pathlib import Path
from threading import Thread

from . import permissions, persistence
from .engine import RECOVERABLE, ProcessInterrupted, recover_effects, work
from .store import OfficeError, Store, now, upgrade


def _resumable_blocks(job):
    return [task for task in job.get("tasks", [])
            if task["state"] == "blocked"
            and task["reason"] not in ("deadline", "uncertain", "ambiguous")]


def _snapshot(store, job):
    state = store.inspect(job)
    uncertain = state["status"] != "running" and recover_effects(store, state)
    unsafe = uncertain or state.get("exhausted") or (
        state["status"] != "running" and persistence.limit(state) is not None
    ) or any(
        task.get("reason") in ("uncertain", "ambiguous") for task in state.get("tasks", []))
    blocks = (_resumable_blocks(state) if not unsafe and not state.get("awaiting_approval")
              and state["status"] in ("blocked", "failed", "paused") else [])
    active = state.get("active_task") if state["status"] == "running" else None
    effective = next((task for task in state.get("tasks", []) if task["id"] == active), None)
    return dict(
        state,
        active_task=active,
        unsafe_resume=bool(unsafe),
        resume_task=blocks[0]["id"] if len(blocks) == 1 else None,
        resume_tasks=[task["id"] for task in blocks],
        selection_required=len(blocks) > 1,
        note_required=[task["id"] for task in blocks
                       if task["reason"] in ("decision", "invalid_response")],
        effective_turn=effective["turn"] if effective else None,
        next_recovery=min((task["next_attempt"] for task in state.get("tasks", [])
                           if task["state"] == "waiting" and task["next_attempt"] is not None),
                          default=None),
        awaiting_approval=state.get("awaiting_approval", False),
        pause_requested=state["status"] == "running" and store.stop_marker(state).exists(),
    )


def inspect(project, job_id=None):
    store = Store(project)
    job = store.latest() if job_id is None else store.get(job_id)
    return _snapshot(store, job)


def history(project):
    store = Store(project)
    return [_snapshot(store, job) for job in store.history()]


def pause(project, job_id, *, launch=None):
    store = Store(project)
    job = store.get(job_id)
    if job["id"] != store.latest()["id"]:
        raise OfficeError("La tarea seleccionada no es la vigente.")
    if job["status"] != "running" or not store.busy():
        raise OfficeError("No hay una tarea en ejecución.")
    permissions.cancel(store, job, pause=True, launch=launch)
    return _snapshot(store, store.get(job_id))


def _validate(timeout, retries):
    if timeout is not None and (type(timeout) is not int or timeout < 1):
        raise OfficeError("Usa un tiempo de espera entero positivo.")
    if type(retries) is not int or not 0 <= retries <= 5:
        raise OfficeError("Usa entre 0 y 5 correcciones.")


def start(project, objective, *, quick=False, plan=False, model=None,
          timeout=900, retries=None, background=True, recovery_limit=2, recovery_delay=5,
          persistent=False, minutes=None, max_turns=None, guard=None):
    store = Store(project)
    if type(persistent) is not bool or (persistent and quick):
        raise OfficeError("El modo persistente y el modo rápido son independientes.")
    if not persistent and (minutes is not None or max_turns is not None):
        raise OfficeError("Usa --persistent para fijar un plazo o un límite de turnos.")
    if retries is None:
        retries = 5 if persistent else 1
    _validate(timeout, retries)
    if (type(recovery_limit) is not int or not 0 <= recovery_limit <= 5
            or type(recovery_delay) is not int or not 1 <= recovery_delay <= 300):
        raise OfficeError("Usa de 0 a 5 recuperaciones y una espera de 1 a 300 segundos.")
    with store.lock() as fd:
        if guard is not None:
            guard(store)
        job = store.create(
            objective, quick=quick, model=model, timeout=timeout or 900, retries=retries,
        )
        if persistent:
            job["persistent"] = persistence.create(
                persistence.MINUTES if minutes is None else minutes,
                persistence.MAX_TURNS if max_turns is None else max_turns,
            )
        upgrade(job)
        job.update(plan=plan, recovery_limit=recovery_limit, recovery_delay=recovery_delay)
        for previous in store.history():
            for event in previous["incidents"]:
                category = event.get("category")
                outcome = event.get("outcome")
                if (category in RECOVERABLE
                        and event.get("strategy") == "backoff"
                        and outcome in ("recovered", "failed")):
                    counts = job["recovery_history"].setdefault(category, {})
                    counts[outcome] = counts.get(outcome, 0) + 1
        return _launch(store, job, fd, background)


def resume(project, job_id, *, approve=False, note=None, model=None,
           timeout=None, background=True, task_id=None, guard=None):
    store = Store(project)
    with store.lock() as fd:
        if guard is not None:
            guard(store)
        job = store.latest() if job_id is None else store.get(job_id)
        from copy import deepcopy
        checkpoint = deepcopy(job)
        if recover_effects(store, job):
            if job != checkpoint:
                store.save(job, make_current=False)
            raise OfficeError("Hay efectos inciertos. Revisa el proyecto antes de iniciar otro encargo.")
        # El bloqueo exclusivo garantiza que ya no hay un coordinador activo.
        # Normalizar solo en memoria hasta que la selección sea válida.
        if job["status"] == "running":
            job["status"] = "paused"
        if job["status"] == "completed":
            raise OfficeError("Esta tarea ya se completó.")
        persistence.check(job)
        if job["exhausted"]:
            raise OfficeError("Se agotaron las correcciones. Revisa el informe y crea un nuevo encargo.")
        if not job["tasks"]:
            raise OfficeError("No hay tareas pendientes que se puedan reanudar.")
        if any(task["reason"] == "ambiguous" for task in job["tasks"]):
            raise OfficeError("No se pudo identificar con seguridad el turno bloqueado.")
        if job.get("awaiting_approval") and task_id is not None:
            raise OfficeError("Aprueba el plan por separado de la reanudación de un turno.")
        if job.get("awaiting_approval"):
            if approve is not True:
                raise OfficeError("Aprueba el plan explícitamente antes de editar.")
            job.update(plan=False, awaiting_approval=False)
            job["notices"].pop("plan", None)
        elif approve is not False:
            raise OfficeError("No hay un plan pendiente de aprobación.")
        if note is not None:
            if not isinstance(note, str):
                raise OfficeError("La aclaración debe ser texto.")
            note = note.strip() or None
        blocks = _resumable_blocks(job)
        selected = None
        previous_error = job["error"]
        if task_id is not None:
            selected = next((task for task in blocks if task["id"] == task_id), None)
            if selected is None:
                raise OfficeError("El turno indicado no tiene un bloqueo reanudable.")
        elif job["status"] in ("blocked", "failed", "paused") and blocks:
            if len(blocks) > 1:
                raise OfficeError("Hay varios bloqueos. Consulta status --all y elige uno con --task.")
            selected = blocks[0]
        elif job["status"] == "blocked":
            raise OfficeError(job["error"] or "No hay un bloqueo que se pueda reanudar.")
        if selected is not None:
            if selected["reason"] in ("decision", "invalid_response") and not note:
                raise OfficeError("Este turno necesita una aclaración explícita con --note.")
            previous_error = selected.get("message") or previous_error
            selected.update(state="ready", reason=None, next_attempt=None)
            selected.pop("message", None)
            job["notices"].pop(selected["id"], None)
        _validate(timeout, job["retries"])
        if timeout is not None:
            job["timeout"] = timeout
        if model:
            job["model"] = model
        if note:
            clarification = {"previous_error": previous_error, "note": note}
            if selected is not None:
                clarification["task_id"] = selected["id"]
            job.setdefault("notes", []).append(clarification)
        if "interventions" in job:
            kind = "approval" if approve else "clarification" if note else "resume"
            job["interventions"].append(dict(kind=kind, at=now()))
        return _launch(store, job, fd, background)


def recover_persistent(project):
    """Recupera solo al coordinador perdido del encargo vigente y autorizado."""
    store = Store(project, create=False)
    if not store.current.is_symlink() or store.busy():
        return False

    def interrupted(job):
        return ("persistent" in job and not job["exhausted"] and job["tasks"]
                and not job.get("awaiting_approval") and not job.get("manual_restart")
                and (job["status"] == "running" or (
                    job["status"] == "paused" and job.get("process_interrupted") is True)))

    if not interrupted(store.latest()):
        return False
    with store.lock() as fd:
        job = store.latest()
        if not interrupted(job):
            return False
        if recover_effects(store, job):
            store.save(job)
            return False
        if store.stop_marker(job).exists():
            # Se pudo perder la señal del proceso justo después de escribir
            # el marcador. Terminar la pausa sin eliminarlo ni reiniciar.
            job.update(status="paused", active_task=None, process_interrupted=False)
            store.save(job)
            permissions.cancel(store, job)
            return False
        if (job["notices"] or any(t["state"] == "blocked" or t["reason"] in (
                "ambiguous", "uncertain", "decision") for t in job["tasks"])):
            return False
        reason = persistence.limit(job)
        if reason:
            persistence.halt(job, reason)
            store.save(job)
            permissions.cancel(store, job)
            return False
        with permissions.registry(store, read_only=True) as records:
            if any(r["job_id"] == job["id"] and r["status"] in permissions.ACTIVE
                   for r in records.values()):
                # Ni la caducidad ni una aprobación deben arrancar al trabajador.
                job.update(status="paused", process_interrupted=True, active_task=None,
                           manual_restart=True, error="Revisa el permiso antes de reanudar.")
                store.save(job)
                return False
        p = job["persistent"]
        if p["restarts"] >= persistence.RESTARTS:
            job.update(status="paused", process_interrupted=False, active_task=None,
                       error=persistence.MESSAGES["restarts"])
            store.save(job)
            return False
        p["restarts"] += 1
        _launch(store, job, fd, True, automatic=True)
        return True


def interrupt(*_):
    raise ProcessInterrupted


def worker(project, fd):
    signal.signal(signal.SIGTERM, interrupt)
    store = Store(project)
    with store.coordinator(fd):
        return work(store, store.latest(), fd)


def _launch(store, job, fd, background, *, automatic=False):
    marker = store.stop_marker(job)
    if marker.exists():
        if automatic:
            raise OfficeError("Se ha solicitado una pausa.")
        # Una pausa explícita puede haber interrumpido la cancelación anterior.
        permissions.cancel(store, job)
        marker.unlink(missing_ok=True)
    job.pop("process_interrupted", None)
    job.pop("manual_restart", None)
    if "persistent" in job:
        persistence.check(job)
        job["persistent"]["launches"] += 1
    job.update(status="running", error=None, active_task=None)
    store.save(job)
    if not background:
        signal.signal(signal.SIGTERM, interrupt)
        return work(store, job, fd)
    try:
        _spawn(store, fd)
    except OSError as exc:
        job.update(status="failed", error=str(exc))
        store.save(job)
        raise
    return _snapshot(store, job)


def _spawn(store, fd):
    # El hijo conserva el bloqueo hasta salir, aunque se cierre la terminal.
    bootstrap = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from ultra.service import worker; sys.exit(worker(sys.argv[2], int(sys.argv[3])))"
    )
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-c",
            bootstrap,
            str(Path(__file__).resolve().parents[1]),
            str(store.project),
            str(fd),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        pass_fds=(fd,),
        cwd=store.folder,
    )
    # La interfaz puede seguir abierta durante muchas ejecuciones.
    Thread(target=child.wait, daemon=True).start()


def list_permissions(project, job_id=None):
    """Devuelve las solicitudes más recientes primero, incluidas las resueltas."""
    store = Store(project)
    with permissions.registry(store) as records:
        return [row for row in reversed(records.values())
                if job_id is None or row["job_id"] == str(job_id)]


def get_permission(project, permission_id):
    with permissions.registry(Store(project)) as records:
        return permissions.lookup(records, permission_id)


def decide_permission(project, permission_id, approve):
    """approve debe ser estrictamente True o False."""
    return permissions.decide(Store(project), permission_id, approve)
