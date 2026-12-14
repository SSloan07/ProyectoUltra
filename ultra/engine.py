"""Turnos secuenciales, con el mismo contexto para todos los jefes de cada ronda."""

import json
import time

from . import office, permissions, persistence, runner
from .store import OfficeError, now, schedule, upgrade

RECOVERABLE = frozenset(("network", "timeout", "rate_limit", "invalid_response"))

WRITERS = {*office.SPECIALISTS[office.IMPLEMENTATION], "ejecucion"}
SPECIALISTS = {name for team in office.SPECIALISTS.values() for name in team}
LABELS = {
    **office.HEADS,
    "rapido": "Plan rápido",
    "director": "Jefe general",
    "acuerdo": "Acuerdo de la mesa",
    "ejecucion": "Implementación",
    "revision": "Revisión",
    "cierre": "Entrega y mantenimiento",
}


class ProcessInterrupted(KeyboardInterrupt):
    """Terminación del proceso sin una petición explícita de pausa."""


def label(turn):
    role, _, number = turn.partition("/")
    return LABELS.get(role, role) + (f" · ronda {number}" if number else "")


def agenda(chosen, *, slots=None):
    if len(chosen) > 3 or len(set(chosen)) != len(chosen) or set(chosen) - SPECIALISTS:
        raise runner.InvalidResponse(
            "El director devolvió una selección de especialistas inválida."
        )
    if slots is not None:
        chosen = chosen[:max(0, slots - 2)]
        return [
            *(s for s in chosen if s not in WRITERS),
            *(s for s in chosen if s in WRITERS),
            "ejecucion", "revision",
        ]
    return [
        *(s for s in chosen if s not in WRITERS),
        *(f"{head}/{n}" for n in (1, 2) for head in office.HEADS),
        "acuerdo",
        *(s for s in chosen if s in WRITERS),
        "ejecucion",
        "revision",
        "cierre",
    ]


def context(job, turn):
    # Después del acuerdo se conserva el plan y el trabajo más reciente.
    # Cada jefe recibe la ronda anterior completa, sin sesgo de orden.
    reports = []
    for step in job["steps"]:
        name = step["turn"]
        if "/" in turn and name.endswith(turn[turn.index("/") :]):
            continue
        if name == "acuerdo":
            reports.clear()
        reports.append((name, step["summary"][:5000]))
    if turn.split("/")[0] in office.HEADS:
        phase = "Ronda " + turn.split("/")[1] + " de 2. "
    else:
        phase = ""
    if len(reports) > 21:
        reports = reports[:1] + reports[-20:]
    for note in job.get("notes", []):
        if note.get("task_id") is not None:
            continue
        if note["previous_error"]:
            reports.append(("Bloqueo anterior", note["previous_error"][:5000]))
            reports.append(("Respuesta del usuario", note["note"]))
    return phase + json.dumps(reports, ensure_ascii=False)


def _notice(job, key, category):
    job["notices"].setdefault(key, dict(category=category, at=now()))


def _event(job, task, category, outcome):
    job["incidents"].append(dict(task_id=task["id"], category=category,
                                 strategy="backoff", outcome=outcome, at=now()))


def _choose(job):
    tasks = job["tasks"]
    if not tasks or job["exhausted"]:
        return None
    first = tasks[0]["turn"]
    peers = [tasks[0]]
    if "/" in first and first.partition("/")[0] in office.HEADS:
        for task in tasks[1:]:
            head, _, phase = task["turn"].partition("/")
            if head not in office.HEADS or phase != first.partition("/")[2]:
                break
            peers.append(task)
    done = {step["task_id"] for step in job["steps"]}
    current = time.time()
    waiting = []
    for task in peers:
        if not set(task["dependencies"]) <= done or task["state"] == "blocked":
            continue
        if task["state"] == "publishing" or task.get("reason") in ("uncertain", "ambiguous"):
            return None
        if task["next_attempt"] is not None and task["next_attempt"] > current:
            waiting.append(task["next_attempt"])
            continue
        tasks.insert(0, tasks.pop(tasks.index(task)))
        job["queue"] = [item["turn"] for item in tasks]
        return task
    job["active_task"] = None
    if waiting:
        return min(waiting)
    blocked = [task for task in peers if task["state"] == "blocked"]
    if blocked:
        task = blocked[0]
        job.update(status="blocked", error=task.get("message") or job.get("error")
                   or "Se necesita revisar el bloqueo pendiente.")
        for item in blocked:
            _notice(job, item["id"], item["reason"] or "decision")
    else:
        job.update(status="blocked", error="Ciclo o dependencia pendiente fuera de la ronda.")
        _notice(job, "dependencies", "dependencies")
    return None


