"""Adaptador para una fuente de datos exclusiva de un proyecto.

El coordinador proporciona authorize(scope, destination, operation) y
credential(). scope es Store.folder.name y destination es el UUID canónico
 de la fuente. authorize debe comprobar habilitación, destino, operación,
vigencia y revocación en cada llamada. Solo True permite la operación.
El token se obtiene externamente y nunca se guarda en el estado.

Preparar las propiedades de SCHEMA, los cinco valores de Estado del contrato
v1 y las opciones de Tipo. Filtrar el tablero por Tipo = Trabajo y agrupar
por Estado. Las vistas Equipo, Actividad y Semana usan los demás tipos.
"""

import http.client
import json
from datetime import datetime, timezone
from uuid import UUID


SCHEMA = {'Nombre': 'title', 'Clave': 'rich_text', 'Proyecto': 'rich_text',
          'Tipo': 'select', 'Estado': 'select', 'Aprobación pendiente': 'checkbox',
          'Fecha': 'date', 'Finalización': 'date', 'Trabajo': 'rich_text',
          'Agente': 'rich_text', 'Entregas': 'number', 'Primera': 'number',
          'Autonomía': 'number', 'Pendientes': 'number', 'Detalle': 'rich_text'}
TYPES = ('Trabajo', 'Equipo', 'Actividad', 'Semana')


class SyncError(Exception):
    pass


def identifier(value):
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise SyncError('destination') from None


def transport(method, path, body, token):
    connection = http.client.HTTPSConnection('api.notion.com', timeout=20)
    try:
        payload = None if body is None else json.dumps(body).encode()
        connection.request(method, '/v1/' + path, payload, {
            'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
            'Notion-Version': '2025-09-03'})
        response = connection.getresponse()
        if response.status in (401, 403):
            raise SyncError('access')
        if response.status == 429:
            raise SyncError('rate_limit')
        if not 200 <= response.status < 300:
            raise SyncError('remote')
        return json.loads(response.read())
    finally:
        connection.close()


def content(value):
    return [] if value is None else [{'type': 'text', 'text': {'content': value}}]


def properties(values):
    result = {}
    for name, value in values.items():
        kind = SCHEMA[name]
        if kind in ('title', 'rich_text'):
            value = content(value)
        elif kind == 'select' and value is not None:
            value = {'name': value}
        elif kind == 'date' and value is not None:
            value = {'start': value}
        result[name] = {kind: value}
    return result


def read_text(page, name):
    parts = page['properties'][name]['rich_text']
    return ''.join(part['text']['content'] for part in parts)


def matches(remote, row):
    """Compara los valores gestionados sin depender de metadatos de Notion."""
    def instant(value):
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.utcoffset() is None:
            raise ValueError
        return parsed.astimezone(timezone.utc).isoformat(timespec='milliseconds')

    for name, expected in row.items():
        kind = SCHEMA[name]
        prop = remote.get(name)
        if not isinstance(prop, dict) or kind not in prop:
            return False
        value = prop[kind]
        if kind in ('title', 'rich_text'):
            if not isinstance(value, list) or any(part.get('type') != 'text' for part in value):
                return False
            value = ''.join(part['text']['content'] for part in value)
            expected = expected or ''
        elif kind == 'select' and value is not None:
            value = value['name']
        elif kind == 'date' and value is not None:
            if expected is None or value.get('end') is not None:
                return False
            try:
                value, expected = instant(value['start']), instant(expected)
            except (ValueError, TypeError, AttributeError, OverflowError):
                return False
        if value != expected:
            return False
    return True


class Client:
    def __init__(self, scope, destination, authorize, credential, send=transport):
        self.scope = scope
        self.destination = identifier(destination)
        self.authorize = authorize
        self.credential = credential
        self.send = send

    def check(self, operation):
        try:
            allowed = self.authorize(self.scope, self.destination, operation)
        except Exception:
            allowed = False
        if allowed is not True:
            raise SyncError('authorization')

    def request(self, operation, method, path, body=None):
        self.check(operation)
        try:
            token = self.credential()
            if not isinstance(token, str) or not token.strip():
                raise ValueError
        except Exception:
            raise SyncError('credential') from None
        self.check(operation)
        try:
            result = self.send(method, path, body, token)
        except SyncError:
            raise
        except Exception:
            raise SyncError('transport') from None
        if not isinstance(result, dict):
            raise SyncError('response')
        return result

    def validate(self, states):
        source = self.request('read', 'GET', 'data_sources/' + self.destination)
        if identifier(source['id']) != self.destination or source.get('in_trash') or source.get('archived'):
            raise SyncError('destination')
        schema = source['properties']
        if any(schema.get(name, {}).get('type') != kind for name, kind in SCHEMA.items()):
            raise SyncError('schema')
        for name, expected in [('Estado', states), ('Tipo', TYPES)]:
            options = {item['name'] for item in schema[name]['select']['options']}
            if options != set(expected):
                raise SyncError('schema')

    def verify(self, page, project):
        if (page.get('object') != 'page' or page.get('archived') or page.get('in_trash')
                or identifier(page['parent']['data_source_id']) != self.destination
                or read_text(page, 'Proyecto') != project):
            raise SyncError('destination')
        return identifier(page['id'])

    def index(self, project):
        pages = {}
        values = {}
        cursors = set()
        body = {'page_size': 100}
        while True:
            data = self.request('read', 'POST', 'data_sources/' + self.destination + '/query', body)
            if not isinstance(data.get('results'), list) or type(data.get('has_more')) is not bool:
                raise SyncError('response')
            for page in data['results']:
                page_id = self.verify(page, project)
                key = read_text(page, 'Clave')
                if not key or key in pages or page_id in pages.values():
                    raise SyncError('ambiguous')
                pages[key] = page_id
                values[key] = page['properties']
            if not data['has_more']:
                return pages, values
            cursor = data.get('next_cursor')
            if not isinstance(cursor, str) or not cursor or cursor in cursors:
                raise SyncError('pagination')
            cursors.add(cursor)
            body = {'page_size': 100, 'start_cursor': cursor}

    def write(self, row, page_id=None):
        body = {'properties': properties(row)}
        if page_id is None:
            body['parent'] = {'type': 'data_source_id', 'data_source_id': self.destination}
            page = self.request('create', 'POST', 'pages', body)
        else:
            page = self.request('update', 'PATCH', 'pages/' + identifier(page_id), body)
        actual = self.verify(page, row['Proyecto'])
        if read_text(page, 'Clave') != row['Clave'] or (page_id and actual != page_id):
            raise SyncError('ambiguous')
        if not matches(page['properties'], row):
            raise SyncError('response')
        return actual
