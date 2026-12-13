"""Sincronizador independiente de Store.save. Solo lo inicia el coordinador.

Usar watch(store, client, stop) con un threading.Event y Client vinculado al
proyecto habilitado. Al revocar, señalar stop además de invalidar authorize.
El registro privado notion-sync.state conserva la última ejecución correcta,
las claves pendientes y el último corte observado por semana. Una creación
incierta ausente en la consulta exige conciliación manual, nunca otro POST.
"""

import fcntl
import hashlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

from .notion_client import SyncError, matches
from .notion_preview import snapshot
from .office import HEADS
from .office_labels import DEPARTMENTS
from .store import OfficeError, Store, now


def observed_week(view):
    """Congela los turnos junto al corte, sin guardar tarjetas ni informes."""
    week = view['weekly']
    start, end, cutoff = (datetime.fromisoformat(week[k]) for k in ('start', 'end', 'as_of'))
    counts = {key: dict(finished=0, active=0) for key in (*HEADS, 'direccion')}
    for step in view['activity']:
        if step['agent'] is None or not step['finished']:
            continue
        finished = datetime.fromisoformat(step['finished'])
        if start <= finished < end and finished <= cutoff:
            counts[step['department']]['finished'] += 1
    for card in view['cards']:
        if card['active'] and card['agent'] is not None:
            counts[card['department']]['active'] += 1
    return dict(week, departments=counts)


def quantity(n, singular, plural):
    if n is None:
        return f'{plural.capitalize()} N/D'
    return f'{n} {singular if n == 1 else plural}'


def ratio(label, numerator, denominator, percent):
    if percent is None:
        return f'{label} · N/D'
    shown = f'{percent:g}'.replace('.', ',')
    return f'{label} · {shown} % ({numerator}/{denominator})'


def week_row(project, week):
    start = datetime.fromisoformat(week['start'])
    month = 'ene feb mar abr may jun jul ago sep oct nov dic'.split()[start.month - 1]
    pending = week['pending_decisions']
    deliveries = week['deliveries']
    approval, autonomy = week['first_approval'], week['autonomy']
    title = ' · '.join((quantity(pending, 'decisión', 'decisiones'),
                        quantity(deliveries, 'entrega', 'entregas'),
                        f'{start.day} {month} {start.year}'))
    detail = [f"Decisiones pendientes · {pending if pending is not None else 'N/D'}",
              f"Entregas · {deliveries if deliveries is not None else 'N/D'}",
              ratio('Aprobación inicial', approval['numerator'], approval['denominator'], approval['percent']),
              ratio('Autonomía', autonomy['numerator'], autonomy['denominator'], autonomy['percent'])]
    if week['undated_completed']:
        detail.append(f"Con fecha · {week['dated_deliveries']} · Sin fecha · {week['undated_completed']}")
    detail.extend(('', 'Turnos terminados en la semana'))
    if 'departments' in week:
        for key in (*HEADS, 'direccion'):
            counts = week['departments'][key]
            if key == 'direccion' and not any(counts.values()):
                continue
            active = f" · {counts['active']} en curso" if counts['active'] else ''
            detail.append(f"{DEPARTMENTS[key]} · {counts['finished']}{active}")
    else:
        # Las semanas anteriores al desglose solo contienen los indicadores.
        detail.append('Desglose por departamento · N/D')
    detail.extend(('', 'Cobertura de entregas con fecha',
                   ratio('Aprobación', approval['denominator'], approval['total'], approval['coverage']),
                   ratio('Autonomía', autonomy['denominator'], autonomy['total'], autonomy['coverage']),
                   'Último corte de la semana · Bogotá'))
    return {'Proyecto': project, 'Clave': week['key'], 'Tipo': 'Semana', 'Nombre': title,
            'Fecha': week['start'], 'Finalización': week['end'], 'Entregas': deliveries,
            'Primera': approval['percent'], 'Autonomía': autonomy['percent'],
            'Pendientes': pending, 'Detalle': '\n'.join(detail)}


