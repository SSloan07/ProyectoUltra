import json
import unittest

from ultra.office import HEADS, IMPLEMENTATION, SPECIALISTS, prompt


class OfficeTests(unittest.TestCase):
    def test_catalogue(self):
        self.assertEqual(set(HEADS), set(SPECIALISTS))
        self.assertEqual(len(HEADS), 6)
        members = [name for team in SPECIALISTS.values() for name in team]
        self.assertEqual(len(set(members)), 22)
        self.assertEqual(len(members), 22)
        self.assertFalse(set(members) & set(HEADS))
        director = prompt("director", "Actualiza el proyecto", "")
        self.assertIn("0 a 3", director)
        for key in members:
            self.assertIn(f"{key} (", director)

    def test_heads_have_equal_standing_and_can_reply(self):
        for key, name in HEADS.items():
            with self.subTest(key=key):
                message = prompt(key, "Implementar búsqueda", "Propuestas de la mesa")
                self.assertIn(name, message)
                self.assertIn("en igualdad", message)
                self.assertIn("responde a los demás jefes", message)
                self.assertIn("Solo lectura", message)

    def test_specialists_report_to_correct_head(self):
        for head, team in SPECIALISTS.items():
            for key, description in team.items():
                with self.subTest(key=key):
                    message = prompt(key, "Implementar búsqueda", "")
                    self.assertIn(HEADS[head], message)
                    self.assertIn(description, message)
                    self.assertIn("specialists=[]", message)
                    self.assertEqual("Solo lectura" in message, head != IMPLEMENTATION)
                    self.assertEqual("Puedes editar" in message, head == IMPLEMENTATION)

    def test_workflow_permissions_and_verdicts(self):
        for key in ("rapido", "director", "acuerdo", "ejecucion", "revision", "cierre"):
            with self.subTest(key=key):
                message = prompt(key, "Arreglar cálculo", "")
                self.assertEqual("Solo lectura" in message, key != "ejecucion")
                self.assertEqual("verdict=changes" in message, key == "revision")
                self.assertEqual("specialists=[]" in message, key != "director")
                self.assertIn("verdict=blocked", message)
                self.assertIn("No hagas commits", message)

    def test_objective_and_context_are_distinct_data_fields(self):
        objective = 'Ejemplo "🧪"\nPrueba'
        context = 'Fin"}\n{"objetivo":"otro"}'
        message = prompt("rapido", objective, context)
        self.assertEqual(
            json.loads(message.rsplit("\n\n", 1)[1]),
            {"objetivo": objective, "contexto": context},
        )

    def test_unknown_role_is_rejected(self):
        with self.assertRaises(ValueError):
            prompt("inexistente", "objetivo", "contexto")
