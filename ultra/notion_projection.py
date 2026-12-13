"""Contrato público v1. Proyección pura de una instantánea local, sin E/S.

Los permisos son registros validados del proyecto al corte. None significa
que se desconoce el registro. No reconstruir cortes pasados con datos actuales.
Los porcentajes nulos se presentan como N/D. Guardar weekly por su clave.
"""

import hashlib
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from .office_labels import BOGOTA, ROLES, department, title
from .views import STATES

UTC = timezone.utc


def _date(value):
    try:
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if isinstance(value, datetime) and value.utcoffset() is not None:
            return value.astimezone(UTC)
    except (ValueError, OverflowError):
        pass
    return None


def _iso(value):
    return value.isoformat() if value is not None else None


def _ratio(values, total):
    count = len(values)
    yes = sum(values)
    return dict(numerator=yes, denominator=count, total=total,
                percent=round(100 * yes / count, 1) if count else None,
                coverage=round(100 * count / total, 1) if total else None)


def _first_review(job):
    reviews = [s for s in job['steps'] if s.get('turn') == 'revision']
    if not reviews or reviews[-1].get('verdict') != 'ok':
        return None
    if any(s.get('verdict') not in ('changes', 'blocked') for s in reviews[:-1]):
        return None
    first = job.get('first_review_verdict')
    if first in ('blocked', 'changes'):
        return False
    if first is not None:
        return True if first == 'ok' and len(reviews) == 1 else None
    # En registros antiguos el motor podía omitir revisiones bloqueadas.
    # Un cambio documentado descarta el éxito inicial. Un ok aislado solo
    # lo acredita cuando se sabe que hubo exactamente un intento.
    if len(reviews) > 1:
        return False
    if any(note.get('task_id') == reviews[0]['task_id'] for note in job.get('notes', [])):
        return None
    attempts = reviews[0].get('attempts')
    return True if type(attempts) is int and attempts == 1 else None


def _card_role(job, pending_permissions):
    """El frente de la cola puede estar inactivo o esperando una decisión."""
    current = job.get('active_task')
    tasks = job.get('tasks', [])
    if job['status'] == 'running' and current is not None and not job.get('awaiting_approval'):
        for task in tasks:
            if task['id'] == current and task['state'] in ('running', 'publishing'):
                role = task['turn'].partition('/')[0]
                return role, role in ROLES and current not in pending_permissions
    last = job['steps'][-1] if job['steps'] else None
    latest = _date(last.get('finished')) if last else None
    if job['status'] != 'completed':
        for task in tasks:
            if task['state'] not in ('running', 'publishing', 'waiting', 'blocked'):
                continue
            at = _date(task.get('last_progress'))
            if last is None or (at and (latest is None or at >= latest)):
                last, latest = task, at
    return (last['turn'].partition('/')[0] if last else None), False


def _autonomous(job, decisions):
    events = job.get('interventions')
    if (job.get('interventions_complete') is not True or not isinstance(events, list)
            or decisions is None):
        return None
    if any(not isinstance(event, dict) or event.get('kind') not in
           ('approval', 'clarification', 'resume') or _date(event.get('at')) is None
           for event in events):
        return None
    return not events and not job.get('notes') and job['id'] not in decisions