def rows(view, *, week=None):
    if view['version'] != 1:
        raise SyncError('schema')

    def base(item, kind, title):
        return {'Proyecto': view['project'], 'Clave': item['key'], 'Tipo': kind, 'Nombre': title}

    agents = {item['key']: item['label'] for item in view['team']}
    titles = {item['key']: item['title'] for item in view['cards']}
    for item in view['cards']:
        detail = []
        if item['awaiting_approval']:
            detail.append('Plan por aprobar')
        if item['decisions'] is None:
            detail.append('Decisiones pendientes · N/D')
        elif item['decisions']:
            detail.append(f"Decisiones pendientes · {item['decisions']}")
        if item['agent'] is not None:
            detail.append(DEPARTMENTS[item['department']])
        yield {**base(item, 'Trabajo', item['title']),
               'Estado': item['status'], 'Aprobación pendiente': item['awaiting_approval'],
               'Agente': agents.get(item['agent']), 'Pendientes': item['decisions'],
               'Detalle': '\n'.join(detail) or None,
               'Fecha': item['created'], 'Finalización': item['finished']}
    for item in view['team']:
        yield {**base(item, 'Equipo', item['label']), 'Agente': item['label'],
               'Detalle': DEPARTMENTS[item['department']]}
    for item in view['activity']:
        agent = agents.get(item['agent'])
        title = 'Corrección solicitada' if item['correction'] else agent or 'Turno registrado'
        detail = [titles[item['job']]]
        if agent:
            detail.append(DEPARTMENTS[item['department']])
        yield {**base(item, 'Actividad', title), 'Agente': agent, 'Detalle': '\n'.join(detail),
               'Fecha': item['finished'], 'Trabajo': item['job']}
    yield week_row(view['project'], observed_week(view) if week is None else week)


def save(path, state):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        try:
            stream.write(json.dumps(state, sort_keys=True).encode())
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(stream.name, path)
            fd = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            Path(stream.name).unlink(missing_ok=True)


def validate_week(store, stored_key, week):
    """Impide que texto arbitrario del registro local llegue a una fila histórica."""
    from .notion_projection import project_office

    cutoff = datetime.fromisoformat(week['as_of'])
    reference = project_office(store.project, [], [], cutoff)['weekly']
    if (stored_key != reference['key'] or set(week) - {'departments'} != set(reference)
            or any(week[name] != reference[name] for name in
                   ('key', 'start', 'end', 'as_of', 'timezone'))):
        raise ValueError
    if 'departments' in week:
        counts = week['departments']
        if not isinstance(counts, dict) or set(counts) != {*HEADS, 'direccion'}:
            raise ValueError
        for values in counts.values():
            if (not isinstance(values, dict) or set(values) != {'finished', 'active'}
                    or any(type(n) is not int or n < 0 for n in values.values())):
                raise ValueError
    for name in ('dated_deliveries', 'undated_completed', 'pending_decisions'):
        if name == 'pending_decisions' and week[name] is None:
            continue
        if type(week[name]) is not int or week[name] < 0:
            raise ValueError
    total = week['dated_deliveries']
    if week['undated_completed']:
        if week['deliveries'] is not None:
            raise ValueError
    elif type(week['deliveries']) is not int or week['deliveries'] != total:
        raise ValueError
    for name in ('first_approval', 'autonomy'):
        value = week[name]
        yes, count = value['numerator'], value['denominator']
        if (type(yes) is not int or type(count) is not int
                or not 0 <= yes <= count <= total or value['total'] != total
                or value['percent'] != (round(100 * yes / count, 1) if count else None)
                or value['coverage'] != (round(100 * count / total, 1) if total else None)):
            raise ValueError


