"""Tubería privada hacia un visor desechable, sin esperas en el sondeo."""
import json
import os
from pathlib import Path
import subprocess
import sys

from .scene_state import snapshot


class Bridge:
    def __init__(self):
        self.process = None
        self.generation = self.sequence = 0
        self.identity = None
        self.buffer = b""
        self.latest = None

    def open(self, job):
        if self.process and self.process.poll() is None:
            return
        self.close()
        self.process = subprocess.Popen(
            [sys.executable, "-m", "ultra.scene3d"], cwd=Path(__file__).resolve().parents[1],
            stdin=subprocess.PIPE, bufsize=0)
        os.set_blocking(self.process.stdin.fileno(), False)
        self.publish(job)

    def publish(self, job):
        if not self.process:
            return
        identity = job and job["id"]
        if identity != self.identity:
            self.generation += 1
            self.identity = identity
        self.sequence += 1
        self.latest = snapshot(job, self.generation, self.sequence)
        self.flush()

    def flush(self):
        if not self.process:
            return
        code = self.process.poll()
        if code is not None:
            self.close()
            if code:
                return "Visor cerrado. Comprueba Pillow y la pantalla. Pulsa 3D para reabrir."
            return
        if not self.buffer and self.latest:
            self.buffer = json.dumps(self.latest).encode() + b"\n"
            self.latest = None
        if self.buffer:
            try:
                written = os.write(self.process.stdin.fileno(), self.buffer)
                self.buffer = self.buffer[written:]
            except BlockingIOError:
                pass
            except OSError:
                return "Visor desconectado."

    def close(self):
        if self.process:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=.4)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None
        self.buffer = b""
        self.latest = None
