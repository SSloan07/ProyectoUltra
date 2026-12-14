"""Presentación de las instantáneas de la oficina, sin dependencia de Tk."""

from datetime import datetime, timezone
from math import cos, pi, sin

from . import persistence
from .engine import label
from .office import HEADS, IMPLEMENTATION, SPECIALISTS

WOOD, GREEN, BRASS, PAPER, INK = "#38241e", "#123e36", "#edc77d", "#fff4da", "#192d29"
DEPARTMENTS = {key: name.removeprefix("Jefe de ").capitalize() for key, name in HEADS.items()}
OWNERS = {member: head for head, team in SPECIALISTS.items() for member in team}
PHASE_HEADS = dict(ejecucion=IMPLEMENTATION, revision="pruebas", cierre="mantenimiento")
OWNERS.update(PHASE_HEADS)
STATES = dict(running="En curso", paused="En pausa", blocked="Bloqueada",
              failed="Fallida", completed="Finalizada")


def active(job):
    if job and job["status"] == "running" and job["queue"]:
        return job.get("effective_turn", job["queue"][0])


def state(job):
    if not job:
        return "Sin tarea"
    if job.get("awaiting_approval"):
        return "Aprobación pendiente"
    if job.get("pause_requested"):
        return "Pausa solicitada"
    return STATES[job["status"]]


def action(job):
    if not job or job.get("pause_requested") or job.get("unsafe_resume"):
        return None
    if job.get("awaiting_approval"):
        return "approve"
    if job["status"] == "running":
        return "pause"
    if job.get("exhausted") or any(
        task["state"] == "publishing" or task.get("reason") in ("uncertain", "ambiguous")
        for task in job.get("tasks", [])
    ):
        return None
    if job.get("selection_required") and job.get("resume_tasks"):
        return "resume"
    if job["status"] == "blocked" and "resume_task" in job and not job["resume_task"]:
        return None
    if job["status"] in ("paused", "blocked", "failed"):
        return "resume"


def progress(job):
    if not job:
        return "Selecciona una carpeta y asigna un objetivo."
    queue = job["queue"]
    details = [state(job), f'{len(job["steps"])} confirmados', f'{len(queue)} pendientes']
    if "persistent" in job:
        p = job["persistent"]
        until = datetime.fromtimestamp(p["deadline"]).astimezone().strftime("%d/%m %H:%M %Z")
        details.append(f'Persistente · {persistence.used(job)}/{p["max_turns"]} turnos · hasta {until}')
        if job["status"] == "paused" and persistence.limit(job):
            details.append(persistence.MESSAGES[persistence.limit(job)])
    turn = active(job)
    if turn:
        details.append("Trabaja " + label(turn))
    elif job.get("next_recovery") is not None:
        when = datetime.fromtimestamp(job["next_recovery"], timezone.utc)
        details.append("Recuperación · " + when.strftime("%Y-%m-%d %H:%M:%S UTC"))
    elif queue:
        details.append("Pendiente · " + label(queue[0]))
    if job.get("notices"):
        details.append(f'{len(job["notices"])} avisos')
    return "   /   ".join(details)


def notices(job):
    return [f'Aviso · {key} · {item.get("category", "—")} · {item.get("at", "—")}'
            for key, item in job.get("notices", {}).items()]