def reconcile(store, client, path, state):
    view = snapshot(store)
    if view['version'] != 1:
        raise SyncError('schema')
    week = observed_week(view)
    state['weeks'][week['key']] = week
    items = list(rows(view, week=week))
    for stored_key, previous in state['weeks'].items():
        if stored_key != week['key']:
            validate_week(store, stored_key, previous)
            items.append(week_row(view['project'], previous))
    desired = {row['Clave']: row for row in items}
    if len(desired) != len(items):
        raise SyncError('ambiguous')
    state['pending'] = list(desired)
    save(path, state)
    client.validate(view['states'])
    remote, remote_values = client.index(view['project'])
    if remote.keys() - desired.keys():
        raise SyncError('ambiguous')
    uncertain = state['creating']
    if uncertain is not None:
        if uncertain not in remote or uncertain not in desired:
            raise SyncError('ambiguous')
        state['creating'] = None
        save(path, state)
    known = state['known']
    for key, entry in known.items():
        if key in desired and remote.get(key) != entry['id']:
            raise SyncError('ambiguous')
    for key, row in desired.items():
        digest = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
        page = remote.get(key)
        if page is None or not matches(remote_values[key], row):
            if page is None:
                client.check('create')
                state['creating'] = key
                save(path, state)
            try:
                page = client.write(row, page)
            except SyncError as exc:
                if str(exc) in ('authorization', 'credential', 'access', 'rate_limit'):
                    state['creating'] = None
                raise
            state['creating'] = None
        known[key] = {'id': page, 'digest': digest}
        state['pending'].remove(key)
        if key in known and key not in remote:
            save(path, state)
    state.update(last_success=now(), error=None)
    save(path, state)


def sync_once(store, client):
    if store.folder.name != client.scope:
        return 'authorization'
    try:
        client.check('read')
        store.validate_folder()
        path = store.folder / 'notion-sync.state'
        lock = store.folder / 'notion-sync.lock'
        if path.is_symlink() or lock.is_symlink():
            return 'local'
        with lock.open('a') as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 'busy'
            if path.exists():
                state = json.loads(path.read_bytes())
                if (state['version'] != 1 or state['scope'] != client.scope
                        or state['destination'] != client.destination):
                    return 'destination'
            else:
                state = dict(version=1, scope=client.scope, destination=client.destination,
                             known={}, weeks={}, creating=None, last_success=None,
                             pending=[], error=None)
            try:
                reconcile(store, client, path, state)
                return 'ok'
            except SyncError as exc:
                category = str(exc)
                if category not in ('authorization', 'credential', 'access', 'rate_limit',
                                    'remote', 'transport', 'response', 'destination',
                                    'schema', 'ambiguous', 'pagination'):
                    category = 'remote'
            except (KeyError, TypeError, ValueError, AttributeError, RuntimeError, OverflowError):
                category = 'invalid_data'
            state['error'] = category
            save(path, state)
            return category
    except SyncError:
        return 'authorization'
    except (OSError, KeyError, ValueError, TypeError, RuntimeError):
        return 'local'


def run_worker(project, destination, stop, interval=60):
    """Punto de entrada del coordinador. Nunca solicita ni concede permisos."""
    from functools import partial
    from .notion_client import Client
    from .permissions import notion_authorized

    try:
        store = Store(project, create=False)
        client = Client(store.folder.name, destination,
                        partial(notion_authorized, store),
                        lambda: os.environ.get('ULTRA_NOTION_TOKEN'))
        client.check('read')
        if not store.folder.is_dir():
            return 'local'
        return watch(store, client, stop, interval)
    except SyncError as exc:
        return 'destination' if str(exc) == 'destination' else 'authorization'
    except (OfficeError, OSError, ValueError):
        return 'local'


def watch(store, client, stop, interval=60):
    if interval < 1:
        raise ValueError('Intervalo inválido.')
    while not stop.is_set():
        result = sync_once(store, client)
        if result not in ('ok', 'busy', 'transport', 'rate_limit', 'remote'):
            return result
        stop.wait(interval)
    return 'stopped'
