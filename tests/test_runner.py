import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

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
        self.fake(f"result.write_text({json.dumps(_ANSWER)!r})")
        prompt = "Corregir '\\n'\n--sandbox danger-full-access"
        with tempfile.TemporaryFile() as lock, patch.dict(
            os.environ, TEST_FD=str(lock.fileno())
        ):
            for write, mode, model in [
                (False, "read-only", None),
                (True, "workspace-write", "demo"),
            ]:
                answer = run(
                    self.project,
                    prompt,
                    write=write,
                    model=model,
                    timeout=5,
                    lock_fd=lock.fileno(),
                )
                self.assertEqual(answer, _ANSWER)
                data = json.loads((self.project / "request").read_text())
                self.assertEqual(data["lock"], os.fstat(lock.fileno()).st_ino)
                self.assertEqual(data["inherited"], ["CODEX_HOME"])
                self.assertEqual(data["cwd"], str(self.project))
                self.assertEqual(data["pwd"], data["cwd"])
                self.assertEqual(data["prompt"], prompt)
                self.assertEqual(set(data["schema"]["required"]), set(_ANSWER))
                args = data["args"]
                self.assertEqual((args[0], args[-1]), ("exec", "-"))
                self.assertIn("--ephemeral", args)
                self.assertIn("--skip-git-repo-check", args)
                self.assertIn("--ignore-user-config", args)
                self.assertEqual("--model=demo" in args, write)
                self.assertEqual(args[args.index("--sandbox") + 1], mode)
                self.assertNotIn(prompt, args)
                self.assertFalse(Path(args[args.index("-o") + 1]).parent.exists())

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
            with self.subTest(output=output), self.assertRaises(RunnerError):
                self.fake(
                    "pass" if output is None else f"result.write_text({output!r})"
                )
                self.invoke()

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
