import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from ultra import isolation
from ultra.runner import RunnerError, run


_ANSWER = {"summary": "Éxito", "specialists": ["specs"], "verdict": "ok"}
_FAKE = """
import json, os, pathlib, sys
args = sys.argv[1:]
def value(flag):
    return args[args.index(flag) + 1]
result = pathlib.Path(value("-o"))
schema = json.loads(pathlib.Path(value("--output-schema")).read_text())
request = {
    "args": args, "cwd": os.getcwd(), "pwd": os.environ["PWD"],
    "prompt": sys.stdin.read(), "schema": schema,
    "inherited": sorted(k for k in os.environ if k.startswith(("GIT_", "CODEX_", "ULTRA_"))),
}
if "TEST_FD" in os.environ:
    request["lock"] = os.fstat(int(os.environ["TEST_FD"])).st_ino
pathlib.Path("request").write_text(json.dumps(request))
"""


class RunnerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        self.project = root / "proyecto con ñ"
        self.project.mkdir()
        self.binary = root / "codex"
        env = patch.dict(
            os.environ,
            PATH=str(root),
            GIT_DIR="/otro/proyecto",
            CODEX_HOME="/cuenta",
            CODEX_THREAD_ID="otro",
            ULTRA_TEST="1",
        )
        env.start()
        self.addCleanup(env.stop)

    def fake(self, body, *, startup=""):
        self.binary.write_text(
            f"#!{sys.executable}\n{startup}\n{_FAKE}\n{body}", encoding="utf-8"
        )
        self.binary.chmod(0o700)

    def test_call(self):
        self.fake(f"""
answer = {dict(_ANSWER)!r}
if 'edits' in schema['required']:
    answer.update(edits=[], specialists=[])
result.write_text(json.dumps(answer))
""")
        prompt = "Corregir '\\n'\n--sandbox danger-full-access"
        with tempfile.TemporaryFile() as lock, patch.dict(
            os.environ, TEST_FD=str(lock.fileno())
        ):
            for write, mode, model in [
                (False, "read-only", None),
                (True, "read-only", "demo"),
            ]:
                answer = run(
                    self.project,
                    prompt,
                    write=write,
                    model=model,
                    timeout=5,
                    lock_fd=lock.fileno(),
                )
                self.assertEqual(answer, dict(_ANSWER, specialists=[]) if write else _ANSWER)
                data = json.loads((self.project / "request").read_text())
                self.assertEqual(data["lock"], os.fstat(lock.fileno()).st_ino)
                self.assertEqual(data["inherited"], ["CODEX_HOME"])
                self.assertEqual(data["cwd"], str(self.project))
                self.assertEqual(data["pwd"], data["cwd"])
                self.assertEqual(data["prompt"], prompt)
                self.assertEqual(set(data["schema"]["required"]),
                                 set(_ANSWER) | ({"edits"} if write else set()))
                args = data["args"]
                self.assertEqual((args[0], args[-1]), ("exec", "-"))
                self.assertIn("--ephemeral", args)
                self.assertIn('approval_policy="never"', args)
                self.assertIn("sandbox_workspace_write.network_access=false", args)
                self.assertIn("sandbox_workspace_write.exclude_slash_tmp=true", args)
                self.assertIn("sandbox_workspace_write.exclude_tmpdir_env_var=true", args)
                self.assertIn("--skip-git-repo-check", args)
                self.assertIn("--ignore-user-config", args)
                self.assertEqual("--model=demo" in args, write)
                self.assertEqual(args[args.index("--sandbox") + 1], mode)
                self.assertNotIn(prompt, args)
                self.assertFalse(Path(args[args.index("-o") + 1]).parent.exists())

    def test_dialogue_removes_tools_and_cannot_publish_or_request_operations(self):
        self.fake(f"result.write_text({json.dumps(_ANSWER)!r})")
        args = dict(write=False, model=None, timeout=5, conversation=True)
        run(self.project, "Una pregunta", **args)
        request = json.loads((self.project / "request").read_text())
        options = request["args"]
        disabled = {options[i+1] for i,v in enumerate(options) if v == "--disable"}
        self.assertTrue({"shell_tool", "unified_exec", "apps", "view_image", "multi_agent",
                         "image_generation", "browser_use", "computer_use", "goals"} <= disabled)
        self.assertIn('web_search="disabled"', options)
        self.assertIn("project_doc_max_bytes=0", options)
        self.assertIn("read-only", options)
        self.assertNotIn("Una pregunta", options)
        for change in (dict(write=True), dict(operations=("op",))):
            with self.assertRaisesRegex(RunnerError, "diálogo"):
                run(self.project, "Una pregunta", **dict(args, **change))

    def test_slow_reader_receives_entire_large_prompt(self):
        self.fake(
            f"result.write_text({json.dumps(_ANSWER)!r})",
            startup="import time; time.sleep(0.8)",
        )
        prompt = "á" * (50 * 1024)
        answer = run(
            self.project,
            prompt,
            write=False,
            model=None,
            timeout=5,
            stop=self.project / "stop",
        )
        self.assertEqual(answer, _ANSWER)
        request = json.loads((self.project / "request").read_text())
        self.assertEqual(request["prompt"], prompt)

    def invoke(self, timeout=5):
        return run(self.project, "Prueba", write=False, model=None, timeout=timeout)

    def test_missing_binary(self):
        with self.assertRaisesRegex(RunnerError, "PATH"):
            self.invoke()

    @unittest.skipUnless(sys.platform == "linux", "Sandbox de Linux")
    def test_socket_failure_stops_before_exec(self):
        root = self.project.parent
        state = root / "state"
        home = root / "home"
        state.mkdir()
        home.mkdir()
        self.fake("raise AssertionError", startup="""
import sys
if sys.argv[1] == "sandbox":
    sys.exit("app-server socket directory must be private: dato-confidencial")
""")
        with patch.dict(os.environ, CODEX_HOME=str(home)), self.assertRaisesRegex(
            RunnerError, "socket del servidor"
        ) as error:
            run(self.project, "test", write=True, model=None, timeout=5,
                protected_state=state)
        self.assertNotIn("dato-confidencial", str(error.exception))
        self.assertFalse((self.project / "request").exists())

    @unittest.skipUnless(sys.platform == "linux", "Sandbox de Linux")
    def test_native_probe_and_exec_are_separate(self):
        root = self.project.parent
        home, state = root / "home", root / "state"
        home.mkdir()
        state.mkdir()
        # El doble simula la política nativa solo en el hijo de prueba.
        self.fake("""
assert (result.parent / "probe" / "mode").read_text() == value("--sandbox")
assert "sandbox_workspace_write.network_access=false" in args
assert value("--sandbox") == "read-only"
answer = dict(summary="ok", specialists=[], verdict="ok")
if "edits" in schema["required"]:
    answer["edits"] = [dict(path="demo.py", before="", after="x = 1")]
result.write_text(json.dumps(answer))
""", startup=f"""
import sys, os, pathlib, json, runpy
if sys.argv[1] == "sandbox":
    assert sys.stdin.read() == ""
    assert os.environ["CODEX_HOME"] == os.environ["HOME"] != os.getcwd()
    assert "sandbox_workspace_write.network_access=false" in sys.argv
    mode = json.loads(sys.argv[3].split("=")[1])
    pathlib.Path("mode").write_text(mode)
    # El lanzador debe poder preparar el aislamiento antes de restringir al hijo.
    pathlib.Path({str(root / "launcher")!r}).touch()
    restrict = runpy.run_path({isolation.__file__!r})["restrict"]
    restrict([pathlib.Path.cwd()] if mode == "workspace-write" else [])
    command = sys.argv[sys.argv.index("--") + 1:]
    os.execv(command[0], command)
""")
        for write in (False, True):
            with patch.dict(os.environ, CODEX_HOME=str(home)):
                run(self.project, "test", write=write, model=None, timeout=5,
                    protected_state=state)
            self.assertTrue((self.project / "request").exists())
        self.assertEqual((self.project / "demo.py").read_text(), "x = 1")
        with patch.dict(os.environ, CODEX_HOME=str(root)), self.assertRaises(RunnerError):
            run(self.project, "test", write=True, model=None, timeout=5, protected_state=state)

    @unittest.skipUnless(sys.platform == "linux", "Landlock local")
    def test_writer_cannot_install_directly_but_can_edit_source(self):
        packages = self.project / "env/lib/site-packages"
        packages.mkdir(parents=True)
        source = self.project / "app.py"
        source.write_text("x = 1")
        self.fake(f"""
import runpy
assert value("--sandbox") == "read-only"
# El doble aplica la política al comando hijo y conserva el canal de salida.
policy = runpy.run_path({isolation.__file__!r})["restrict"]
with result.open("w") as output:
    policy([])
    import venv
    try:
        venv.EnvBuilder(with_pip=False).create("local-env")
    except PermissionError:
        pass
    else:
        raise AssertionError("entorno sin autorización")
    try:
        pathlib.Path("env/lib/site-packages/demo.py").write_text("x = 2")
    except PermissionError:
        pass
    else:
        raise AssertionError("escritura directa")
    json.dump(dict(summary="ok", specialists=[], verdict="ok",
                   edits=[dict(path="app.py", before="x = 1", after="x = 2")]), output)
""")
        run(self.project, "test", write=True, model=None, timeout=5)
        self.assertFalse((self.project / "local-env").exists())
        self.assertEqual(list(packages.iterdir()), [])
        self.assertEqual(source.read_text(), "x = 2")

    def test_reject_entire_edit_batch_for_install_or_escape(self):
        env = self.project / "custom"
        env.mkdir()
        (env / "pyvenv.cfg").touch()
        (self.project / "alias").symlink_to(env)
        for directory in ("site-packages", "node_modules", "demo.dist-info", ".venv"):
            (self.project / directory).mkdir()
        for path in ("../escape.py", "alias/demo.py", "custom/demo.py",
                     "site-packages/demo.py", "node_modules/demo.js", "demo.whl",
                     "demo.dist-info/metadata.txt", "demo.pth", ".venv/demo.py"):
            edits = [dict(path=name, before="", after="test") for name in ("ok.py", path)]
            response = dict(_ANSWER, specialists=[], edits=edits)
            self.fake(f"result.write_text({json.dumps(response)!r})")
            with self.subTest(path=path), self.assertRaises(RunnerError):
                run(self.project, "test", write=True, model=None, timeout=5)
            self.assertFalse((self.project / "ok.py").exists())
            self.assertFalse((self.project / path).exists())

    def test_missing_or_unconfined_probe_stops_before_exec(self):
        root = self.project.parent
        home, state = root / "home", root / "state"
        home.mkdir()
        state.mkdir()
        for action in ("sys.exit(0)", "os.execv(command[0], command)"):
            self.fake("raise AssertionError", startup=f"""
import sys, os
if sys.argv[1] == "sandbox":
    command = sys.argv[sys.argv.index("--") + 1:]
    {action}
""")
            with patch.dict(os.environ, CODEX_HOME=str(home)), self.assertRaisesRegex(
                RunnerError, "codex sandbox"
            ):
                run(self.project, "test", write=True, model=None, timeout=5,
                    protected_state=state)
            self.assertFalse((self.project / "request").exists())

    def test_catalog_requires_protection(self):
        self.fake("raise AssertionError")
        with self.assertRaisesRegex(RunnerError, "estado protegido"):
            run(self.project, "test", write=True, model=None, timeout=5,
                operations=("demo",))
        self.assertFalse((self.project / "request").exists())

    def test_project_cannot_supply_its_own_sandbox(self):
        self.fake("raise AssertionError")
        (self.project / "codex").symlink_to(self.binary)
        with patch.dict(os.environ, PATH=str(self.project)), self.assertRaisesRegex(
            RunnerError, "fuera del proyecto editable"
        ):
            run(self.project, "test", write=True, model=None, timeout=5,
                protected_state=self.project.parent / "state")
        self.assertFalse((self.project / "request").exists())

    def test_ignores_partial_output_on_failure_and_redacts_logs(self):
        self.fake(
            f"""
result.write_text({json.dumps(_ANSWER)!r})
sys.exit('401 Unauthorized: dato-confidencial')
"""
        )
        with self.assertRaisesRegex(RunnerError, "codex login status") as err:
            self.invoke()
        self.assertNotIn("dato-confidencial", str(err.exception))

    def test_duplicate_json_keys_rejected_before_edits(self):
        for fields, edit in (
            ('"verdict":"blocked","verdict":"ok"', '"path":"demo.py"'),
            ('"verdict":"ok"', '"path":"other.py","path":"demo.py"'),
        ):
            output = (
                '{"summary":"ok","specialists":[],' + fields
                + ',"edits":[{' + edit + ',"before":"","after":"x"}]}'
            )
            with self.subTest(output=output):
                self.fake(f"result.write_text({output!r})")
                with self.assertRaises(RunnerError):
                    run(self.project, "test", write=True, model=None, timeout=5)
                for name in ("demo.py", "other.py"):
                    self.assertFalse((self.project / name).exists())

    def test_invalid_utf8_rejected_before_edits_and_turn_advance(self):
        from ultra import engine
        from ultra.store import Store

        with patch.dict(os.environ, XDG_STATE_HOME=str(self.project.parent / "state")):
            store = Store(self.project)
        for summary in ("\ud800", "\udfff"):
            with self.subTest(codepoint=ord(summary)):
                response = dict(_ANSWER, summary=summary, specialists=[], edits=[
                    dict(path="demo.py", before="", after="x = 1")
                ])
                self.fake(f"result.write_text({json.dumps(response)!r})")
                with self.assertRaisesRegex(RunnerError, "UTF-8"):
                    run(self.project, "test", write=True, model=None, timeout=5)
                self.assertFalse((self.project / "demo.py").exists())

                job = store.create("Prueba", quick=True, model=None, timeout=5, retries=1)
                job["queue"] = ["ejecucion", "revision"]
                store.save(job)
                job["recovery_limit"] = 0
                store.save(job)
                with store.lock() as fd, patch("builtins.print"):
                    self.assertEqual(engine.work(store, job, fd), 1)
                saved = store.latest()
                self.assertEqual(saved["status"], "failed")
                self.assertIn("UTF-8", saved["error"])
                self.assertEqual(saved["queue"], ["ejecucion", "revision"])
                self.assertEqual(saved["steps"], [])
                self.assertFalse((self.project / "demo.py").exists())

    def test_crash_after_first_publication_survives_two_restarts(self):
        from ultra import engine, runner, service
        from ultra.store import OfficeError, Store

        first = self.project / "primero.py"
        second = self.project / "segundo.py"
        for path in (first, second):
            path.write_text("original")
        response = dict(_ANSWER, specialists=[], edits=[
            dict(path=path.name, before="original", after="publicado")
            for path in (first, second)
        ])
        self.fake(f"result.write_text({json.dumps(response)!r})")
        replace = os.replace
        published = []

        def interrupt_after_replace(source, destination):
            replace(source, destination)
            if Path(destination) in (first, second):
                published.append(Path(destination))
                raise SystemExit("Interrupción después del primer efecto")

        with patch.dict(os.environ, XDG_STATE_HOME=str(self.project.parent / "state")), \
                patch("builtins.print"):
            store = Store(self.project)
            job = store.create("Prueba", quick=True, model=None, timeout=5, retries=1)
            job["queue"] = ["ejecucion", "revision"]
            store.save(job)
            task_id = job["tasks"][0]["id"]
            with store.lock() as fd, patch.object(os, "replace", side_effect=interrupt_after_replace):
                with self.assertRaises(SystemExit):
                    engine.work(store, job, fd)
            self.assertEqual(Store(self.project).latest()["tasks"][0]["state"], "publishing")
            notices = None
            with patch.object(runner, "run") as run_again, patch.object(service, "_spawn") as spawn:
                for _ in range(2):
                    with self.assertRaises(OfficeError):
                        service.resume(self.project, job["id"], task_id=task_id, note="Continuar")
                    saved = Store(self.project).latest()
                    task = saved["tasks"][0]
                    self.assertEqual(saved["status"], "blocked")
                    self.assertEqual(saved["steps"], [])
                    self.assertEqual((task["id"], task["state"], task["reason"]),
                                     (task_id, "blocked", "uncertain"))
                    self.assertEqual(task["uncertain_operations"], ["publication"])
                    self.assertEqual(set(saved["notices"]), {task_id})
                    self.assertEqual(saved["notices"][task_id]["category"], "uncertain")
                    if notices is not None:
                        self.assertEqual(saved["notices"], notices)
                    notices = saved["notices"]
                    self.assertEqual(first.read_text(), "publicado")
                    self.assertEqual(second.read_text(), "original")
                run_again.assert_not_called()
                spawn.assert_not_called()
            self.assertEqual(published, [first])

    def test_invalid_edit_shape_never_starts_publication(self):
        from unittest.mock import Mock
        from ultra.runner import InvalidResponse
        publish = Mock()
        response = dict(_ANSWER, specialists=[], edits=[
            dict(path="demo.py", before="", after="x"),
            dict(path="bad.py", before=""),
        ])
        self.fake(f"result.write_text({json.dumps(response)!r})")
        with self.assertRaises(InvalidResponse):
            run(self.project, "test", write=True, model=None, timeout=5,
                before_publish=publish)
        publish.assert_not_called()
        self.assertFalse((self.project / "demo.py").exists())

    def test_missing_or_malformed_response(self):
        for output in [
            None,
            "{",
            "null",
            "{}",
            json.dumps(dict(_ANSWER, summary=" ")),
            json.dumps(dict(_ANSWER, verdict="yes")),
            json.dumps(dict(_ANSWER, specialists=[None])),
        ]:
            with self.subTest(output=output):
                self.fake(
                    "pass" if output is None else f"result.write_text({output!r})"
                )
                with self.assertRaises(RunnerError) as failure:
                    self.invoke()
                self.assertEqual(failure.exception.code, "invalid_response")

    def test_timeout_stops_process_group(self):
        self.fake(
            """
import signal
if os.fork() == 0:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    signal.pause()
else:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    os.wait()
    pathlib.Path("stopped").touch()
"""
        )
        with self.assertRaisesRegex(RunnerError, "límite"):
            self.invoke(timeout=1)
        self.assertTrue((self.project / "stopped").is_file())

    def test_interrupt_propagates_after_cleanup(self):
        self.fake("import time; time.sleep(5)")
        processes = []
        wait = subprocess.Popen.wait

        def interrupt(process, *args, **kwargs):
            if processes:
                return wait(process, *args, **kwargs)
            processes.append(process)
            raise KeyboardInterrupt

        with patch.object(subprocess.Popen, "wait", interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.invoke()
        self.assertIsNotNone(processes[0].returncode)

    def test_stop_marker_prevents_next_process_and_interrupts_current(self):
        self.fake(
            """
import signal, time
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
pathlib.Path("stop").touch()
try:
    time.sleep(10)
finally:
    pathlib.Path("stopped").touch()
"""
        )
        for _ in range(2):
            with self.assertRaises(KeyboardInterrupt):
                run(
                    self.project,
                    "Prueba",
                    write=False,
                    model=None,
                    timeout=5,
                    stop=self.project / "stop",
                )
            self.assertTrue((self.project / "stopped").exists())
            self.binary.unlink(missing_ok=True)


@unittest.skipUnless(__name__ == "__main__", "Comprobación explícita de Codex local")
class NativeSandboxTests(unittest.TestCase):
    def test_native_sandbox(self):
        executable = shutil.which("codex")
        self.assertIsNotNone(executable)
        for mode in ("read-only", "workspace-write"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                project, state, home, scratch = (root / name for name in
                                                 ("project", "state", "home", "scratch"))
                for path in (project, state, home, scratch):
                    path.mkdir(mode=0o700)
                subprocess.run(
                    [sys.executable, "-I", "-S", "-B", isolation.__file__,
                     state, scratch, mode, executable, "--version"],
                    cwd=project, stdin=subprocess.DEVNULL, check=True, timeout=15,
                    env=dict(PATH=os.environ["PATH"], HOME=str(root),
                             CODEX_HOME=str(home), TMPDIR=str(scratch)),
                )


if __name__ == "__main__":
    unittest.main()
