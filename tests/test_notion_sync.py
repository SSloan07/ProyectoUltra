import json
import os
import tempfile
import unittest
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from tests.test_notion_projection import CUTOFF, PROJECT, START, completed
from ultra.notion_client import Client, SCHEMA, TYPES, content, read_text
from ultra.notion_preview import preview
from ultra.notion_projection import project_office
from ultra.notion_sync import rows, sync_once
from ultra.store import Store
from ultra.views import STATES


class FakeNotion:
    def __init__(self):
        self.destination = str(uuid4())
        self.pages = []
        self.calls = []
        self.lose = False

    def __call__(self, method, path, body, token):
        self.calls.append((method, path, body))
        if method == 'GET':
            schema = {name: {'type': kind} for name, kind in SCHEMA.items()}
            for name, options in [('Tipo', TYPES), ('Estado', STATES.values())]:
                schema[name]['select'] = {'options': [{'name': value} for value in options]}
            return {'id': self.destination, 'properties': schema}
        if path.endswith('/query'):
            return {'results': self.pages, 'has_more': False}
        if method == 'PATCH':
            page = next(p for p in self.pages if path == 'pages/' + p['id'])
            page['properties'].update(body['properties'])
            return page
        page = dict(body, id=str(uuid4()), object='page')
        self.pages.append(page)
        if self.lose:
            self.lose = False
            raise TimeoutError('PRIVATE_MARKER')
        return page


class ReconciliationTests(unittest.TestCase):
    def test_mobile_summary_uses_real_turns_and_safe_labels(self):
        done = completed('a', changes=True, finished=CUTOFF)
        plan = dict(completed('b'), status='paused', awaiting_approval=True, steps=[])
        issue = dict(completed('c'), status='blocked', steps=[], tasks=[
            dict(id='network', turn='diseno/1', state='blocked', reason='network')])
        work = dict(completed('d'), objective='Actualizar README PRIVATE_MARKER',
                    status='running', active_task='now',
                    tasks=[dict(id='now', turn='ejecucion', state='running')])
        # Se excluyen pasos sin fecha, anteriores al lunes y posteriores al corte.
        work['steps'] = [
            dict(turn='ejecucion', task_id=str(i), verdict='ok',
                 finished=date.isoformat() if date else None)
            for i, date in enumerate((START - timedelta(seconds=1), START, CUTOFF,
                                       CUTOFF + timedelta(seconds=1), None))
        ]
        view = project_office(PROJECT, [done, plan, issue, work], [], CUTOFF)
        public = list(rows(view))
        week = next(item for item in public if item['Tipo'] == 'Semana')
        self.assertEqual(week['Nombre'], '1 decisión · 1 entrega · 7 dic 2026')
        self.assertEqual(week['Pendientes'], 1)
        self.assertEqual(week['Detalle'].splitlines()[:4], [
            'Decisiones pendientes · 1', 'Entregas · 1',
            'Aprobación inicial · 0 % (0/1)', 'Autonomía · N/D'])
        self.assertIn('Implementación · 2 · 1 en curso', week['Detalle'])
        self.assertIn('Pruebas e integración · 2', week['Detalle'])
        self.assertIn('Mantenimiento · 1', week['Detalle'])
        for name in ('Planificación', 'Análisis', 'Diseño'):
            self.assertIn(f'{name} · 0', week['Detalle'])
        self.assertEqual(week['Detalle'].count('en curso'), 1)
        self.assertIn('Corrección solicitada', [r['Nombre'] for r in public])
        card = next(r for r in public if r.get('Estado') == 'En curso')
        self.assertEqual(card['Nombre'], 'Actualizar la documentación')
        self.assertEqual(card['Agente'], 'Responsable de implementación')
        self.assertEqual(card['Detalle'], 'Implementación')
        self.assertNotIn('PRIVATE_MARKER', json.dumps(public))
        for item in public:
            self.assertLessEqual(item.keys(), SCHEMA.keys())
            for field in ('Nombre', 'Agente', 'Detalle'):
                self.assertNotRegex(item.get(field) or '', r'[a-f0-9]{12}')

    def test_remote_drift_is_repaired_without_duplicate_or_repeated_patch(self):
        from types import SimpleNamespace
        from ultra.notion_sync import reconcile

        api = FakeNotion()
        client = Client('synthetic', api.destination, lambda *args: True,
                        lambda: 'SYNTHETIC_TOKEN', api)
        store = SimpleNamespace(project=PROJECT)
        view = project_office(PROJECT, [completed('1')], [], CUTOFF)
        state = dict(known={}, weeks={}, creating=None)
        with patch('ultra.notion_sync.snapshot', return_value=view), \
                patch('ultra.notion_sync.save'):
            reconcile(store, client, None, state)
            original_ids = [page['id'] for page in api.pages]
            card = next(page for page in api.pages
                        if read_text(page, 'Clave') == view['cards'][0]['key'])
            props = card['properties']
            self.assertEqual(props['Estado']['select']['name'], 'Finalizada')
            props['Estado']['select'] = {'id': 'option', 'name': 'Fallida'}
            api.calls.clear()
            reconcile(store, client, None, state)
            self.assertEqual(props['Estado']['select']['name'], 'Finalizada')
            writes = [(method, path) for method, path, _ in api.calls
                      if method == 'PATCH' or path == 'pages']
            self.assertEqual(writes, [('PATCH', 'pages/' + card['id'])])
            self.assertEqual([page['id'] for page in api.pages], original_ids)

            # La API añade metadatos y puede devolver el mismo instante en UTC.
            props['Estado']['select'].update(id='option', color='green')
            props['Finalización']['date'] = dict(start='2026-12-07T05:00:00.000Z',
                                                end=None, time_zone=None)
            title = props['Nombre']['title'][0]['text']['content']
            props['Nombre']['title'] = [dict(type='text', text=dict(content=part))
                                       for part in (title[:5], title[5:])]
            api.calls.clear()
            reconcile(store, client, None, state)
            self.assertFalse(any(method == 'PATCH' or path == 'pages'
                                 for method, path, _ in api.calls))
            self.assertEqual([page['id'] for page in api.pages], original_ids)
            self.assertEqual(state['pending'], [])
            self.assertNotIn('PRIVATE_MARKER', json.dumps([api.calls, state]))


class SyncTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        env = patch.dict(os.environ, XDG_STATE_HOME=str(self.root / 'state'))
        env.start()
        self.addCleanup(env.stop)
        self.project = self.root / 'project'
        self.project.mkdir()
        self.api = FakeNotion()
        self.allowed = True

    def client(self, store):
        return Client(store.folder.name, self.api.destination,
                      lambda scope, destination, operation: self.allowed,
                      lambda: 'SYNTHETIC_TOKEN', self.api)

    def test_unknown_remote_card_aborts_before_any_write(self):
        store = Store(self.project)
        job = store.create('PRIVATE_MARKER', quick=True, model=None, timeout=30, retries=1)
        job.update(status='paused')
        store.save(job)
        self.assertEqual(sync_once(store, self.client(store)), 'ok')
        card = next(page for page in self.api.pages
                    if page['properties']['Tipo']['select']['name'] == 'Trabajo')
        extra = deepcopy(card)
        extra['id'] = str(uuid4())
        extra['properties']['Clave']['rich_text'] = content('0' * 64)
        self.api.pages.append(extra)
        card['properties']['Estado']['select']['name'] = 'Fallida'
        self.api.calls.clear()
        self.assertEqual(sync_once(store, self.client(store)), 'ambiguous')
        self.assertFalse(any(method == 'PATCH' or path == 'pages'
                             for method, path, _ in self.api.calls))
        self.assertEqual(card['properties']['Estado']['select']['name'], 'Fallida')

    def test_frozen_weeks_and_legacy_cuts_survive_restart(self):
        store = Store(self.project)
        path = store.folder / 'notion-sync.state'
        job = dict(completed('a'), project=str(self.project))
        first = project_office(self.project, [job], [], CUTOFF)
        second = project_office(self.project, [job], [], CUTOFF + timedelta(days=7))
        legacy = project_office(self.project, [], None, CUTOFF - timedelta(days=7))['weekly']
        with patch('ultra.notion_sync.snapshot', return_value=first):
            self.assertEqual(sync_once(store, self.client(store)), 'ok')
        state = json.loads(path.read_text())
        state['weeks'][legacy['key']] = legacy
        path.write_text(json.dumps(state))
        with patch('ultra.notion_sync.snapshot', return_value=second):
            self.assertEqual(sync_once(store, self.client(store)), 'ok')
            self.api.calls.clear()
            self.assertEqual(sync_once(store, self.client(store)), 'ok')
            self.assertFalse(any(m == 'PATCH' or p == 'pages' for m, p, _ in self.api.calls))
        details = {read_text(page, 'Clave'): read_text(page, 'Detalle')
                   for page in self.api.pages if page['properties']['Tipo']['select']['name'] == 'Semana'}
        self.assertEqual(len(details), 3)
        self.assertIn('Mantenimiento · 1', details[first['weekly']['key']])
        self.assertIn('Mantenimiento · 0', details[second['weekly']['key']])
        self.assertIn('Desglose por departamento · N/D', details[legacy['key']])
        self.assertIn('Decisiones pendientes · N/D', details[legacy['key']])
        self.assertNotIn('Mantenimiento', details[legacy['key']])
        state = json.loads(path.read_text())
        counts = state['weeks'][first['weekly']['key']]['departments']
        counts['diseno']['active'] = 'PRIVATE_MARKER'
        path.write_text(json.dumps(state))
        self.api.calls.clear()
        with patch('ultra.notion_sync.snapshot', return_value=second):
            self.assertEqual(sync_once(store, self.client(store)), 'invalid_data')
        self.assertEqual(self.api.calls, [])

    def test_preview_without_state(self):
        result = preview(self.project)
        self.assertEqual(result['cards'], [])
        self.assertFalse((self.root / 'state').exists())
        self.assertEqual(self.api.calls, [])

    def test_authorization_and_scope(self):
        store = Store(self.project)
        client = self.client(store)
        self.allowed = False
        self.assertEqual(sync_once(store, client), 'authorization')
        self.allowed = True
        other = self.root / 'other'
        other.mkdir()
        self.assertEqual(sync_once(Store(other), client), 'authorization')
        self.assertEqual(self.api.calls, [])

    def test_restart_and_lost_response(self):
        store = Store(self.project)
        job = store.create('PRIVATE_MARKER', quick=True, model=None, timeout=30, retries=1)
        job['status'] = 'paused'
        store.save(job)
        before = (store.folder / (job['id'] + '.json')).read_bytes()
        view = preview(self.project)
        self.api.lose = True
        self.assertEqual(sync_once(store, self.client(store)), 'transport')
        for _ in range(3):
            store = Store(self.project)
            self.assertEqual(sync_once(store, self.client(store)), 'ok')
        keys = [read_text(page, 'Clave') for page in self.api.pages]
        expected = [item['key'] for group in ('cards', 'activity', 'team') for item in view[group]]
        self.assertCountEqual(keys, expected + [view['weekly']['key']])
        self.assertEqual(before, (store.folder / (job['id'] + '.json')).read_bytes())
        state = (store.folder / 'notion-sync.state').read_text()
        self.assertNotIn('PRIVATE_MARKER', json.dumps([self.api.calls, view, state]))
        self.assertNotIn('SYNTHETIC_TOKEN', state)
        self.assertEqual(json.loads(state)['pending'], [])
        self.api.pages.append(dict(self.api.pages[0], id=str(uuid4())))
        self.assertEqual(sync_once(store, self.client(store)), 'ambiguous')

    def test_coordinator_grant_and_revocation(self):
        import time
        from functools import partial
        from ultra.permissions import notion_authorized

        store = Store(self.project)
        grant_path = store.folder.parent / 'notion.grant'
        current = int(time.time())
        grant = dict(version=1, enabled=True, project=store.folder.name,
                     destination=self.api.destination, operations=['read', 'create', 'update'],
                     valid_from=current - 10, expires_at=current + 300)
        authorize = partial(notion_authorized, store)
        client = Client(store.folder.name, self.api.destination, authorize,
                        lambda: 'SYNTHETIC_TOKEN', self.api)
        self.assertEqual(sync_once(store, client), 'authorization')
        fd = os.open(grant_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        for change in (dict(enabled=False), dict(project='foreign'),
                       dict(destination=str(uuid4())), dict(operations=['read']),
                       dict(expires_at=current), dict(valid_from=current + 60)):
            grant_path.write_text(json.dumps(dict(grant, **change)))
            self.assertEqual(sync_once(store, client), 'authorization')
        self.assertEqual(self.api.calls, [])
        grant_path.write_text(json.dumps(grant))
        self.assertEqual(sync_once(store, client), 'ok')
        count = len(self.api.calls)
        grant_path.write_text(json.dumps(dict(grant, enabled=False)))
        self.assertEqual(sync_once(store, client), 'authorization')
        self.assertEqual(len(self.api.calls), count)

    def test_revoked_while_reading_credential(self):
        store = Store(self.project)
        client = self.client(store)

        def credential():
            self.allowed = False
            return 'SYNTHETIC_TOKEN'

        client.credential = credential
        self.assertEqual(sync_once(store, client), 'authorization')
        self.assertEqual(self.api.calls, [])

    def test_automatic_worker_disabled_by_default(self):
        from threading import Event
        from ultra.notion_sync import run_worker
        store = Store(self.project)
        with patch('ultra.notion_client.http.client.HTTPSConnection') as connection:
            self.assertEqual(run_worker(self.project, self.api.destination, Event()),
                             'authorization')
            connection.assert_not_called()
        self.assertFalse((store.folder / 'notion-sync.state').exists())

    def test_same_job_id_in_two_projects(self):
        other = self.root / 'other'
        other.mkdir()
        first, second = Store(self.project), Store(other)
        for store in (first, second):
            job = store.create('PRIVATE_MARKER', quick=True, model=None, timeout=30, retries=1)
            job.update(id='123', status='paused')
            store.save(job)
        client = self.client(first)
        self.assertEqual(sync_once(second, client), 'authorization')
        self.assertEqual(self.api.calls, [])
        self.assertEqual(sync_once(first, client), 'ok')
        first_view, second_view = preview(self.project), preview(other)
        self.assertNotEqual(first_view['cards'][0]['key'], second_view['cards'][0]['key'])
        self.assertNotIn(second_view['project'], json.dumps(self.api.calls))
        self.assertNotIn(second_view['cards'][0]['key'], json.dumps(self.api.calls))
        self.assertEqual(sync_once(second, self.client(second)), 'destination')

    def test_public_rows_match_preview(self):
        from ultra.notion_client import properties
        store = Store(self.project)
        for index, status in enumerate(STATES):
            job = store.create('PRIVATE_MARKER', quick=True, model=None, timeout=30, retries=1)
            job.update(id=str(index + 1), status=status, awaiting_approval=status == 'paused')
            job['steps'].append(dict(turn='revision', verdict='ok', summary='PRIVATE_MARKER',
                                     task_id='step', finished=job['created']))
            store.save(job)
        with store.lock():
            running = next(job for job in store.history() if job['status'] == 'running')
            store.save(running)
            view = preview(self.project)
            with patch('ultra.notion_sync.snapshot', return_value=view):
                self.assertEqual(sync_once(store, self.client(store)), 'ok')
        expected = {row['Clave']: properties(row) for row in rows(view)}
        actual = {read_text(page, 'Clave'): page['properties'] for page in self.api.pages}
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), len(self.api.pages))
        self.assertEqual({item['status'] for item in view['cards']}, set(STATES.values()))
        self.assertEqual(len(view['activity']), len(STATES))
        self.assertNotIn('PRIVATE_MARKER', json.dumps([view, self.api.calls]))

    def test_invalid_historical_snapshot_stops_before_network(self):
        store = Store(self.project)
        self.assertEqual(sync_once(store, self.client(store)), 'ok')
        path = store.folder / 'notion-sync.state'
        state = json.loads(path.read_text())
        week = next(iter(state['weeks'].values())).copy()
        week['start'] = 'PRIVATE_MARKER'
        state['weeks']['invalid'] = week
        path.write_text(json.dumps(state))
        self.api.calls.clear()
        self.assertEqual(sync_once(store, self.client(store)), 'invalid_data')
        self.assertEqual(self.api.calls, [])

    def test_concurrent_worker(self):
        import fcntl
        store = Store(self.project)
        with (store.folder / 'notion-sync.lock').open('a') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            self.assertEqual(sync_once(store, self.client(store)), 'busy')
        self.assertEqual(self.api.calls, [])
