"""Turnos secuenciales, con el mismo contexto para todos los jefes de cada ronda."""

import json

from . import office, runner
from .store import now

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


def label(turn):
    role, _, number = turn.partition("/")
    return LABELS.get(role, role) + (f" · ronda {number}" if number else "")


def agenda(chosen):
    if len(chosen) > 3 or len(set(chosen)) != len(chosen) or set(chosen) - SPECIALISTS:
        raise runner.RunnerError(
            "El director devolvió una selección de especialistas inválida."
        )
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
        if note["previous_error"]:
            reports.append(("Bloqueo anterior", note["previous_error"][:5000]))
            reports.append(("Respuesta del usuario", note["note"]))
    return phase + json.dumps(reports, ensure_ascii=False)


def advance(job, result):
    turn, *remaining = job["queue"]
    verdict = result["verdict"]
    if verdict == "blocked":
        job.update(status="blocked", error=result["summary"])
        return
    if verdict == "changes" and turn != "revision":
        raise runner.RunnerError("Solo el revisor puede solicitar una corrección.")
    if turn == "director":
        remaining = agenda(result["specialists"])
    if verdict == "changes":
        remaining[:0] = ["ejecucion", "revision"]
        if job["remaining_fixes"] == 0:
            job.update(
                status="blocked",
                error="Se agotaron las correcciones automáticas. Revisa el informe.",
            )
        else:
            job["remaining_fixes"] -= 1
    job["steps"].append({"turn": turn, "finished": now(), **result})
    job["queue"] = remaining
    if not remaining:
        job["status"] = "completed"
    elif job.get("plan") and remaining[0] in WRITERS:
        job.update(status="paused", awaiting_approval=True)


def work(store, job, lock_fd):
    stop = store.stop_marker(job)
    try:
        while job["status"] == "running":
            if stop.exists():
                raise KeyboardInterrupt
            turn = job["queue"][0]
            role = turn.split("/")[0]
            print(f"[{len(job['steps'])+1}] {label(turn)}", flush=True)
            objective = job["objective"]
            for note in job.get("notes", []):
                objective += "\nAclaración del usuario: " + note["note"]
            result = runner.run(
                store.project,
                office.prompt(role, objective, context(job, turn)),
                write=role in WRITERS,
                model=job["model"],
                timeout=job["timeout"],
                lock_fd=lock_fd,
                stop=stop,
            )
            advance(job, result)
            store.save(job)
            print(result["summary"], flush=True)
    except (KeyboardInterrupt, runner.RunnerError) as exc:
        # Leer el último punto atómico: una señal pudo llegar en mitad de advance.
        job = store.latest()
        if job["status"] == "running":
            if isinstance(exc, KeyboardInterrupt):
                job.update(
                    status="paused",
                    error="Interrumpida. Puede haber ediciones parciales.",
                )
            else:
                job.update(status="failed", error=str(exc))
            store.save(job)
    if job["error"]:
        print(job["error"], flush=True)
    if job.get("awaiting_approval"):
        print("Plan listo. Usa ultra resume para permitir la edición.", flush=True)
        return 0
    return {"completed": 0, "paused": 130}.get(job["status"], 1)
