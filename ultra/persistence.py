"""Presupuesto de un encargo. El tiempo de pared incluye pausas y reinicios."""

import time

from .store import OfficeError, now

MINUTES = 120
MAX_TURNS = 18
RESTARTS = 2
MESSAGES = {
    "time_limit": "Terminó el plazo del encargo.",
    "turn_limit": "No quedan suficientes turnos para completar y revisar el trabajo.",
    "stalled": "Dos revisiones seguidas pidieron cambios sin avance comprobable.",
    "restarts": "Se alcanzó el límite de recuperaciones automáticas. Revisa el encargo.",
}


class Limit(OfficeError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(MESSAGES[reason])


def validate_limits(minutes, max_turns):
    if type(minutes) is not int or not 1 <= minutes <= 1440:
        raise OfficeError("El plazo debe estar entre 1 y 1440 minutos.")
    if type(max_turns) is not int or not 3 <= max_turns <= 60:
        raise OfficeError("Elige entre 3 y 60 turnos de Codex.")


def create(minutes, max_turns):
    validate_limits(minutes, max_turns)
    started = time.time()
    return dict(minutes=minutes, max_turns=max_turns, started=started,
                deadline=started + 60 * minutes, restarts=0, launches=0,
                stalls=0, reason=None)


def validate(job):
    p = job["persistent"]
    validate_limits(p["minutes"], p["max_turns"])
    if (job["quick"] is not False
            or type(p["started"]) not in (float, int)
            or type(p["deadline"]) not in (float, int)
            or not 0 <= p["started"] < p["deadline"] < 253402300800
            or p["deadline"] != p["started"] + 60 * p["minutes"]
            or type(p["restarts"]) is not int or not 0 <= p["restarts"] <= RESTARTS
            or type(p["launches"]) is not int or p["launches"] < p["restarts"]
            or type(p["stalls"]) is not int or not 0 <= p["stalls"] <= 2
            or (p["reason"] is not None and p["reason"] not in MESSAGES)
            or any(type(s["attempts"]) is not int or s["attempts"] < 1 for s in job["steps"])
            or used(job) > p["max_turns"]):
        raise OfficeError("Registro de modo persistente incompatible.")


def used(job):
    # También cuentan las llamadas fallidas, interrumpidas y las que piden permiso.
    return sum(item["attempts"] for group in ("steps", "tasks") for item in job[group])


def slots(job):
    return job["persistent"]["max_turns"] - used(job)


def time_left(job):
    p = job["persistent"]
    current = time.time()
    return p["deadline"] - current if current >= p["started"] else 0


def check_time(job):
    if "persistent" in job and time_left(job) <= 0:
        raise Limit("time_limit")


def timeout(job):
    if "persistent" not in job:
        return job["timeout"]
    remaining = time_left(job)
    if remaining <= 0:
        raise Limit("time_limit")
    return min(job["timeout"], remaining)


def limit(job):
    """Cada director reserva implementación y revisión, incluso al reintentar."""
    p = job.get("persistent")
    if not p or job["status"] == "completed":
        return None
    if p["reason"]:
        return p["reason"]
    if time_left(job) <= 0:
        return "time_limit"
    needed = 3 if job["queue"][:1] == ["director"] else max(1, len(job["queue"]))
    if slots(job) < needed:
        return "turn_limit"
    return None


def check(job):
    reason = limit(job)
    if reason:
        raise Limit(reason)


def halt(job, reason):
    job["persistent"]["reason"] = reason
    job.update(status="blocked", active_task=None, exhausted=True, error=MESSAGES[reason])
    if job["tasks"]:
        job["tasks"][0].update(state="blocked", reason=reason, next_attempt=None,
                                message=MESSAGES[reason])
    job["notices"].setdefault("persistent", dict(category=reason, at=now()))


def stalled(job, review):
    p = job["persistent"]
    changed = False
    for step in reversed(job["steps"]):
        if step["turn"] == "revision":
            if step["summary"].strip() == review.strip():
                return True
            break
        changed |= step.get("edited", False)
    p["stalls"] = 0 if changed else p["stalls"] + 1
    return p["stalls"] >= 2


def instructions(job, role):
    if "persistent" not in job:
        return ""
    remaining = slots(job)
    text = (
        "\nModo persistente. Trabaja solo en el objetivo inicial y sus aclaraciones. "
        "Comprueba el estado actual y aprovecha el trabajo ya realizado. "
        "Si falta una decisión del usuario, devuelve verdict=blocked. "
    )
    if role == "director":
        text += (
            "En este modo se pasa directamente de tu plan a los especialistas, "
            "implementación y revisión. Define criterios verificables. "
            "Si hubo reparos, analiza por qué falló el enfoque anterior y plantea "
            "una alternativa concreta. En specialists elige solo los imprescindibles, "
            f"como máximo {min(3, max(0, remaining - 2))}. "
        )
    elif role == "revision":
        text += (
            "Si se cumplió el objetivo, termina con verdict=ok y resume la entrega "
            "y las pruebas. No exijas mejoras ajenas al encargo. Para cambios "
            "pendientes identifica qué criterio falla y aporta evidencia reproducible."
        )
    return text
