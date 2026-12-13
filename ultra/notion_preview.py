"""Lectura local del contrato público v1, sin recuperación ni publicación."""

from datetime import datetime, timezone

from . import permissions
from .notion_projection import project_office
from .store import OfficeError, Store


def snapshot(store):
    jobs = []
    for job in store.history():
        state = store.inspect(job)
        state = dict(state, pause_requested=store.stop_marker(state).exists())
        if job['status'] == 'running' and state['status'] == 'paused':
            state['process_interrupted'] = True
        jobs.append(state)
    with permissions.registry(store, read_only=True) as records:
        return project_office(store.project, jobs, records.values(), datetime.now(timezone.utc))


def preview(project):
    try:
        return snapshot(Store(project, create=False))
    except (OfficeError, OSError, ValueError, TypeError, KeyError, AttributeError):
        raise OfficeError('No se pudo validar la instantánea local.') from None
