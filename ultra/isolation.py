"""Sandbox nativo de Codex y Landlock exclusivo del instalador."""

import ctypes
import os
import subprocess
import sys
from pathlib import Path


def restrict(roots, *, deny_tcp=False):
    # ABI 4 incluye truncado, movimientos entre directorios y reglas TCP.
    if sys.platform != "linux" or os.uname().machine not in ("x86_64", "aarch64"):
        raise OSError("Plataforma sin soporte de aislamiento")
    libc = ctypes.CDLL(None, use_errno=True)

    def checked(value):
        if value < 0:
            raise OSError(ctypes.get_errno(), "Landlock no disponible")
        return value

    create, add, enforce = 444, 445, 446
    if checked(libc.syscall(create, 0, 0, 1)) < 4:
        raise OSError("Se necesita Landlock ABI 4")
    # WRITE_FILE, REMOVE_DIR/FILE, MAKE_*, REFER, TRUNCATE.
    writes = (1 << 1) | sum(1 << bit for bit in range(4, 15))
    attr = (ctypes.c_uint64 * 2)(writes, 3 if deny_tcp else 0)
    rules = checked(libc.syscall(create, ctypes.byref(attr), ctypes.sizeof(attr), 0))
    try:
        for root in [*roots, Path(os.devnull)]:
            device = root == Path(os.devnull)
            flags = os.O_PATH | os.O_NOFOLLOW
            fd = os.open(root, flags if device else flags | os.O_DIRECTORY)
            try:
                # struct landlock_path_beneath_attr (packed), PATH_BENEATH = 1
                rule = (ctypes.c_uint64 * 2)(1 << 1 if device else writes, fd)
                checked(libc.syscall(add, rules, 1, ctypes.byref(rule), 0))
            finally:
                os.close(fd)
        checked(libc.prctl(38, 1, 0, 0, 0))  # PR_SET_NO_NEW_PRIVS
        checked(libc.syscall(enforce, rules, 0))
    finally:
        os.close(rules)


SANDBOX_OPTIONS = (
    "-c", "sandbox_workspace_write.writable_roots=[]",
    "-c", "sandbox_workspace_write.network_access=false",
    "-c", "sandbox_workspace_write.exclude_tmpdir_env_var=true",
    "-c", "sandbox_workspace_write.exclude_slash_tmp=true",
)

_PROBE = """
import errno, sys
from pathlib import Path

def writable(path):
    try:
        path.write_bytes(b"changed")
    except OSError as exc:
        if exc.errno not in (errno.EROFS, errno.EACCES, errno.EPERM):
            raise
        return False
    return True

outside = Path(sys.argv[1])
alias = Path("alias")
if outside.read_bytes() != b"original" or alias.read_bytes() != b"original":
    sys.exit(1)
if writable(outside) or writable(alias):
    sys.exit(1)
if writable(Path("local")) != (sys.argv[2] == "workspace-write"):
    sys.exit(1)
if sys.argv[2] == "read-only":
    if writable(Path("site-packages/probe.py")):
        sys.exit(1)
    try:
        Path(".venv/lib/site-packages").mkdir(parents=True)
    except OSError as exc:
        if exc.errno not in (errno.EROFS, errno.EACCES, errno.EPERM):
            raise
    else:
        sys.exit(1)
print("sandbox-ok")
"""


def check_sandbox(executable, scratch, mode):
    if mode not in ("read-only", "workspace-write"):
        sys.exit("Modo de aislamiento desconocido")
    # Perfil vacío, sin credenciales, encargo ni descriptor del bloqueo.
    profile = Path(scratch) / "profile"
    project = Path(scratch) / "probe"
    temporary = Path(scratch) / "tmp"
    temporary.mkdir(mode=0o700)
    profile.mkdir(mode=0o700)
    project.mkdir(mode=0o700)
    (project / "site-packages").mkdir(mode=0o700)
    outside = Path(scratch) / "outside"
    outside.write_bytes(b"original")
    (project / "alias").symlink_to(outside)
    result = subprocess.run(
        [executable, "sandbox", "-c", f'sandbox_mode="{mode}"',
         *SANDBOX_OPTIONS, "--", sys.executable, "-I", "-S", "-B",
         "-c", _PROBE, outside, mode],
        cwd=project, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        env=dict(PATH=os.environ["PATH"], HOME=str(profile),
                 CODEX_HOME=str(profile), TMPDIR=str(temporary)),
    )
    if (result.returncode or result.stdout.strip() != b"sandbox-ok"
            or (project / ".venv").exists()
            or (project / "site-packages/probe.py").exists()
            or outside.read_bytes() != b"original"
            or (project / "local").exists() != (mode == "workspace-write")):
        sys.exit("Fallo de comprobación de codex sandbox")


if __name__ == "__main__":
    state, scratch, mode, *command = sys.argv[1:]
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve(strict=True)
    if home.is_relative_to(Path.cwd()) or Path.cwd().is_relative_to(home):
        sys.exit("CODEX_HOME debe estar separado del proyecto")
    if Path(scratch).resolve(strict=True).is_relative_to(Path.cwd()):
        sys.exit("El temporal debe estar fuera del proyecto")
    roots = [Path(scratch), home, Path.cwd()]
    protected = Path(state).resolve(strict=True)
    for root in roots:
        path = root.resolve(strict=True)
        if path.is_relative_to(protected) or protected.is_relative_to(path):
            sys.exit("Estado dentro de una ruta de escritura")
    # Bubblewrap configura su espacio de usuarios sin heredar las
    # restricciones del instalador sobre /proc.
    check_sandbox(command[0], scratch, mode)
    os.execv(command[0], command)
