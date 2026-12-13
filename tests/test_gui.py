"""Presentación sin pantalla y recorrido de teclado cuando Tk está disponible."""

import json
import os
import time
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from unittest.mock import Mock, patch

from ultra import engine, service, views
from . import test_cli

try:
    from ultra import gui
except ModuleNotFoundError as error:
    if error.name not in ("tkinter", "_tkinter"):
        raise
    gui = None


def snapshot(**changes):
    job = dict(id="1", status="running", objective="Prueba", quick=False, steps=[],
               queue=["director"], created="2026-01-01", updated="2026-01-01",
               retries=1, error=None)
    return dict(job, **changes)


class ViewTests(unittest.TestCase):
    def test_pending_plan_precedes_filtered_reports(self):
        for turn in ("rapido", "acuerdo"):
            job = snapshot(status="paused", awaiting_approval=True, quick=turn == "rapido",
                           steps=[dict(turn="director", verdict="ok", summary="Anterior"),
                                  dict(turn=turn, verdict="ok", summary="Plan pendiente")])
            for query in ("", "anterior", "inexistente"):
                text = views.journal(job, query)
                self.assertEqual(text.splitlines()[1], "Plan pendiente")
                self.assertEqual(text.count("Plan pendiente"), 1)
                self.assertEqual("Anterior" in text, query != "inexistente")
            job["awaiting_approval"] = False
            self.assertNotIn("Plan pendiente", views.journal(job, "anterior"))

    def test_states(self):
        for status, control in (("paused", "resume"), ("failed", "resume"),
                                ("blocked", "resume"), ("completed", None)):
            job = snapshot(status=status, error="Motivo")
            self.assertEqual(views.action(job), control)
            self.assertIsNone(views.active(job))
            self.assertIn("Motivo", views.journal(job, "otro"))
        job = snapshot()
        self.assertEqual(views.action(job), "pause")
        job.update(pause_requested=True)
        self.assertIsNone(views.action(job))
        self.assertIn("Pausa solicitada", views.progress(job))
        job.update(status="paused", pause_requested=False, awaiting_approval=True)
        self.assertEqual(views.action(job), "approve")
        self.assertIn("Aprobación pendiente", views.progress(job))

    def test_rounds_and_corrections(self):
        job = snapshot(queue=engine.agenda(["frontend"]), remaining_fixes=1)
        while views.active(job) != "revision":
            engine.advance(job, dict(summary="Informe", verdict="ok", specialists=[]))
        self.assertEqual(views.journal(job, "ronda").count("Informe"), 12)
        engine.advance(job, dict(summary="Ajustar", verdict="changes", specialists=[]))
        self.assertEqual(views.active(job), "ejecucion")
        self.assertIn("3 pendientes", views.progress(job))
        self.assertEqual(views.journal(job, "ajustar").count("Ajustar"), 1)

    def test_waiting_task_has_no_active_worker(self):
        job = snapshot(effective_turn=None, active_task=None, next_recovery=1000,
                       recovery_limit=2, notices={}, tasks=[dict(
                           id="1-0", turn="director", dependencies=[], state="waiting",
                           attempts=1, recoveries=1, reason="invalid_response", next_attempt=1000)])
        self.assertIsNone(views.active(job))
        self.assertIn("Recuperación", views.progress(job))
        self.assertIn("En espera", views.agenda(job))
        self.assertIn("invalid_response", views.agenda(job))
        self.assertNotIn("En curso · Jefe general", views.agenda(job))

    def test_blocked_agenda_identifies_only_selected_turn(self):
        tasks = [dict(id=f"1-{i}", turn=head + "/1", dependencies=[], state="blocked",
                      attempts=1, recoveries=0, reason="decision", message=f"Pregunta {i}",
                      next_attempt=None) for i, head in enumerate(list(views.HEADS)[:2])]
        job = snapshot(status="blocked", queue=[task["turn"] for task in tasks],
                       tasks=tasks, resume_task="1-1", recovery_limit=2,
                       notices={task["id"]: {} for task in tasks})
        listing = views.agenda(job)
        self.assertIn("Pregunta 0", listing)
        self.assertIn("Pregunta 1\nTurno seleccionado para reanudar", listing)
        self.assertEqual(listing.count("Turno seleccionado"), 1)
        self.assertEqual(views.action(job), "resume")
        self.assertIsNone(views.action(dict(job, resume_task=None)))

    def test_multiple_blocks_and_unsafe_actions(self):
        job = snapshot(status="blocked", resume_task=None, selection_required=True,
                       resume_tasks=["1-0", "1-1"], note_required=["1-0"],
                       notices={"1-0": dict(category="decision", at="ahora")})
        self.assertEqual(views.action(job), "resume")
        self.assertIn("Selecciona un turno", views.agenda(job))
        self.assertIn("Aviso · 1-0 · decision · ahora", views.agenda(job))
        self.assertIsNone(views.action(dict(job, unsafe_resume=True)))
        self.assertIsNone(views.action(dict(job, unsafe_resume=True, awaiting_approval=True)))

    def test_table(self):
        canvas = Mock()
        canvas.winfo_width.return_value = 400
        canvas.winfo_height.return_value = 460
        views.draw_table(canvas, snapshot(queue=["frontend"]))
        seats = canvas.create_rectangle.call_args_list
        self.assertEqual(len(seats), 6)
        self.assertEqual([s.kwargs["tags"] for s in seats if s.kwargs["fill"] == views.BRASS],
                         ["seat_implementacion"])
        listing = views.agenda(snapshot(queue=["frontend", "revision"]))
        for name in views.DEPARTMENTS.values():
            self.assertIn(name, listing)
        self.assertEqual(listing.count("En turno · "), 1)
        self.assertIn("En turno · Implementación", listing)
        self.assertIn("Pendiente · Revisión", listing)
        self.assertNotIn("En turno", views.agenda(snapshot(status="paused")))

    def test_contrast(self):
        def luminance(color):
            channels = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
            return sum(weight * (v / 12.92 if v <= .04045 else ((v+.055)/1.055)**2.4)
                       for weight, v in zip((.2126, .7152, .0722), channels))

        for light in (views.BRASS, views.PAPER):
            for dark in (views.GREEN, views.WOOD, views.INK):
                self.assertGreaterEqual((luminance(light)+.05)/(luminance(dark)+.05), 4.5)


