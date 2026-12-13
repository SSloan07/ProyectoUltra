import json
import os
import subprocess
import sys
import time
import unittest
from unittest.mock import Mock, patch

from ultra.scene_bridge import Bridge
from ultra.scene_state import Scene, snapshot
from .test_gui import snapshot as job

try:
    from ultra.scene3d import Model
except ModuleNotFoundError as exc:
    if exc.name not in ("PIL", "tkinter", "_tkinter"):
        raise
    Model = None


def benchmark():
    scene = Scene()
    model = Model((960, 720), 0, 1, (0, 0))
    model.build(scene)
    start = time.monotonic()
    counts, delays = [0]*60, []
    for i in range(30):
        turn = "analisis/1" if i%2 == 0 else "revision"
        data = snapshot(job(queue=[turn]), sequence=i)
        received = last = time.monotonic()
        while (now := time.monotonic()) < start+2*(i+1):
            scene.sync(data)
            scene.update(now-last)
            last = now
            model.frame(scene, "director", now)
            if len(delays) == i:
                delays.append(time.monotonic()-received)
            counts[int(now-start)] += 1
            time.sleep(max(0, .025-(time.monotonic()-now)))
    print("FPS mínimo", min(counts), "latencia máxima (ms)", round(max(delays)*1000, 2))


class BridgeTests(unittest.TestCase):
    def test_absent_renderer(self):
        bridge = Bridge()
        self.addCleanup(bridge.close)
        popen = subprocess.Popen

        def without_packages(args, **kwargs):
            return popen([args[0], "-S", *args[1:]], stderr=subprocess.DEVNULL, **kwargs)

        with patch("ultra.scene_bridge.subprocess.Popen", side_effect=without_packages):
            bridge.open(job())
            self.assertNotEqual(bridge.process.wait(timeout=3), 0)
            self.assertIn("Pillow", bridge.flush())
            self.assertIsNone(bridge.process)

    @unittest.skipUnless(Model, "Sin Pillow o Tk")
    def test_navigation(self):
        from ultra.scene3d import Viewer
        viewer = Viewer.__new__(Viewer)
        viewer.choice, viewer.follow = Mock(), Mock()
        viewer.reset()
        viewer.rotate(1)
        viewer.scale(1)
        self.assertGreater(viewer.zoom, 1)
        self.assertGreater(viewer.angle, 0)
        viewer.camera = True
        viewer.roles = ["director", "backend"]
        viewer.model = Mock(hits={"backend": (20, 30)}, scale=30)
        viewer.pick(Mock(x=20, y=31))
        viewer.choice.current.assert_called_with(1)
        viewer.reset()
        viewer.follow.set.assert_called_with(False)
        self.assertEqual((viewer.angle, viewer.zoom), (0, 1))

    def test_exit_restart_and_backpressure(self):
        bridge = Bridge()
        self.addCleanup(bridge.close)
        popen = subprocess.Popen
        def child(args, **kwargs):
            return popen([sys.executable, "-c", "import sys; sys.stdin.read()"], **kwargs)
        with patch("ultra.scene_bridge.subprocess.Popen", side_effect=child):
            bridge.open(job())
            first = bridge.process
            first.kill()
            first.wait(timeout=2)
            self.assertIn("reabrir", bridge.flush())
            bridge.open(job())
            second = bridge.process
            with patch("os.write", side_effect=BlockingIOError):
                bridge.publish(job(id="2"))
                bridge.publish(job(id="3"))
            self.assertEqual(bridge.latest["id"], "3")
            bridge.flush()
            bridge.flush()
            self.assertFalse(bridge.buffer)
            bridge.close()
            self.assertEqual(second.returncode, 0)

    @unittest.skipUnless(Model, "Sin Pillow o Tk")
    def test_pipe_to_frame(self):
        bridge = Bridge()
        read, write = os.pipe()
        self.addCleanup(os.close, read)
        with os.fdopen(write, "wb") as pipe:
            bridge.process = Mock(stdin=pipe)
            bridge.process.poll.return_value = None
            bridge.publish(job(queue=["acuerdo"]))
            data = json.loads(os.read(read, 4096))
        start = time.monotonic()
        scene = Scene()
        scene.sync(data)
        scene.update(2)
        model = Model((960,720), 0, 1, (0,0))
        model.build(scene)
        image = model.frame(scene, "frontend", 0)
        self.assertEqual(len(model.hits), 29)
        self.assertEqual(scene.worker, "director")
        self.assertGreater(len(image.getcolors(10000)), 20)
        self.assertLess(time.monotonic()-start, 1)


if __name__ == "__main__":
    benchmark()
