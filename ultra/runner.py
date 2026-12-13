"""Una invocación aislada de Codex CLI por intervención en la oficina."""

import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

from .isolation import SANDBOX_OPTIONS


class RunnerError(RuntimeError):
    """La intervención no produjo una respuesta que el motor pueda utilizar."""

    def __init__(self, message, *, code="permanent"):
        super().__init__(message)
        self.code = code


class InvalidResponse(RunnerError):
    """Respuesta descartada antes de publicar cambios o solicitar operaciones."""

    def __init__(self, message):
        super().__init__(message, code="invalid_response")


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


def _schema(operations, write=False):
    fields = dict(_SCHEMA["properties"])
    if operations:
        fields["permission"] = {"type": ["string", "null"], "enum": [*operations, None]}
    if write:
        keys = ["path", "before", "after"]
        fields["edits"] = {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {key: {"type": "string"} for key in keys}, "required": keys,
        }}
    return {**_SCHEMA, "properties": fields, "required": list(fields)}


def _apply_edits(project, edits, before_publish=None):
    # Los comandos nunca reciben escritura. Solo se publican cambios de texto
    # con contexto exacto, en directorios existentes y fuera de entornos.
    extensions = {".py", ".md", ".txt", ".rst", ".toml", ".json", ".yaml", ".yml",
                  ".css", ".html", ".js", ".jsx", ".ts", ".tsx", ".rs", ".go",
                  ".c", ".h", ".cpp", ".java", ".sql", ".php", ".vue", ".sh"}
    excluded = {"venv", "site-packages", "dist-packages", "node_modules",
                "vendor", "__pypackages__", "wheels"}
    invalid = "Edición fuera de alcance o contexto desactualizado."
    if not isinstance(edits, list) or len(edits) > 100:
        raise InvalidResponse("La lista de ediciones es inválida o supera el límite.")
    pending = {}
    for edit in edits:
        if (not isinstance(edit, dict) or edit.keys() != {"path", "before", "after"}
                or any(not isinstance(v, str) or "\0" in v for v in edit.values())):
            raise InvalidResponse("Cada edición requiere path, before y after de texto.")
        path = Path(edit["path"])
        if (path.is_absolute() or path.suffix.lower() not in extensions
                or any(part.startswith(".") or part.lower() in excluded
                       or part.lower().endswith((".dist-info", ".egg-info"))
                       for part in path.parts)):
            raise RunnerError(invalid)
        dest = project / path
        if (not dest.parent.is_dir()
                or any((project / part).is_symlink() for part in (path, *path.parents))
                or any((parent / "pyvenv.cfg").exists()
                       for parent in (dest.parent, *dest.parent.parents)
                       if parent.is_relative_to(project))):
            raise RunnerError(invalid)
        before, after = edit["before"], edit["after"]
        if dest not in pending:
            if dest.exists():
                info = dest.lstat()
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or info.st_size > 4 * 1024 * 1024):
                    raise RunnerError(invalid)
                original = dest.read_bytes()
                original.decode("utf-8")
                pending[dest] = (original, info.st_mode & 0o777)
            else:
                pending[dest] = (None, None)
        data, mode = pending[dest]
        if data is None and not before:
            data = after.encode()
        elif data is not None and before and data.count(before.encode()) == 1:
            data = data.replace(before.encode(), after.encode())
        else:
            raise RunnerError(invalid)
        if b"\0" in data or len(data) > 4 * 1024 * 1024:
            raise RunnerError(invalid)
        pending[dest] = (data, mode)
    # Ningún error de validación puede dejar una publicación incierta.
    if pending and before_publish is not None:
        before_publish()
    for dest, (data, mode) in pending.items():
        if mode is None:
            with dest.open("xb") as stream:
                stream.write(data)
        else:
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as stream:
                try:
                    stream.write(data)
                    stream.flush()
                    os.fchmod(stream.fileno(), mode)
                    os.replace(stream.name, dest)
                finally:
                    Path(stream.name).unlink(missing_ok=True)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Clave JSON duplicada.")
        result[key] = value
    return result


def _read_result(path: Path, operations=(), write=False) -> dict:
    if not path.is_file():
        raise InvalidResponse("Codex terminó sin entregar su respuesta.")
    try:
        data = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object
        )
        # Los escapes JSON pueden introducir sustitutos Unicode aislados.
        # Comprobar la respuesta completa antes de publicar cualquier edición.
        json.dumps(data, ensure_ascii=False).encode("utf-8")
    except UnicodeError as exc:
        raise InvalidResponse("Se requiere texto UTF-8.") from exc
    except (ValueError, RecursionError) as exc:
        raise InvalidResponse("Codex devolvió una respuesta JSON ilegible.") from exc
    if not (
        isinstance(data, dict)
        and data.keys() == _schema(operations, write)["properties"].keys()
        and (data.get("permission") is None or (
            data["permission"] in operations and data["verdict"] == "blocked"
            and data["specialists"] == []
        ))
        and (not write or (isinstance(data["edits"], list) and (
            not data["edits"] or (data["verdict"] == "ok" and data["specialists"] == [])
        )))
        and isinstance(data["summary"], str)
        and data["summary"].strip()
        and isinstance(data["specialists"], list)
        and all(isinstance(s, str) and s.strip() for s in data["specialists"])
        and data["verdict"] in _VERDICTS
    ):
        raise InvalidResponse("La respuesta de Codex incumple el contrato de la oficina.")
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


