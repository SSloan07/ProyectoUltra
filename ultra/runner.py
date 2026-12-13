"""Una invocación aislada de Codex CLI por intervención en la oficina."""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time


class RunnerError(RuntimeError):
    """La intervención no produjo una respuesta que el motor pueda utilizar."""


_VERDICTS = ("ok", "changes", "blocked")
_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "specialists": {"type": "array", "items": {"type": "string"}},
        "verdict": {"type": "string", "enum": _VERDICTS},
    },
    "required": ["summary", "specialists", "verdict"],
}


def _read_result(path: Path) -> dict:
    if not path.is_file():
        raise RunnerError("Codex terminó sin entregar su respuesta.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, RecursionError) as exc:
        raise RunnerError("Codex devolvió una respuesta JSON ilegible.") from exc
    if not (
        isinstance(data, dict)
        and data.keys() == _SCHEMA["properties"].keys()
        and isinstance(data["summary"], str)
        and data["summary"].strip()
        and isinstance(data["specialists"], list)
        and all(isinstance(s, str) and s.strip() for s in data["specialists"])
        and data["verdict"] in _VERDICTS
    ):
        raise RunnerError("La respuesta de Codex incumple el contrato de la oficina.")
    return data


def _environment(project: Path) -> dict[str, str]:
    # Conservar la ubicación de las credenciales, sin reutilizar una sesión
    # del coordinador ni redirigir órdenes de Git a su propio repositorio.
    env = {
        k: v
        for k, v in os.environ.items()
        if k == "CODEX_HOME" or not k.startswith(("GIT_", "CODEX_", "ULTRA_"))
    }
    env.pop("OLDPWD", None)
    env["PWD"] = str(project)
    env["PATH"] = os.pathsep.join(
        part for part in os.get_exec_path() if os.path.isabs(part)
    )
    return env


def _diagnostic(code: int, tail: bytes) -> str:
    # El registro también contiene órdenes y fragmentos de archivos privados.
    # No copiarlo a los informes ni al terminal.
    text = tail.decode(errors="replace").lower()
    for markers, advice in (
        (
            ("unauthorized", "not logged in", "codex login", "authentication failed"),
            "Comprueba la sesión con `codex login status`.",
        ),
        (
            ("usage limit", "rate limit", "quota", "too many requests"),
            "Se alcanzó el límite de uso. Reintenta más tarde.",
        ),
        (
            ("model is not supported", "model not found", "unsupported model"),
            "Elige un modelo disponible para tu cuenta.",
        ),
        (
            ("unexpected argument", "unrecognized option"),
            "Comprueba que tu versión de Codex CLI admite las opciones de Ultra.",
        ),
        (
            ("connection", "network", "error sending request", "stream disconnected"),
            "Comprueba la conexión al servicio de Codex.",
        ),
        (
            ("permission denied", "read-only file system"),
            "Revisa los permisos de la carpeta y de Codex.",
        ),
    ):
        if any(marker in text for marker in markers):
            return f"Codex terminó con código {code}. {advice}"
    return f"Codex terminó con código {code}. Comprueba `codex exec` en el proyecto."


def _stop(process: subprocess.Popen) -> None:
    # También pueden existir pruebas o compiladores en el grupo de Codex.
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=2)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        pass
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def _wait(process: subprocess.Popen, timeout: int, stop: Path | None) -> None:
    deadline = time.monotonic() + timeout
    while True:
        if stop is not None and stop.exists():
            raise KeyboardInterrupt
        remaining = deadline - time.monotonic()
        try:
            process.wait(timeout=min(0.5, remaining) if stop else remaining)
            return
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                raise


def run(
    project: Path,
    prompt: str,
    *,
    write: bool,
    model: str | None,
    timeout: int,
    lock_fd: int | None = None,
    stop: Path | None = None,
) -> dict:
    """Ejecuta una intervención y propaga las interrupciones al coordinador."""
    try:
        if stop is not None and stop.exists():
            raise KeyboardInterrupt
        project = project.resolve()
        if not project.is_dir():
            raise RunnerError(f"No existe el directorio del proyecto: {project}")
        env = _environment(project)
        executable = shutil.which("codex", path=env["PATH"])
        if not executable:
            raise RunnerError("No se encontró Codex CLI. Instala `codex` en el PATH.")
        with (
            tempfile.TemporaryDirectory(prefix="ultra-") as directory,
            tempfile.TemporaryFile() as request,
        ):
            # Codex puede tardar en abrir stdin. El sondeo de pausa debe seguir
            # funcionando aunque el encargo supere la capacidad de una tubería.
            request.write(prompt.encode("utf-8"))
            request.seek(0)
            schema = Path(directory) / "schema.json"
            result = Path(directory) / "result.json"
            schema.write_text(json.dumps(_SCHEMA), encoding="utf-8")
            argv = [
                executable,
                "exec",
                "--ephemeral",
                "--ignore-user-config",
                "--skip-git-repo-check",
                "--color",
                "never",
                "--json",
                "--sandbox",
                "workspace-write" if write else "read-only",
                "--cd",
                str(project),
                "--output-schema",
                str(schema),
                "-o",
                str(result),
            ]
            if model:
                argv.append(f"--model={model}")
            argv.append("-")
            with (
                tempfile.TemporaryFile() as log,
                subprocess.Popen(
                    argv,
                    cwd=project,
                    env=env,
                    stdin=request,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                    pass_fds=() if lock_fd is None else (lock_fd,),
                ) as process,
            ):
                try:
                    _wait(process, timeout, stop)
                except subprocess.TimeoutExpired as exc:
                    _stop(process)
                    raise RunnerError(
                        f"Codex excedió el límite de {timeout} s."
                    ) from exc
                except BaseException:
                    _stop(process)
                    raise
                if process.returncode:
                    log.seek(max(0, log.tell() - 8192))
                    raise RunnerError(_diagnostic(process.returncode, log.read()))
            return _read_result(result)
    except OSError as exc:
        raise RunnerError(f"No se pudo ejecutar Codex: {exc}") from exc
