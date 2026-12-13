import argparse
import json
import signal
import subprocess
import sys
from pathlib import Path

from .engine import label, work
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
    ):
        sub = commands.add_parser(command, help=description, description=description)
        sub.add_argument(
            "path",
            **({} if command == "run" else {"nargs": "?", "default": "."}),
            help="Carpeta del proyecto",
        )
        if command == "run":
            sub.add_argument("objective", help="Objetivo y criterios de aceptación")
            sub.add_argument(
                "--quick",
                action="store_true",
                help="Plan, implementación y revisión sin mesa",
            )
            sub.add_argument(
                "--plan",
                action="store_true",
                help="Pausar antes de escribir. Usa resume para aprobar el plan",
            )
            sub.add_argument(
                "--retries",
                type=int,
                choices=range(6),
                default=1,
                help="Correcciones automáticas por ejecución (por defecto 1)",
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
            sub.add_argument("--note", help="Aclaración para los turnos pendientes")
        if command == "status":
            sub.add_argument(
                "--json",
                action="store_true",
                help="Mostrar el registro completo en JSON",
            )
            sub.add_argument(
                "--all", action="store_true", help="Mostrar todos los informes"
            )
    return parser.parse_args()


def status(store, args):
    job = store.inspect(store.get(args.id) if args.id else store.latest())
    if args.json:
        print(json.dumps(job, ensure_ascii=False, indent=2))
        return
    print(f"{job['status']} · {job['id']} · {job['project']}\n{job['objective']}")
    if job.get("awaiting_approval"):
        print("Plan listo. Usa ultra resume para permitir la edición.")
    print(f"{len(job['steps'])} pasos guardados · {job['updated']}")
    if job["queue"]:
        print("Turno pendiente:", label(job["queue"][0]))
    for step in job["steps"] if args.all else job["steps"][-1:]:
        print(f"\n{label(step['turn'])} ({step['verdict']})\n{step['summary']}")
    if job["error"]:
        print(job["error"])


def interrupt(*_):
    raise KeyboardInterrupt


def worker(project, fd):
    signal.signal(signal.SIGTERM, interrupt)
    store = Store(project)
    return work(store, store.latest(), fd)


def launch(store, args, fd):
    if args.command == "resume":
        job = store.get(args.id) if args.id else store.latest()
        if job["status"] == "completed":
            raise OfficeError("Esta tarea ya se completó.")
        if args.timeout:
            job["timeout"] = args.timeout
        if args.model:
            job["model"] = args.model
        if args.note:
            job.setdefault("notes", []).append(
                {"previous_error": job["error"], "note": args.note}
            )
        if job.get("awaiting_approval"):
            job.update(plan=False, awaiting_approval=False)
    else:
        job = store.create(
            args.objective,
            quick=args.quick,
            model=args.model,
            timeout=args.timeout or 900,
            retries=args.retries,
        )
        job["plan"] = args.plan
    job.update(status="running", error=None, remaining_fixes=job["retries"])
    store.stop_marker(job).unlink(missing_ok=True)
    store.save(job)
    if not args.background:
        signal.signal(signal.SIGTERM, interrupt)
        return work(store, job, fd)
    # El hijo conserva el bloqueo hasta salir, aunque se cierre la terminal.
    bootstrap = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from ultra.__main__ import worker; sys.exit(worker(sys.argv[2], int(sys.argv[3])))"
    )
    subprocess.Popen(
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
    print(f"Tarea {job['id']} en segundo plano · {store.project}")
    return 0


def main():
    args = parse()
    try:
        store = Store(args.path)
        if args.command == "history":
            for job in store.history():
                job = store.inspect(job)
                print(
                    job["id"],
                    job["created"],
                    job["status"],
                    job["objective"],
                )
        elif args.command == "status":
            status(store, args)
        elif args.command == "stop":
            job = store.latest()
            if not store.busy() or job["status"] != "running":
                raise OfficeError("No hay una tarea en ejecución.")
            store.stop_marker(job).touch(mode=0o600)
            print("Pausa solicitada. Consulta el estado con ultra status.")
        else:
            with store.lock() as fd:
                return launch(store, args, fd)
        return 0
    except (OfficeError, OSError, ValueError) as exc:
        print(f"ultra: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
