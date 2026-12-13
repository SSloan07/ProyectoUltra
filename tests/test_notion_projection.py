import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone

from ultra import engine, office
from ultra.notion_projection import project_office
from ultra.office_labels import DEPARTMENTS


PROJECT = '/synthetic/PRIVATE_MARKER'
START = datetime(2026, 12, 7, 5, tzinfo=timezone.utc)
CUTOFF = START + timedelta(days=6, hours=23)


def completed(identifier, *, changes=False, finished=START):
    turns = [('revision', 'changes')] if changes else []
    turns += [('revision', 'ok'), ('cierre', 'ok')]
    steps = [dict(turn=turn, task_id=f'{identifier}-{i}', verdict=verdict, attempts=1,
                  summary='PRIVATE_MARKER', finished=(finished if turn == 'cierre' else
                  finished - timedelta(minutes=1)).isoformat())
             for i, (turn, verdict) in enumerate(turns)]
    return dict(id=identifier, project=PROJECT, status='completed', steps=steps,
                objective='PRIVATE_MARKER', error='PRIVATE_MARKER', tasks=[],
                updated=(START + timedelta(days=20)).isoformat())


class ProjectionTests(unittest.TestCase):
    def test_metrics_and_privacy(self):
        a, b, c = completed('1'), completed('2', changes=True), completed('3')
        a.update(interventions=[], interventions_complete=True)
        b.update(interventions=[dict(kind='approval', at=START.isoformat())],
                 interventions_complete=True)
        foreign = dict(a, project='/other')
        result = project_office(PROJECT, [a, b, c, a, foreign], [], CUTOFF)
        week = result['weekly']
        self.assertEqual(week['deliveries'], 3)
        self.assertEqual(week['first_approval'], dict(numerator=2, denominator=3,
                         total=3, percent=66.7, coverage=100.0))
        self.assertEqual(week['autonomy'], dict(numerator=1, denominator=2,
                         total=3, percent=50.0, coverage=66.7))
        self.assertEqual(len(result['cards']), 3)
        self.assertEqual(len({event['key'] for event in result['activity']}), 7)
        self.assertNotIn('PRIVATE_MARKER', json.dumps(result))
        other = project_office('/other', [foreign], [], CUTOFF)
        self.assertNotEqual(result['cards'][0]['key'], other['cards'][0]['key'])
        self.assertEqual(result, project_office(PROJECT, [c, b, a], [], CUTOFF))

    def test_local_week_and_missing_evidence(self):
        end = START + timedelta(days=7)
        jobs = [completed('1', finished=START - timedelta(seconds=1)),
                completed('2'), completed('3', finished=end)]
        week = project_office(PROJECT, jobs, [], CUTOFF)['weekly']
        self.assertEqual(week['start'], START.isoformat())
        self.assertEqual(week['end'], end.isoformat())
        self.assertEqual(week['deliveries'], 1)
        self.assertIsNone(week['autonomy']['percent'])
        self.assertEqual(project_office(PROJECT, jobs, [], end)['weekly']['deliveries'], 1)
        jobs[1]['steps'] = jobs[1]['steps'][-1:]
        week = project_office(PROJECT, jobs, None, CUTOFF)['weekly']
        self.assertIsNone(week['first_approval']['percent'])
        self.assertIsNone(week['pending_decisions'])
        jobs[1]['steps'][0].pop('finished')
        week = project_office(PROJECT, jobs, [], CUTOFF)['weekly']
        self.assertIsNone(week['deliveries'])
        self.assertEqual(week['undated_completed'], 1)
        self.assertIsNone(week['autonomy']['coverage'])

    def test_simultaneous_decisions(self):
        plan = dict(completed('1'), status='paused', awaiting_approval=True, steps=[])
        work = dict(completed('2'), status='running', steps=[], active_task='c', tasks=[
            dict(id='a', state='blocked', reason='decision', turn='analisis/1'),
            dict(id='b', state='blocked', reason='network', turn='diseno/1'),
            dict(id='c', state='running', reason=None, turn='ejecucion')])
        permission = dict(project=hashlib.sha256(PROJECT.encode()).hexdigest(),
                          id='p', job_id='2', task_id='c', turn='ejecucion',
                          status='pending', created_at=CUTOFF.timestamp() - 10,
                          expires_at=CUTOFF.timestamp() + 10)
        rows = [permission, permission, dict(permission, id='expired',
                expires_at=CUTOFF.timestamp()), dict(permission, id='old', task_id='x'),
                dict(permission, id='done', status='approved')]
        result = project_office(PROJECT, [plan, work], rows, CUTOFF)
        self.assertEqual(result['weekly']['pending_decisions'], 3)
        self.assertEqual([c['decisions'] for c in result['cards']], [1, 2])
        self.assertFalse(result['cards'][1]['active'])
        self.assertEqual(result['cards'][1]['department'], 'implementacion')
        self.assertEqual(result['cards'][0]['status'], 'En pausa')
        self.assertTrue(result['cards'][0]['awaiting_approval'])
        self.assertEqual(len(result['states']), 5)

    def test_permission_decision_and_unknown_registry(self):
        job = dict(completed('1'), interventions=[], interventions_complete=True)
        row = dict(project=hashlib.sha256(PROJECT.encode()).hexdigest(), job_id='1',
                   status='rejected', decided_at=START.timestamp())
        week = project_office(PROJECT, [job], [row], CUTOFF)['weekly']
        self.assertEqual(week['autonomy']['percent'], 0.0)
        week = project_office(PROJECT, [job], None, CUTOFF)['weekly']
        self.assertIsNone(week['autonomy']['percent'])
        self.assertIsNone(project_office(PROJECT, [job], None, CUTOFF)['cards'][0]['decisions'])

    def test_first_review_requires_evidence_and_survives_block_then_approval(self):
        job = completed('1')
        job['steps'][0]['attempts'] = 2

        def metric():
            return project_office(PROJECT, [job], [], CUTOFF)['weekly']['first_approval']

        self.assertIsNone(metric()['percent'])
        job['steps'][0]['attempts'] = 1
        job['notes'] = [dict(task_id=job['steps'][0]['task_id'], note='PRIVATE_MARKER')]
        self.assertIsNone(metric()['percent'])
        job.pop('notes')
        job['steps'][0].pop('attempts')
        self.assertIsNone(metric()['percent'])
        job['first_review_verdict'] = 'blocked'
        self.assertEqual(metric(), dict(numerator=0, denominator=1, total=1,
                                        percent=0.0, coverage=100.0))
        job['first_review_verdict'] = 'ok'
        self.assertEqual(metric()['percent'], 100.0)
        job = completed('2', changes=True)
        job['steps'][0].pop('attempts')
        self.assertEqual(metric()['percent'], 0.0)

    def test_public_names_are_closed_distinct_and_stable(self):
        examples = [
            ('Integra Notion, con permisos', 'Integrar Notion'),
            ('Actualiza el README', 'Actualizar la documentación'),
            ('Mejora la autonomía y las pruebas', 'Mejorar la autonomía'),
            ('Configura los permisos', 'Configurar permisos'),
            ('Crea una interfaz de escritorio', 'Crear interfaz de escritorio'),
            ('Oficina 3D', 'Oficina 3D'),
            ('Optimiza el rendimiento', 'Optimizar el rendimiento'),
            ('En /tmp/Notion/ver', 'Trabajo del 6 dic 2026 · 23:59'),
            ('Para docs@example.org', 'Trabajo del 6 dic 2026 · 23:59 · 2'),
        ]
        jobs = [dict(completed(f'PRIVATE_MARKER-{i}'),
                     objective=f'{text} para PRIVATE_MARKER /tmp/PRIVATE_MARKER',
                     created=(START - timedelta(minutes=1)).isoformat())
                for i, (text, _) in enumerate(examples)]
        result = project_office(PROJECT, reversed(jobs), [], CUTOFF)
        self.assertEqual([c['title'] for c in result['cards']], [t for _, t in examples])
        self.assertNotIn('PRIVATE_MARKER', json.dumps(result))
        jobs[0]['status'] = 'paused'
        other = project_office(PROJECT, jobs, [], CUTOFF + timedelta(days=1))
        self.assertEqual([(c['key'], c['title']) for c in result['cards']],
                         [(c['key'], c['title']) for c in other['cards']])

    def test_team_and_activity_resolve_departments_and_phase_aliases(self):
        job = completed('1', changes=True)
        result = project_office(PROJECT, [job], [], CUTOFF)
        team = {a['role']: a for a in result['team']}
        self.assertEqual(set(team), set(engine.LABELS) | engine.SPECIALISTS)
        self.assertEqual(set(DEPARTMENTS), set(office.HEADS) | {'direccion'})
        self.assertEqual({a['department'] for a in team.values()}, set(DEPARTMENTS))
        for head, members in office.SPECIALISTS.items():
            for role in (head, *members):
                self.assertEqual(team[role]['department'], head)
                self.assertNotEqual(team[role]['label'], role)
        for phase, department in dict(rapido='direccion', acuerdo='direccion', director='direccion',
                                      ejecucion='implementacion', revision='pruebas',
                                      cierre='mantenimiento').items():
            self.assertEqual(team[phase]['department'], department)
        self.assertEqual(len(result['activity']), 3)
        correction, = [s for s in result['activity'] if s['correction']]
        self.assertEqual(correction['department'], 'pruebas')
        self.assertEqual(correction['agent'], team['revision']['key'])
        card, = result['cards']
        self.assertEqual(card['department'], 'mantenimiento')
        self.assertEqual(card['agent'], team['cierre']['key'])
        self.assertFalse(card['active'])

    def test_active_turn_needs_running_task_and_matching_pointer(self):
        job = dict(completed('1'), status='running', steps=[], active_task=None, tasks=[
            dict(id='a', state='ready', turn='analisis/1'),
            dict(id='b', state='ready', turn='diseno/1')])

        def card():
            return project_office(PROJECT, [job], [], CUTOFF)['cards'][0]

        self.assertFalse(card()['active'])
        self.assertIsNone(card()['agent'])
        job['active_task'] = 'b'
        self.assertFalse(card()['active'])
        job['tasks'][1]['state'] = 'running'
        self.assertTrue(card()['active'])
        self.assertEqual(card()['department'], 'diseno')
        job['status'] = 'paused'
        self.assertFalse(card()['active'])
        job['status'] = 'running'
        job['tasks'][1].update(state='blocked', reason='decision')
        self.assertFalse(card()['active'])
        self.assertEqual(card()['department'], 'diseno')
        job['tasks'][1].update(state='running', turn='PRIVATE_MARKER')
        self.assertIsNone(card()['agent'])
        self.assertFalse(card()['active'])
