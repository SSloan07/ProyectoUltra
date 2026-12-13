import unittest
from math import pi
from unittest.mock import Mock, patch

from ultra.scene_state import Scene, point

try:
    from ultra.scene3d import Model, Viewer
except ModuleNotFoundError as exc:
    if exc.name not in ("PIL", "tkinter", "_tkinter"):
        raise
    Model = None


@unittest.skipUnless(Model, "Sin Pillow o Tk")
class ViewerTests(unittest.TestCase):
    def test_keyboard_navigation_wraps_and_invokes_once(self):
        viewer = Viewer.__new__(Viewer)
        viewer.roles = ["analisis", "director"]
        viewer.choice = Mock()
        for current, direction, expected in ((0, -1, 1), (1, 1, 0)):
            viewer.choice.current.return_value = current
            self.assertEqual(viewer.select(direction), "break")
            viewer.choice.current.assert_called_with(expected)
        event = Mock()
        self.assertEqual(viewer.activate(event), "break")
        event.widget.invoke.assert_called_once_with()

    def test_markers_share_caption_and_never_overlap(self):
        scene = Scene()
        scene.worker = "analisis"
        scene.meeting = True
        scene.update(2)
        model = Model((640, 480), pi, 1, (0, 0))
        model.build(scene)
        with patch.object(model, "caption", wraps=model.caption) as caption:
            model.frame(scene, "analisis", 0)
            self.assertEqual(caption.call_args_list[0].args[1], "> + Análisis")
        model.frame(scene, "director", 0)
        self.assertGreaterEqual(len(model.labels), 2)
        for i, (x, y, w) in enumerate(model.labels):
            for u, v, half in model.labels[:i]:
                self.assertTrue(abs(x-u) >= w+half or abs(y-v) >= 24)

    def test_follow_reuses_background_and_reduced_motion_is_still(self):
        scene = Scene()
        scene.worker = "analisis"
        angle = scene.posts[scene.worker][0]
        model = Model((640, 480), pi/4, 2, point(angle, 6.125))
        model.build(scene, follow=True)
        background = model.background
        for meeting in (False, True, False):
            scene.meeting = meeting
            scene.update(2)
            model.cx, model.cy = scene.get(scene.worker)
            model.frame(scene, scene.worker, 0)
            self.assertIs(model.background, background)
            self.assertEqual(model.hits[scene.worker][0], 320)
            self.assertEqual(model.image.getbbox(), (0, 0, 640, 480))
        scene.reduced = True
        first = model.frame(scene, scene.worker, 0).tobytes()
        self.assertEqual(first, model.frame(scene, scene.worker, 1).tobytes())

    def test_tk_focus_and_shortcuts(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        with patch("ultra.scene3d.os.set_blocking"), patch.object(Viewer, "tick"):
            viewer = Viewer(root)
            root.update()
        viewer.choice.focus_force()
        root.update()

        def key(name):
            root.focus_get().event_generate(f"<KeyPress-{name}>")
            root.update()

        key("Down")
        self.assertEqual(viewer.choice.current(), 1)
        key("Up")
        self.assertEqual(viewer.choice.current(), 0)
        key("Tab")
        self.assertIsNot(root.focus_get(), viewer.choice)
        key("Return")
        self.assertLess(viewer.angle, 0)
        for name in ("r", "n", "f", "m", "w"):
            key(name)
        self.assertEqual(viewer.angle, 0)
        self.assertTrue(viewer.follow.get() and viewer.reduce.get())
        self.assertEqual(viewer.choice.current(), 1)
        self.assertGreater(viewer.zoom, 1)