def _recover(job, task, exc):
    # Un escritor solo puede repetir una respuesta descartada antes de los efectos.
    if (task["state"] != "running" or exc.code not in RECOVERABLE
            or (task["turn"] in WRITERS and not isinstance(exc, runner.InvalidResponse))
            or task["recoveries"] >= job["recovery_limit"]):
        return False
    prior = job["recovery_history"].get(exc.code, {})
    factor = 2 if prior.get("failed", 0) > prior.get("recovered", 0) else 1
    delay = min(300, job["recovery_delay"] * factor * 2 ** task["recoveries"])
    next_attempt = time.time() + delay
    if next_attempt >= task["deadline"]:
        return False
    task.update(state="waiting", reason=exc.code, next_attempt=next_attempt,
                recoveries=task["recoveries"] + 1, last_progress=now())
    job["active_task"] = None
    _event(job, task, exc.code, "scheduled")
    return True


def advance(job, result):
    turn, *remaining = job["queue"]
    verdict = result["verdict"]
    if turn != "director" and result["specialists"] != []:
        raise runner.InvalidResponse("Solo el director puede seleccionar especialistas.")
    if turn == "director":
        capacity = persistence.slots(job) if "persistent" in job else None
        remaining = agenda(result["specialists"], slots=capacity)
    if verdict == "changes" and turn != "revision":
        raise runner.InvalidResponse("Solo el revisor puede solicitar una corrección.")
    upgrade(job)
    task = job["tasks"][0]
    job["active_task"] = None
    # Un bloqueo conserva la tarea pendiente y no entra en steps. Guardar el
    # primer veredicto antes de salir, sin atribuir el de hoy a un intento
    # antiguo cuyo resultado se desconoce.
    if turn == "revision" and not any(step["turn"] == "revision" for step in job["steps"]):
        clarified = any(note.get("task_id") == task["id"] for note in job.get("notes", []))
        first = task["attempts"] <= task["recoveries"] + 1 and not clarified
        if first or verdict != "ok":
            job.setdefault("first_review_verdict", verdict)
    if verdict == "blocked":
        task.update(state="blocked", reason="decision", message=result["summary"],
                    next_attempt=None)
        _notice(job, task["id"], "decision")
        _choose(job)
        return
    if task["reason"] in RECOVERABLE:
        _event(job, task, task["reason"], "recovered")
    job["notices"].pop(task["id"], None)
    job["tasks"].pop(0)
    if turn == "director":
        job["tasks"] = schedule(job, remaining, job["next_task_id"], [task["id"]])
        job["next_task_id"] += len(remaining)
    if verdict == "changes":
        if "persistent" in job and persistence.stalled(job, result["summary"]):
            persistence.halt(job, "stalled")
        elif job["remaining_fixes"] == 0:
            job.update(status="blocked", exhausted=True,
                       error="Se agotaron las correcciones automáticas. Revisa el informe.")
            _notice(job, "corrections", "corrections")
        else:
            job["remaining_fixes"] -= 1
            turns = ["director"] if "persistent" in job else ["ejecucion", "revision"]
            fixes = schedule(job, turns, job["next_task_id"], [task["id"]])
            job["next_task_id"] += len(fixes)
            if job["tasks"]:
                job["tasks"][0]["dependencies"].append(fixes[-1]["id"])
            job["tasks"][:0] = fixes
    finished = now()
    job["steps"].append(dict(turn=turn, finished=finished, task_id=task["id"],
                             attempts=task["attempts"], recoveries=task["recoveries"],
                             dependencies=task["dependencies"], **result))
    if "persistent" in job and turn in WRITERS:
        job["steps"][-1]["edited"] = task["state"] == "publishing"
    job["last_progress"] = finished
    job["queue"] = [item["turn"] for item in job["tasks"]]
    if job["exhausted"]:
        return
    if not job["tasks"]:
        review = next((step for step in reversed(job["steps"])
                       if step["turn"] == "revision" or step["turn"] in WRITERS), None)
        if review and review["turn"] == "revision" and review["verdict"] == "ok":
            job.update(status="completed", error=None)
            if "interventions" in job:
                job["interventions_complete"] = True
        else:
            job.update(status="blocked", error="Falta una revisión satisfactoria.")
            _notice(job, "review", "review")
    elif job.get("plan") and job["queue"][0] in WRITERS:
        job.update(status="paused", awaiting_approval=True)
        _notice(job, "plan", "approval")