@unittest.skipUnless(gui, "Tkinter no instalado")
class OfficeTests(unittest.TestCase):
    def test_controller_and_cli_share_history(self):
        cli = test_cli.CliTests()
        cli.setUp()
        self.addCleanup(cli.doCleanups)
        office = gui.Office.__new__(gui.Office)
        office.permissions = Mock(rows={})
        office.viewer = gui.Bridge()
        office.root = gui.tk.Tcl()
        office.project = cli.project
        office.pending = office.job = office.check = None
        office.ids = []
        office.tasks = Mock()
        office.tasks.__getitem__ = Mock(return_value=())
        office.controls = Mock()
        office.objective = Mock()
        office.objective.get.return_value = test_cli.OBJECTIVE
        office.quick = gui.tk.BooleanVar(office.root, True)
        office.plan = gui.tk.BooleanVar(office.root, True)
        office.note = Mock()
        office.note.get.return_value = "Solo Markdown"
        office.show = lambda job, reset=False: setattr(office, "job", job)
        office.poll_error = False

        def settle():
            cli.wait_for(lambda: not office.root.update() and office.pending is None
                         and office.check is None)

        with patch.dict(os.environ, cli.env, clear=True), ThreadPoolExecutor(1) as office.pool:
            office.run("start")
            settle()
            first = office.job["id"]
            cli.wait_for(lambda: cli.status()["awaiting_approval"])
            office.reload()
            settle()
            office.run("resume")
            self.assertIsNone(office.pending)
            cli.cli("resume", cli.project, "--id", first, "--approve-plan")
            office.poll()
            settle()
            office.root.after_cancel(office.timer)
            self.assertEqual(office.job, cli.status())
            self.assertNotIn("ronda", views.journal(office.job, ""))

            cli.cli("run", cli.project, test_cli.OBJECTIVE, "--plan")
            office.reload()
            settle()
            second = office.job["id"]
            self.assertEqual(office.ids, [second, first])
            journal = views.journal(office.job, "ronda")
            self.assertTrue(journal.startswith("14. Acuerdo de la mesa\nListo"))
            self.assertEqual(journal.count(" · ronda "), 12)
            self.assertEqual(journal.count("Listo"), 13)
            office.run("approve")
            settle()
            cli.wait_for(lambda: cli.status()["status"] == "completed")
            office.reload()
            settle()
            self.assertEqual(office.job, json.loads(cli.cli(
                "status", cli.project, "--id", second, "--json")))
            self.assertEqual(office.job["notes"][0]["note"], "Solo Markdown")
            self.assertEqual(len(office.job["steps"]), 17)
            self.assertEqual(office.ids, [second, first])

    def test_gui_and_cli_after_two_restarts_and_restore(self):
        cli = test_cli.CliTests()
        cli.setUp()
        self.addCleanup(cli.doCleanups)
        office = gui.Office.__new__(gui.Office)
        office.project = cli.project
        office.pending = None
        office.note = Mock()
        office.note.get.return_value = "Usar Markdown"
        office.submit = Mock()
        with patch.dict(os.environ, cli.env, clear=True):
            for saved, status, listing in cli.restored_snapshots():
                project, history, current = gui.load_project(cli.project)
                self.assertEqual(project, cli.project)
                self.assertEqual(history, [status])
                self.assertEqual(current, status)
                task = saved["tasks"][0]
                step = saved["steps"][0]
                agenda = views.agenda(current)
                journal = views.journal(current, "")
                self.assertIn(agenda, listing)
                self.assertIn(task["id"], agenda)
                self.assertIn(task["reason"], agenda)
                self.assertIn(task["message"], agenda)
                self.assertIn(step["task_id"], journal)
                self.assertIn(step["verdict"], journal)
                self.assertIn(step["summary"], journal)
                self.assertEqual(len(views.notices(current)), 1)
                for notice in views.notices(current):
                    self.assertIn(notice, agenda)
                    self.assertIn(notice, listing)
                self.assertEqual(views.action(current), "resume")
                office.job = current
                office.submit.reset_mock()
                office.run("approve")
                office.run("pause")
                office.submit.assert_not_called()
                office.run("resume")
                office.submit.assert_called_once_with(
                    "resume", service.resume, cli.project, saved["id"], approve=False,
                    note="Usar Markdown", task_id=task["id"])
        self.assertEqual(cli.calls(), [])

    def test_resume_requires_explicit_selection(self):
        office = gui.Office.__new__(gui.Office)
        office.pending = None
        office.project = "."
        office.job = snapshot(status="blocked", selection_required=True, resume_task=None,
                              resume_tasks=["1-0", "1-1"], note_required=["1-1"])
        office.block_choice, office.note, office.message = Mock(), Mock(), Mock()
        office.submit = Mock()
        office.block_choice.get.return_value = ""
        office.note.get.return_value = "Respuesta"
        office.run("resume")
        office.submit.assert_not_called()
        office.block_choice.get.return_value = "1-1"
        office.note.get.return_value = "  "
        office.run("resume")
        office.submit.assert_not_called()
        office.note.get.return_value = "Respuesta"
        office.run("resume")
        office.submit.assert_called_once_with("resume", service.resume, ".", "1",
                                              approve=False, note="Respuesta", task_id="1-1")

    def test_poll_changes_within_same_second(self):
        office = gui.Office.__new__(gui.Office)
        office.permissions = Mock(rows={})
        office.poll_error = False
        office.job = snapshot()
        office.show = Mock()
        changed = snapshot(queue=["revision"], error="Error")
        office.check = Future()
        office.check.set_result((changed, []))
        office.finish_poll()
        office.show.assert_called_once_with(changed)

    def test_selection_supersedes_poll(self):
        office = gui.Office.__new__(gui.Office)
        office.root, office.pool, office.controls, office.show = Mock(), Mock(), Mock(), Mock()
        office.check = Future()
        office.check.set_result(snapshot())
        office.submit("select", service.inspect, ".", "2")
        office.finish_poll()
        office.show.assert_not_called()

    def test_local_poll_to_approval(self):
        cli = test_cli.CliTests()
        cli.setUp()
        self.addCleanup(cli.doCleanups)
        with patch.dict(os.environ, cli.env, clear=True), ThreadPoolExecutor(1) as pool:
            office = gui.Office.__new__(gui.Office)
            office.permissions = Mock(rows={})
            office.viewer = gui.Bridge()
            office.root = gui.tk.Tcl()
            office.poll_error = False
            office.pending = office.check = None
            office.pool, office.project = pool, cli.project
            office.job = service.start(cli.project, test_cli.OBJECTIVE, quick=True, plan=True)
            office.show = Mock()
            cli.wait_for(lambda: service.inspect(cli.project)["awaiting_approval"])
            start = time.monotonic()
            office.timer = office.root.after(500, office.poll)
            while not office.show.called and time.monotonic() - start < 1:
                office.root.update()
                time.sleep(.005)
            office.root.after_cancel(office.timer)
            office.show.assert_called_once()
            self.assertLess(time.monotonic() - start, 1)
            job = office.show.call_args.args[0]
            self.assertEqual(views.action(job), "approve")
            self.assertEqual([step["turn"] for step in job["steps"]], ["rapido"])
            self.assertEqual(cli.calls(), [test_cli.READ])

    def open_window(self):
        try:
            root = gui.tk.Tk()
        except gui.tk.TclError:
            self.skipTest("Sin pantalla Tk")
        office = gui.Office(root)
        self.addCleanup(office.close)
        root.update()
        return office

    def test_visible_poll_to_approval(self):
        cli = test_cli.CliTests()
        cli.setUp()
        self.addCleanup(cli.doCleanups)
        office = self.open_window()
        root = office.root
        root.after_cancel(office.timer)
        with patch.dict(os.environ, cli.env, clear=True):
            office.project = cli.project
            office.show(service.start(cli.project, test_cli.OBJECTIVE, quick=True, plan=True))
            office.query.set("sin coincidencias")
            self.assertTrue(office.buttons["approve"].instate(["disabled"]))
            cli.wait_for(lambda: service.inspect(cli.project)["awaiting_approval"])
            start = time.monotonic()
            office.timer = root.after(500, office.poll)
            while time.monotonic() - start < 1:
                root.update()
                if office.buttons["approve"].instate(["!disabled"]):
                    break
                time.sleep(.005)
            self.assertIn("Aprobación pendiente", office.status.cget("text"))
            self.assertTrue(office.reports.get("1.0", "end").startswith("1. Plan rápido\nListo"))
            self.assertIsNotNone(office.reports.bbox("2.0"))
            self.assertTrue(office.buttons["approve"].instate(["!disabled"]))
            self.assertTrue(office.buttons["resume"].instate(["disabled"]))
            self.assertLess(time.monotonic() - start, 1)
            self.assertEqual(cli.calls(), [test_cli.READ])

    def test_keyboard(self):
        office = self.open_window()
        root = office.root
        office.show(snapshot(queue=["frontend", "revision"]))
        root.update()
        self.assertEqual(len(office.tree.get_children()), 6)
        self.assertEqual(sum(len(office.tree.get_children(k)) for k in views.HEADS), 22)
        for key in views.HEADS:
            self.assertEqual(len(office.canvas.find_withtag("seat_" + key)), 2)
        office.tree.focus(next(iter(views.HEADS)))
        office.tree.focus_force()
        root.update()
        office.tree.event_generate("<Return>")
        root.update()
        self.assertTrue(office.tree.item(office.tree.focus(), "open"))
        office.tree.event_generate("<Tab>")
        root.update()
        self.assertEqual(root.focus_get().cget("text"), "Lista")
        root.focus_get().event_generate("<space>")
        root.update()
        self.assertTrue(office.turns.winfo_ismapped())
        self.assertFalse(office.canvas.winfo_ismapped())
        self.assertEqual(office.turns.get("1.0", "end-1c"), views.agenda(office.job))
        office.tree.event_generate("<Alt-f>")
        root.update()
        self.assertEqual(root.focus_get(), office.filter)
        office.filter.event_generate("<Tab>")
        root.update()
        self.assertEqual(root.focus_get(), office.reports)
        self.assertEqual(office.reports.cget("highlightcolor"), views.BRASS)
        office.reports.event_generate("<Tab>")
        root.update()
        self.assertEqual(root.focus_get(), office.note)

    def test_viewer_selection_and_focus(self):
        office = self.open_window()
        office.viewer = Mock()
        office.filter.focus_force()
        office.root.update()
        office.show(snapshot())
        office.open_viewer()
        office.viewer.open.assert_called_once_with(office.job)
        office.show(snapshot(queue=["revision"]))
        office.root.update()
        self.assertEqual(office.root.focus_get(), office.filter)
        office.ids = ["1", "2"]
        office.tasks.configure(values=("1", "2"))
        office.tasks.current(1)
        with patch.object(office, "submit"):
            office.select()
        office.viewer.publish.assert_called_with(None)
        office.show(snapshot(id="2"))
        office.viewer.publish.assert_called_with(office.job)

    def test_viewer_launch_error_preserves_job(self):
        office = gui.Office.__new__(gui.Office)
        office.viewer = Mock()
        office.viewer.open.side_effect = OSError()
        office.job = snapshot()
        office.message = Mock()
        office.open_viewer()
        office.viewer.close.assert_called_once()
        self.assertEqual(views.active(office.job), "director")
        office.message.configure.assert_called_once()

    def test_permission_keyboard(self):
        office = self.open_window()
        root, panel = office.root, office.permissions
        root.after_cancel(office.timer)
        office.project = "."
        office.submit = Mock()
        row = dict(id="a" * 32, job_id="1", operation="demo", agent="ejecucion",
                   step=0, turn="ejecucion", category="external", status="pending",
                   target="example.invalid", arguments=[], reason="Prueba",
                   expires_at=2000000000, result=None)
        panel.update([row])
        office.folder.focus_force()
        root.update()
        office.folder.event_generate("<Alt-p>")
        root.update()
        panel.tree.focus_force()
        root.update()
        panel.tree.event_generate("<Return>")
        root.update()
        office.submit.assert_not_called()
        self.assertIn(row["target"], panel.text.get("1.0", "end"))
        for approve in (False, True):
            for widget in (panel.text, *panel.actions[:1 + int(approve)]):
                root.focus_get().event_generate("<Tab>")
                root.update()
                self.assertEqual(root.focus_get(), widget)
            office.submit.assert_not_called()
            root.focus_get().event_generate("<Return>")
            root.update()
            office.submit.assert_called_once_with("permission", service.decide_permission,
                                                  ".", row["id"], approve)
            self.assertEqual(root.focus_get(), panel.tree)
            office.submit.reset_mock()