def _failure_code(tail: bytes) -> str:
    text = tail.decode(errors="replace").lower()
    if any(marker in text for marker in (
        "unauthorized", "authentication failed", "not logged in", "codex login",
        "permission denied", "read-only file system", "sandbox", "quota",
        "usage limit", "unsupported model", "model not found", "unrecognized option",
        "unexpected argument", "app-server socket", "codex_home debe estar separado",
    )):
        return "permanent"
    if any(marker in text for marker in ("rate limit", "too many requests")):
        return "rate_limit"
    if any(marker in text for marker in (
        "connection reset", "connection timed out", "stream disconnected",
        "temporary failure in name resolution", "error sending request",
    )):
        return "network"
    return "permanent"


def _diagnostic(code: int, tail: bytes) -> str:
    # El registro también contiene órdenes y fragmentos de archivos privados.
    # No copiarlo a los informes ni al terminal.
    text = tail.decode(errors="replace").lower()
    for markers, advice in (
        (
            ("app-server socket directory", "isolate app-server sockets"),
            "Codex no puede aislar el socket del servidor. Inicia Ultra desde "
            "una terminal del sistema fuera del sandbox de Codex y reanuda la tarea.",
        ),
        (
            ("fallo de comprobación de codex sandbox",),
            "Falló la prueba local de codex sandbox. Comprueba la compatibilidad "
            "de Codex y bubblewrap antes de reanudar.",
        ),
        (
            ("estado dentro de una ruta", "el temporal debe estar fuera",
             "codex_home debe estar separado"),
            "Comprueba la separación entre proyecto, estado, TMPDIR y CODEX_HOME.",
        ),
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
    operations: tuple[str, ...] = (),
    protected_state: Path | None = None,
    before_publish=None,
    conversation: bool = False,
) -> dict:
    """Ejecuta una intervención y propaga las interrupciones al coordinador."""
    try:
        if conversation and (write or operations):
            raise RunnerError("El diálogo no admite ediciones ni operaciones.")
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
            schema.write_text(json.dumps(_schema(operations, write)), encoding="utf-8")
            argv = [
                executable,
                "exec",
                "--ephemeral",
                "-c", 'approval_policy="never"',
                *SANDBOX_OPTIONS,
                "--ignore-user-config",
                "--skip-git-repo-check",
                "--color",
                "never",
                "--json",
                "--sandbox",
                "read-only",
                "--cd",
                str(project),
                "--output-schema",
                str(schema),
                "-o",
                str(result),
            ]
            if conversation:
                # En modo de consulta el personaje solo recibe texto. No debe
                # explorar el PC, cargar imágenes ni delegar a otras sesiones.
                for feature in ("shell_tool", "unified_exec", "apps", "view_image",
                                "multi_agent", "image_generation", "browser_use",
                                "computer_use", "goals"):
                    argv.extend(("--disable", feature))
                argv.extend((
                    "-c", 'web_search="disabled"',
                    "-c", "project_doc_max_bytes=0",
                ))
            if model:
                argv.append(f"--model={model}")
            argv.append("-")
            if operations and protected_state is None:
                raise RunnerError("El catálogo requiere un estado protegido.")
            if protected_state is not None:
                if (Path(executable).is_relative_to(project)
                        or Path(executable).resolve(strict=True).is_relative_to(project)):
                    raise RunnerError("Codex debe estar fuera del proyecto editable.")
                env["TMPDIR"] = directory
                argv = [sys.executable, "-I", "-S", "-B",
                        str(Path(__file__).with_name("isolation.py").resolve()),
                        str(protected_state), directory,
                        "read-only", *argv]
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
                        f"Codex excedió el límite de {timeout} s.", code="timeout"
                    ) from exc
                except BaseException:
                    _stop(process)
                    raise
                if process.returncode:
                    log.seek(max(0, log.tell() - 8192))
                    tail = log.read()
                    raise RunnerError(_diagnostic(process.returncode, tail),
                                      code=_failure_code(tail))
            answer = _read_result(result, operations, write)
            if write:
                edits = answer.pop("edits")
                if stop is not None and stop.exists():
                    raise KeyboardInterrupt
                try:
                    _apply_edits(project, edits, before_publish)
                except UnicodeError as exc:
                    raise RunnerError("Se requiere texto UTF-8.") from exc
            return answer
    except OSError as exc:
        raise RunnerError(f"No se pudo ejecutar Codex: {exc}") from exc