def project_office(project, jobs, permissions, as_of):
    """Recibe la ruta canónica de Store, trabajos y permisos del mismo corte.

    El llamador debe excluir permisos inválidos o cancelados por una pausa.
    No se exporta texto procedente del trabajo ni identificadores originales.
    """
    cutoff = _date(as_of)
    if cutoff is None:
        raise ValueError('El corte requiere una fecha con zona horaria.')
    local = cutoff.astimezone(BOGOTA)
    monday = local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=local.weekday())
    start = monday.astimezone(UTC)
    end = (monday + timedelta(days=7)).astimezone(UTC)
    scope = hashlib.sha256(os.fsencode(project)).hexdigest()

    def key(kind, *parts):
        data = json.dumps([scope, kind, *parts], separators=(',', ':'))
        return hashlib.sha256(data.encode()).hexdigest()

    records = {}
    for job in jobs:
        if job.get('project') != str(project):
            continue
        identifier = job['id']
        if identifier in records and records[identifier] != job:
            raise ValueError('Hay versiones incompatibles del mismo trabajo.')
        records[identifier] = job

    pending = defaultdict(set)
    pending_permissions = defaultdict(set)
    decisions = set() if permissions is not None else None
    for row in permissions if permissions is not None else ():
        if row.get('project') != scope or row.get('job_id') not in records:
            continue
        job = records[row['job_id']]
        if row.get('decided_at') is not None or row.get('status') in ('approved', 'consumed', 'rejected'):
            decisions.add(job['id'])
        if (row.get('status') == 'pending'
                and row['created_at'] <= cutoff.timestamp() < row['expires_at']
                and (job['status'] == 'running' or
                     (job['status'] == 'paused' and job.get('process_interrupted') is True))
                and not job.get('plan') and not job.get('awaiting_approval')
                and not job.get('pause_requested')
                and any(task['id'] == row.get('task_id') and task['turn'] == row['turn']
                        and task['state'] in ('ready', 'running', 'waiting')
                        for task in job.get('tasks', []))):
            pending[job['id']].add(('permission', row['id']))
            pending_permissions[job['id']].add(row['task_id'])

    cards, activity, initial, autonomous = [], [], [], []
    titles = Counter()
    delivered = undated = 0
    for identifier, job in sorted(records.items()):
        card = key('job', identifier)
        status = job['status']
        approval = job.get('awaiting_approval') is True and status != 'completed'
        if approval:
            pending[identifier].add(('plan',))
        if status != 'completed':
            for task in job.get('tasks', []):
                if task['state'] == 'blocked' and task.get('reason') == 'decision':
                    pending[identifier].add(('clarification', task['id']))
        steps = job['steps']
        finished = _date(steps[-1].get('finished')) if status == 'completed' and steps else None
        created = _date(job.get('created'))
        name = title(job.get('objective', ''), created)
        titles[name] += 1
        if titles[name] > 1:
            name = f'{name} · {titles[name]}'
        role, active = _card_role(job, pending_permissions[identifier])
        cards.append(dict(key=card, status=STATES['paused' if approval else status],
                          title=name, department=department(role), active=active,
                          agent=key('agent', role) if role in ROLES else None,
                          decisions=len(pending[identifier]) if permissions is not None else None,
                          awaiting_approval=approval, created=_iso(created),
                          finished=_iso(finished)))
        for step in steps:
            role = step['turn'].partition('/')[0]
            activity.append(dict(key=key('step', identifier, step['task_id']), job=card,
                                 agent=key('agent', role) if role in ROLES else None,
                                 department=department(role), correction=step.get('verdict') == 'changes',
                                 finished=_iso(_date(step.get('finished')))))
        if status != 'completed':
            continue
        if finished is None:
            undated += 1
            continue
        if not start <= finished < end or finished > cutoff:
            continue
        delivered += 1
        review = _first_review(job)
        if review is not None:
            initial.append(review)
        independent = _autonomous(job, decisions)
        if independent is not None:
            autonomous.append(independent)

    activity.sort(key=lambda event: (event['finished'] or '', event['key']), reverse=True)
    team = [dict(key=key('agent', role), role=role, label=label, department=department(role))
            for role, label in sorted(ROLES.items())]
    weekly = dict(key=key('week', _iso(start)), start=_iso(start), end=_iso(end),
                  as_of=_iso(cutoff), timezone='America/Bogota',
                  deliveries=delivered if not undated else None,
                  dated_deliveries=delivered, undated_completed=undated,
                  first_approval=_ratio(initial, delivered),
                  autonomy=_ratio(autonomous, delivered),
                  pending_decisions=sum(map(len, pending.values())) if permissions is not None else None)
    return dict(version=1, project=key('project'), states=list(STATES.values()),
                cards=cards, team=team, activity=activity, weekly=weekly)