def recover_effects(store, job):
    """Reconstruye bloqueos sin ejecutar operaciones ni cambiar autorizaciones."""
    effects = permissions.uncertain_effects(store, job)
    blocked = []
    for task in job["tasks"]:
        operations = {row["operation"] for row in effects
                      if row.get("task_id") == task["id"]
                      or (row.get("task_id") is None and row["turn"] == task["turn"]
                          and row["step"] == len(job["steps"]))}
        if task["state"] == "publishing":
            operations.add("publication")
        if not operations and task.get("reason") != "uncertain":
            continue
        message = ("Publicación interrumpida. Revisa los archivos antes de continuar."
                   if "publication" in operations else
                   task.get("message") if task.get("reason") == "uncertain" else None)
        message = message or "Hay efectos inciertos. Revisa el proyecto y el registro."
        task.update(state="blocked", reason="uncertain", message=message, next_attempt=None)
        if operations:
            task["uncertain_operations"] = sorted(set(task.get("uncertain_operations", ())) | operations)
        for name in task.get("uncertain_operations", ["unknown"]):
            key = task["id"] if name == "publication" else f"{task['id']}:{name}"
            if job["notices"].get(key, {}).get("category") != "uncertain":
                job["notices"][key] = dict(category="uncertain", at=now())
        blocked.append(task)
    unmatched = [row for row in effects if not any(
        row.get("task_id") == task["id"] or (
            row.get("task_id") is None and row["turn"] == task["turn"]
            and row["step"] == len(job["steps"])) for task in job["tasks"])]
    for row in unmatched:
        owner = row.get("task_id") or row["id"]
        _notice(job, f"{owner}:{row['operation']}", "uncertain")
    if blocked or unmatched:
        job.update(status="blocked", active_task=None,
                   error=blocked[0]["message"] if blocked else
                   "Hay un consumo incierto sin turno identificable. Revisa el registro.")
    return bool(blocked or unmatched)