def agenda(job):
    rows = [progress(job)]
    if job:
        rows.extend(notices(job))
        if job.get("selection_required"):
            rows.append("Selecciona un turno bloqueado para reanudar.")
    turn = active(job)
    owner = None
    if turn:
        role = turn.split("/")[0]
        owner = OWNERS.get(role, role)
    rows.extend(("En turno · " if key == owner else "") + name
                for key, name in DEPARTMENTS.items())
    if job and job.get("tasks"):
        states = dict(ready="Pendiente", waiting="En espera", blocked="Bloqueada",
                      running="En curso", publishing="Publicando")
        for task in job["tasks"]:
            state_text = states[task["state"]]
            if task["state"] == "running" and task["id"] != job.get("active_task"):
                state_text = "Interrumpida"
            row = (f'{state_text} · {label(task["turn"])} · {task["id"]}\n'
                   f'Intentos {task["attempts"]} · Recuperaciones '
                   f'{task["recoveries"]}/{job["recovery_limit"]}')
            if task["dependencies"]:
                row += "\nDepende de " + ", ".join(task["dependencies"])
            if task.get("reason"):
                row += "\nMotivo · " + task["reason"]
            if task.get("message"):
                row += "\n" + task["message"]
            if task["id"] == job.get("resume_task"):
                row += "\nTurno seleccionado para reanudar"
            elif task["id"] in job.get("resume_tasks", []):
                row += "\nDisponible para reanudar"
            if task["id"] in job.get("note_required", []):
                row += "\nNecesita una aclaración"
            if task.get("uncertain_operations"):
                row += "\nResultado incierto · " + ", ".join(task["uncertain_operations"])
            if task.get("next_attempt") is not None:
                when = datetime.fromtimestamp(task["next_attempt"], timezone.utc)
                row += "\nPróximo intento · " + when.strftime("%Y-%m-%d %H:%M:%S UTC")
            rows.append(row)
    elif job:
        rows.extend(("En curso · " if i == 0 and turn else "Pendiente · ") + label(item)
                    for i, item in enumerate(job["queue"]))
    return "\n\n".join(rows)


def journal(job, query):
    if not job:
        return "Aquí aparecerán los informes al terminar cada turno."
    entries = [("Modo rápido" if job["quick"] else "Mesa completa") + "\n" + job["objective"]]
    if job.get("error"):
        entries.append(state(job) + "\n" + job["error"])
    reports = []
    for number, step in enumerate(job["steps"], 1):
        title = f'{number}. {label(step["turn"])}'
        if step["verdict"] == "changes":
            title += " · Corrección solicitada"
        report = title + "\n" + step["summary"]
        if step.get("task_id"):
            report += f'\nTurno {step["task_id"]} · {step["verdict"]}'
        if job.get("awaiting_approval") and step["turn"] in ("rapido", "acuerdo"):
            entries.insert(0, report)
        elif query.strip().casefold() in report.casefold():
            reports.append(report)
    if not reports and not job.get("awaiting_approval"):
        reports.append("Sin coincidencias." if query.strip() else "Sin informes confirmados.")
    return "\n\n".join(entries + reports)


def draw_table(canvas, job):
    canvas.delete("all")
    x, y = canvas.winfo_width() / 2, canvas.winfo_height() / 2
    radius = min(x - 60, y - 40)
    if radius < 72:
        canvas.create_text(x, y, text="Amplía la ventana o usa Lista", fill=PAPER, width=160)
        return

    def disk(cx, cy, r, color, edge=BRASS):
        canvas.create_oval(cx-r, cy-r, cx+r, cy+r, fill=color, outline=edge, width=2)

    for scale, color in ((1.05, WOOD), (0.93, GREEN), (0.68, GREEN)):
        disk(x, y, radius * scale, color)
    for index in range(24):
        angle = index * pi / 12
        disk(x + .99 * radius * cos(angle), y + .99 * radius * sin(angle), 1.5, BRASS)
    turn = active(job)
    role = turn.split("/")[0] if turn else None
    owner = OWNERS.get(role, role)
    for index, key in enumerate(HEADS):
        angle = index * pi / 3 - pi / 2
        cx, cy = x + radius * cos(angle), y + radius * sin(angle)
        selected = key == owner
        bg, fg = (BRASS, INK) if selected else (WOOD, PAPER)
        tag = "seat_" + key
        canvas.create_rectangle(cx-58, cy-23, cx+58, cy+23, fill=bg, outline=BRASS, tags=tag)
        canvas.create_text(cx, cy, text=DEPARTMENTS[key], width=114, justify="center",
                           font=("DejaVu Sans", -12, "bold" if selected else "normal"),
                           fill=fg, tags=tag)
    caption = label(turn) if turn else state(job)
    if radius < 155 and owner in HEADS and "/" in turn:
        caption = "Ronda " + turn.split("/")[1]
    if job and job["quick"]:
        caption = "Sin mesa\n" + caption
    canvas.create_text(x, y, text=caption, width=radius, fill=PAPER, justify="center",
                       font=("DejaVu Serif", -13 if radius < 155 else -15, "bold"))
