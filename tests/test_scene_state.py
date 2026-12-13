import json
import math
import unittest

from ultra import engine, office
from ultra.scene_state import Scene, snapshot
from .test_engine import answer
from .test_gui import snapshot as job


class StateTests(unittest.TestCase):
    def test_filter_and_reconcile(self):
        scene = Scene()
        data = snapshot(job(objective="PRIVATE", error="PRIVATE", notes=["PRIVATE"],
                            project="/PRIVATE", steps=[dict(turn="revision", summary="PRIVATE")]), 3, 2)
        self.assertNotIn("PRIVATE", json.dumps(data))
        self.assertTrue(scene.sync(data))
        for change in ({}, dict(version=2), dict(sequence=1), dict(generation=2, sequence=8),
                       dict(id="2", sequence=5)):
            self.assertFalse(scene.sync(dict(data, **change)))
        self.assertTrue(scene.sync(snapshot(job(steps=[dict(turn="revision")]*3), 3, 9)))
        self.assertEqual([s["index"] for s in scene.data["steps"]], [1, 2, 3])
        self.assertTrue(scene.sync(snapshot(job(id="2"), 4, 1)))
        self.assertEqual(scene.data["steps"], [])

    def test_paths_pause_and_return(self):
        scene = Scene()
        self.assertEqual(set(scene.posts), {*office.HEADS, *engine.SPECIALISTS, "director"})
        current = job(queue=["diseno/2"], pause_requested=True)
        scene.sync(snapshot(current))
        self.assertEqual(scene.worker, "diseno")
        self.assertEqual(scene.data["round"], 2)
        scene.update(.35)
        before = scene.positions.copy()
        current.update(status="paused", pause_requested=False)
        scene.sync(snapshot(current, sequence=1))
        scene.update(2)
        self.assertEqual(scene.positions, before)
        self.assertIsNone(scene.worker)
        current.update(status="running", queue=["acuerdo"])
        scene.sync(snapshot(current, sequence=2))
        self.assertEqual(scene.worker, "director")
        for _ in range(60):
            scene.update(.025)
            for head in office.HEADS:
                x, y = scene.get(head)
                self.assertGreaterEqual(math.hypot(x, y), 3.24)
                a = scene.posts[head][0]
                self.assertAlmostEqual(x*math.sin(a)-y*math.cos(a), 0)
        self.assertAlmostEqual(math.hypot(*scene.get("diseno")), 3.25)
        current.update(status="paused", awaiting_approval=True, queue=["backend"])
        scene.sync(snapshot(current, sequence=3))
        scene.update(2)
        self.assertEqual(scene.positions, scene.home)
        for i, status in enumerate(("failed", "blocked", "completed"), 4):
            scene.sync(snapshot(job(status=status), sequence=i))
            self.assertIsNone(scene.worker)
            self.assertFalse(scene.meeting)

    def test_equivalent_runs(self):
        def run(quick, scene):
            current = job(quick=quick, remaining_fixes=1,
                          queue=["rapido", "ejecucion", "revision"] if quick else ["director"])
            records = []
            while True:
                if scene:
                    scene.sync(snapshot(current, sequence=len(records)))
                    scene.reduced = True
                    scene.update(0)
                    if quick:
                        self.assertFalse(scene.meeting)
                    if scene.worker:
                        self.assertIn(scene.worker, scene.posts)
                records.append((current["status"], current["queue"][:],
                                [{k:v for k,v in s.items() if k != "finished"} for s in current["steps"]]))
                if not current["queue"]:
                    return records
                fix = current["queue"][0] == "revision" and current["remaining_fixes"]
                engine.advance(current, answer(verdict="changes" if fix else "ok",
                                               specialists=["specs", "backend"]
                                               if current["queue"][0] == "director" else []))
        for quick in (True, False):
            scene = Scene()
            self.assertEqual(run(quick, None), run(quick, scene))
            steps = scene.data["steps"]
            self.assertEqual(sum("/" in s["turn"] for s in steps), 0 if quick else 12)
            self.assertEqual(sum(s["turn"] == "acuerdo" for s in steps), int(not quick))
            self.assertEqual(sum(s["correction"] for s in steps), 1)
            self.assertEqual(scene.positions, scene.home)