def work(store, job, lock_fd):
    stop = store.stop_marker(job)
    try:
        while job["status"] == "running":
            if recover_effects(store, job):
                store.save(job)
                break
            if stop.exists():
                raise KeyboardInterrupt
            persistence.check(job)
            task = _choose(job)
            if task is None:
                if job["status"] == "running":
                    job.update(status="blocked", error="No hay trabajo ejecutable.")
                store.save(job)
                break
            if isinstance(task, (float, int)):
                store.save(job)
                while time.time() < task:
                    if stop.exists():
                        raise KeyboardInterrupt
                    persistence.check_time(job)
                    time.sleep(min(0.5, max(0, task - time.time())))
                continue
            turn = task["turn"]
            role = turn.split("/")[0]
            if job.get("plan") and role in WRITERS:
                job.update(status="paused", awaiting_approval=True, active_task=None)
                _notice(job, "plan", "approval")
                store.save(job)
                break
            if role in WRITERS:
                outstanding = permissions.pending(store, job)
                if outstanding:
                    permissions.wait(store, job, outstanding[0]["id"])
                    continue
            if task["deadline"] is None:
                task["deadline"] = time.time() + (job["recovery_limit"] + 1) * (job["timeout"] + 300)
            if task["recoveries"] and time.time() >= task["deadline"]:
                task.update(state="blocked", reason="deadline", message="Se agotó el plazo de recuperación.")
                store.save(job)
                continue
            task.update(state="running", attempts=task["attempts"] + 1,
                        next_attempt=None, last_progress=now())
            job["active_task"] = task["id"]
            shared = context(job, turn)
            if "/" in turn:
                shared = job["round_contexts"].setdefault(turn.partition("/")[2], shared)
            store.save(job)
            print(f"[{len(job['steps'])+1}] {label(turn)}", flush=True)
            objective = job["objective"]
            objective += persistence.instructions(job, role)
            for note in job.get("notes", []):
                if note.get("task_id") not in (None, task["id"]):
                    continue
                if note.get("task_id") and note.get("previous_error"):
                    objective += "\nBloqueo anterior: " + note["previous_error"][:5000]
                objective += "\nAclaración del usuario: " + note["note"]
            if task["reason"] == "invalid_response":
                objective += (
                    "\nLa respuesta anterior fue descartada por incumplir el contrato. "
                    "Devuelve exclusivamente un objeto JSON válido conforme al esquema, "
                    "sin campos adicionales, claves duplicadas ni bloques Markdown. "
                    "Comprueba los campos obligatorios y las restricciones de tu rol."
                )
            operations = ()
            if role in WRITERS:
                outcomes = permissions.outcomes(store, job)
                if outcomes:
                    objective += "\nResultados de permisos de este turno: " + json.dumps(outcomes)
                    if any(state == "unknown" for _, state in outcomes):
                        task.update(state="blocked", reason="uncertain",
                                    message="Hay un efecto de resultado incierto. Revisa el registro.")
                        job["active_task"] = None
                        store.save(job)
                        continue
                used = {name for name, state in outcomes if state != "cancelled"}
                catalog = permissions.catalog(store)
                operations = tuple(name for name in catalog if name not in used)
                if operations:
                    objective += (
                        "\nPara solicitar una operación usa verdict=blocked y permission "
                        "con su identificador. En otro caso usa permission=null. "
                        "Nunca la ejecutes directamente. Catálogo: "
                        + json.dumps({k: catalog[k].scope() for k in operations})
                    )
            def before_publish():
                persistence.check_time(job)
                if stop.exists():
                    raise KeyboardInterrupt
                task["state"] = "publishing"
                store.save(job)
                if stop.exists():
                    raise KeyboardInterrupt

            try:
                result = runner.run(
                    store.project, office.prompt(role, objective, shared),
                    write=role in WRITERS, model=job["model"], timeout=persistence.timeout(job),
                    lock_fd=lock_fd, stop=stop, operations=operations,
                    before_publish=before_publish if role in WRITERS else None,
                    protected_state=store.folder.parent if (
                        operations or (store.folder / "wheels").exists()
                        or any(store.folder.glob("venv-*"))
                    ) else None,
                )
                requested = result.pop("permission", None)
                if requested is None:
                    # La validación del rol también forma parte del contrato.
                    advance(job, result)
            except runner.RunnerError as exc:
                persistence.check_time(job)
                if _recover(job, task, exc):
                    store.save(job)
                    continue
                if exc.code in RECOVERABLE:
                    _event(job, task, exc.code, "failed")
                if task["state"] == "publishing":
                    recover_effects(store, job)
                    store.save(job)
                    break
                if "/" in turn:
                    task.update(state="blocked", reason=exc.code, message=str(exc))
                    _notice(job, task["id"], exc.code)
                    job["active_task"] = None
                    store.save(job)
                    continue
                task.update(state="blocked", reason=exc.code, message=str(exc), next_attempt=None)
                store.save(job)
                raise
            if requested is not None:
                if requested not in operations:
                    raise runner.RunnerError("Operación fuera del catálogo del turno.")
                permissions.register(store, job, requested,
                                     expected_scope=catalog[requested].scope())
                continue
            store.save(job)
            print(result["summary"], flush=True)
    except (KeyboardInterrupt, runner.RunnerError, OfficeError) as exc:
        # Leer el último punto atómico: una señal pudo llegar en mitad de advance.
        job = store.latest()
        if recover_effects(store, job):
            store.save(job)
        elif job["status"] == "running":
            interrupted = isinstance(exc, ProcessInterrupted) and not stop.exists()
            if isinstance(exc, persistence.Limit):
                persistence.halt(job, exc.reason)
            elif isinstance(exc, KeyboardInterrupt):
                job.update(
                    status="paused",
                    process_interrupted=interrupted,
                    error="Interrumpida. Puede haber ediciones parciales.",
                )
            else:
                job.update(status="failed", error=str(exc))
                _notice(job, job.get("active_task") or "execution",
                        getattr(exc, "code", "execution"))
            job["active_task"] = None
            store.save(job)
            if isinstance(exc, (KeyboardInterrupt, persistence.Limit)) and not interrupted:
                permissions.cancel(store, job)
    if job["error"]:
        print(job["error"], flush=True)
    if job.get("awaiting_approval"):
        print("Plan listo. Usa ultra resume --approve-plan para permitir la edición.", flush=True)
        return 0
    return {"completed": 0, "paused": 130}.get(job["status"], 1)
