import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from ultra import characters, runner
from ultra.notion_projection import project_office
from ultra.office_labels import ROLES

NOW = datetime(2026, 12, 13, 19, 30, tzinfo=timezone.utc)
PROJECT = "/tmp/privado-OMEGA"


def record(**changes):
    job = dict(id="123", project=PROJECT, status="completed", objective="Integrar Notion OMEGA",
               steps=[dict(turn="revision", verdict="changes", finished=NOW.isoformat(),
                           task_id="id-privado", summary="OMEGA")], tasks=[])
    return dict(job, **changes)


def view(*jobs, verified=True):
    return project_office(PROJECT, jobs, [] if verified else None, NOW)


class CharacterTests(unittest.TestCase):
    def test_cast_matches_every_real_role_and_is_not_part_of_notion(self):
        office = view()
        before = json.dumps(office)
        cast = characters.portraits(office)
        self.assertEqual(cast.keys(), ROLES.keys())
        self.assertEqual({p["model"] for p in cast.values()}, set(range(len(ROLES))))
        self.assertEqual(len({p["name"] for p in cast.values()}), len(ROLES))
        self.assertTrue(all(p["answers"]["duty"] and not p["active"] for p in cast.values()))
        self.assertFalse(any(p["turns"] for p in cast.values()))
        self.assertEqual(before, json.dumps(office))
        self.assertNotIn(cast["director"]["name"], before)

    def test_actual_activity_not_attributed_to_the_department_head(self):
        cast = characters.portraits(view(record()))
        detail = cast["revision"]
        self.assertFalse(detail["active"])
        self.assertIn("14:30", detail["answers"]["last"])
        self.assertIn("Pedí cambios", detail["answers"]["recent"])
        self.assertIn("Integrar Notion", detail["answers"]["last"])
        self.assertIn("finalizada", detail["answers"]["last"])
        self.assertEqual(detail["turns"], 1)
        self.assertEqual(cast["pruebas"]["turns"], 0)
        self.assertNotIn("OMEGA", json.dumps(cast))

    def test_only_an_explicit_current_turn_is_work(self):
        task = dict(id="2", turn="backend", state="running")
        job = record(status="running", active_task="2", tasks=[task])
        cast = characters.portraits(view(job))
        self.assertEqual([k for k, p in cast.items() if p["active"]], ["backend"])
        self.assertIn("Integrar Notion", cast["backend"]["answers"]["work"])
        self.assertIn("Integrar Notion", cast["implementacion"]["answers"]["team"])
        self.assertNotIn("Integrar Notion", cast["diseno"]["answers"]["team"])
        self.assertIn("Integrar Notion", cast["director"]["answers"]["team"])
        job["status"] = "paused"
        self.assertFalse(characters.portraits(view(job))["backend"]["active"])

    def test_today_uses_bogota_and_respects_undated_shifts(self):
        job = record()
        event = job["steps"][0]
        job["steps"] = [
            dict(event, finished="2026-12-13T03:59:00+00:00", task_id="yesterday"),
            dict(event, finished=None, task_id="undated"),
        ]
        info = characters.portraits(view(job))["revision"]["answers"]
        self.assertIn("todavía no", info["today"])
        job["steps"].append(event)
        info = characters.portraits(view(job))["revision"]["answers"]
        self.assertIn("un turno", info["today"])
        self.assertIn("Integrar Notion", info["today"])
        self.assertNotIn("OMEGA", info["today"])
        self.assertIn("terminamos uno", info["team"])

    def test_decisions_are_scoped_and_unknown_permissions_are_not_zero(self):
        blocked = record(status="blocked")
        plan = record(status="paused", id="321", awaiting_approval=True,
                      objective="Actualizar README OMEGA")
        cast = characters.portraits(view(blocked, plan))
        for role in ("director", "pruebas", "revision"):
            report = cast[role]["answers"]["pending"]
            self.assertIn("bloqueo técnico", report)
            self.assertIn("Plan por aprobar", report)
        self.assertNotIn("Integrar Notion", cast["interfaz"]["answers"]["pending"])
        unverified = characters.portraits(view(blocked, verified=False))
        self.assertIn("verificar", unverified["pruebas"]["answers"]["pending"])
        self.assertNotIn("técnico", unverified["pruebas"]["answers"]["pending"])
        self.assertNotIn("técnico", unverified["revision"]["answers"]["last"])
        self.assertIn("bloqueo técnico", characters.portraits(view(blocked))["revision"]["answers"]["last"])

    def test_only_bounded_conversations_and_known_roles(self):
        pair = {"question": "¿Qué pasó?", "reply": "Prueba"}
        ok = dict(role="pruebas", question="  ¿Y ahora? ", history=[pair] * 4)
        self.assertEqual(characters.validate(ok), ("pruebas", "¿Y ahora?", [pair] * 4))
        for invalid in (
            dict(role="desconocido"), dict(role={}), dict(question=" "), dict(question=None),
            dict(question="\ud800"), dict(question="a\0b"), dict(question="a"*1201),
            dict(history=[pair]*5), dict(history=[{"reply": "x"}]), dict(history=0),
            dict(history=[dict(pair, reply="a"*2401)]),
            dict(operations=[]), dict(write=True), dict(project="cualquier otro"),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                characters.validate(dict(ok, **invalid))

    def test_follow_up_includes_only_safe_public_facts_and_own_thread(self):
        office = view(record())
        with patch.object(runner, "run", return_value={"summary": "  Recibido "}) as run:
            response = characters.ask(office, "revision", "¿Por qué?",
                                      [{"question": "¿Qué revisaste?", "reply": "Anterior"}])
        self.assertEqual(response, "Recibido")
        (_, prompt), options = run.call_args
        self.assertFalse(options["write"])
        self.assertTrue(options["conversation"])
        self.assertIn("Anterior", prompt)
        self.assertIn("¿Por qué?", prompt)
        self.assertIn("Pedí cambios", prompt)
        self.assertNotIn("OMEGA", prompt)
        self.assertNotIn("id-privado", prompt)
        self.assertNotIn(office["project"], prompt)
        self.assertNotIn(office["cards"][0]["key"], prompt)
        self.assertNotIn(characters.CAST["director"][0], prompt)
