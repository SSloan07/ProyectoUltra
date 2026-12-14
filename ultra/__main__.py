import argparse
import json
import sys

from . import service, views
from .engine import label
from .store import OfficeError, Store


def positive(text):
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("Usa un entero positivo.")
    return n


def parse():
    parser = argparse.ArgumentParser(
        prog="ultra", description="Oficina de agentes para proyectos locales"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for command, description in (
        ("run", "Conectar una carpeta y empezar una tarea"),
        ("status", "Consultar la última tarea"),
        ("stop", "Pausar la tarea en curso"),
        ("resume", "Reintentar desde el último paso guardado"),
        ("history", "Listar tareas anteriores"),
        ("oficina", "Abrir el tablero local con recorrido 3D y conversación opcional"),
        ("notion-preview", "Mostrar la oficina pública local en JSON, sin conexión"),
        ("notion-watch", "Sincronizar periódicamente la oficina autorizada por el coordinador"),
    ):
        sub = commands.add_parser(command, help=description, description=description)
        sub.add_argument(
            "path",
            **({} if command == "run" else {"nargs": "?", "default": "."}),
            help="Carpeta del proyecto",
        )
        if command == "oficina":
            sub.add_argument(
                "--sin-codex", action="store_true",
                help="Solo consultas locales. Desactivar Codex, encargos y recuperación automática",
            )
            sub.add_argument(
                "--port", type=int, default=8765,
                help="Puerto local (8765 por defecto, 0 para elegir uno libre)",
            )
        if command == 'notion-watch':
            sub.add_argument('--destination', required=True, help='UUID de la fuente de datos autorizada')
            sub.add_argument('--interval', type=positive, default=60, help='Segundos entre ciclos')
        if command == "run":
            sub.add_argument("objective", help="Objetivo y criterios de aceptación")
            modes = sub.add_mutually_exclusive_group()
            modes.add_argument(
                "--quick",
                action="store_true",
                help="Plan, implementación y revisión sin mesa",
            )
            modes.add_argument("--persistent", "--persistente", action="store_true",
                               help="Volver a planificar tras cada revisión pendiente")
            sub.add_argument("--minutes", type=positive,
                             help="Plazo total del modo persistente en minutos (1 a 1440, por defecto 120)")
            sub.add_argument("--max-turns", type=positive,
                             help="Llamadas máximas a Codex en modo persistente (3 a 60, por defecto 18)")
            sub.add_argument(
                "--plan",
                action="store_true",
                help="Pausar antes de escribir. Usa resume --approve-plan para aprobar el plan",
            )
            sub.add_argument(
                "--retries",
                type=int,
                choices=range(6),
                help="Correcciones automáticas (por defecto 1, o 5 en modo persistente)",
            )
        if command in ("run", "resume"):
            sub.add_argument(
                "-b",
                "--background",
                action="store_true",
                help="Trabajar en segundo plano",
            )
            sub.add_argument("--model", help="Modelo de Codex")
            sub.add_argument(
                "--timeout",
                type=positive,
                help="Segundos por intervención (por defecto 900)",
            )
        if command in ("status", "resume"):
            sub.add_argument("--id", type=positive, help="Elegir una tarea de history")
        if command == "resume":
            sub.add_argument("--approve-plan", action="store_true",
                             help="Aprobar explícitamente el plan pendiente y permitir la edición")
            sub.add_argument("--note", help="Aclaración para el turno seleccionado")
            sub.add_argument("--task", help="Identificador del turno bloqueado mostrado por status --all")
        if command == "status":
            sub.add_argument(
                "--json",
                action="store_true",
                help="Mostrar el registro completo en JSON",
            )
            sub.add_argument(
                "--all", action="store_true", help="Mostrar todos los informes"
            )
    permissions = commands.add_parser("permissions", help="Revisar permisos de un uso")
    actions = permissions.add_subparsers(dest="action", required=True)
    for action, help_text in (("list", "Listar solicitudes"), ("show", "Ver alcance"),
                              ("approve", "Aprobar una vez"), ("reject", "Rechazar")):
        sub = actions.add_parser(action, help=help_text)
        if action != "list":
            sub.add_argument("permission_id", metavar="ID")
        sub.add_argument("path", nargs="?", default=".", help="Carpeta del proyecto")
    return parser.parse_args()


def permissions_command(args):
    if args.action == "list":
        rows = service.list_permissions(args.path)
        print("Pendientes:", sum(row["status"] == "pending" for row in rows))
        for row in rows:
            print(row["id"], row["job_id"], row.get("task_id") or "—",
                  row["agent"], row["operation"],
                  row["status"], row["result"] or "")
        return
    if args.action == "show":
        row = service.get_permission(args.path, args.permission_id)
    else:
        row = service.decide_permission(args.path, args.permission_id, args.action == "approve")
    print(json.dumps(row, indent=2))


def status(args):
    job = service.inspect(args.path, args.id)
    if args.json:
        print(json.dumps(job, ensure_ascii=False, indent=2))
        return
    print(f"{job['status']} · {job['id']} · {job['project']}\n{job['objective']}")
    if job.get("awaiting_approval"):
        print("Plan listo. Usa ultra resume --approve-plan para permitir la edición.")
    print(f"{len(job['steps'])} pasos guardados · {job['updated']}")
    print(views.progress(job))
    print(f'Correcciones disponibles: {job["remaining_fixes"]}/{job["retries"]}')
    if args.all and job.get("tasks"):
        print(views.agenda(job))
    else:
        for notice in views.notices(job):
            print(notice)
    if job.get("selection_required"):
        print("Usa resume --task ID_DEL_TURNO. Opciones:", *job["resume_tasks"])
    if job.get("note_required"):
        print("Requieren --note:", *job["note_required"])
    for step in job["steps"] if args.all else job["steps"][-1:]:
        print(f"\n{label(step['turn'])} · {step['task_id']} ({step['verdict']})\n{step['summary']}")
    if job["error"]:
        print(job["error"])


def launch(args):
    options = dict(timeout=args.timeout, model=args.model, background=args.background)
    if args.command == "resume":
        result = service.resume(args.path, args.id, approve=args.approve_plan,
                                note=args.note, task_id=args.task, **options)
    else:
        result = service.start(
            args.path, args.objective, quick=args.quick, plan=args.plan,
            retries=args.retries, persistent=args.persistent, minutes=args.minutes,
            max_turns=args.max_turns, **options,
        )
    if not args.background:
        return result
    print(f"Tarea {result['id']} en segundo plano · {result['project']}")
    return 0


def main():
    args = parse()
    try:
        if args.command == "oficina":
            from .browser import serve

            return serve(args.path, args.port, chat=not args.sin_codex)
        if args.command == 'notion-preview':
            from .notion_preview import preview
            print(json.dumps(preview(args.path), ensure_ascii=False, indent=2))
        elif args.command == 'notion-watch':
            from threading import Event
            from .notion_sync import run_worker
            stop = Event()
            try:
                result = run_worker(args.path, args.destination, stop, args.interval)
            except KeyboardInterrupt:
                stop.set()
                return 130
            if result != 'stopped':
                print('Sincronización suspendida · ' + result, file=sys.stderr)
                return 1
        elif args.command == "permissions":
            permissions_command(args)
        elif args.command == "history":
            for job in service.history(args.path):
                print(
                    job["id"],
                    job["created"],
                    job["status"],
                    job["objective"],
                )
        elif args.command == "status":
            status(args)
        elif args.command == "stop":
            service.pause(args.path, Store(args.path).latest()["id"])
            print("Pausa solicitada. Consulta el estado con ultra status.")
        else:
            return launch(args)
        return 0
    except (OfficeError, OSError, ValueError) as exc:
        print(f"ultra: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
