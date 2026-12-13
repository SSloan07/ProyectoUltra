"""Contrato local de solo lectura. Nunca enviar el registro completo."""
from math import cos, sin, pi

from . import views
from .engine import LABELS, SPECIALISTS
from .office import HEADS

TURNS = set(LABELS) | SPECIALISTS | {f"{h}/{n}" for h in HEADS for n in (1, 2)}


def snapshot(job, generation=0, sequence=0):
    turn = views.active(job)
    if turn not in TURNS:
        turn = None
    steps = [] if not job else [
        dict(index=i, turn=s["turn"], correction=s.get("verdict") == "changes")
        for i, s in enumerate(job["steps"], 1) if s["turn"] in TURNS
    ]
    return dict(version=1, generation=generation, sequence=sequence,
                id=str(int(job["id"])) if job else None, state=views.state(job),
                paused=bool(job and job["status"] == "paused"),
                quick=bool(job and job["quick"]), turn=turn,
                round=int(turn[-1]) if turn and "/" in turn else None, steps=steps)


def point(angle, radius, offset=0):
    return (radius*cos(angle) - offset*sin(angle), radius*sin(angle) + offset*cos(angle))


def layout():
    # Cada jefe dispone de un pasillo radial libre hasta la mesa.
    for i, (head, team) in enumerate(views.SPECIALISTS.items()):
        angle = i*pi/3 - pi/2
        yield head, angle, 9, 0
        for member, offset in zip(team, (-3.6, -1.8, 1.8, 3.6, 0)):
            yield member, angle, 12 if offset == 0 else 11.3, offset
    yield "director", -pi/3, 7, 0


class Scene:
    def __init__(self):
        self.load(layout())

    def load(self, layout):
        self.posts = {role: (a, r, x) for role, a, r, x in layout}
        self.home = {role: point(*coords) for role, coords in self.posts.items()}
        self.positions = self.home.copy()
        self.data = snapshot(None, -1, -1)
        self.worker = None
        self.meeting = False
        self.reduced = False

    def get(self, role):
        return self.positions[role]

    def sync(self, data):
        old = self.data
        if data["version"] != 1 or data["generation"] < old["generation"]:
            return False
        if data["generation"] == old["generation"]:
            if data["id"] != old["id"] or data["sequence"] <= old["sequence"]:
                return False
        else:
            self.positions = self.home.copy()
            self.meeting = False
        self.data = data  # El historial completo sustituye incluso secuencias omitidas.
        turn = data["turn"]
        role = turn.split("/")[0] if turn else None
        self.worker = ("director" if role in ("acuerdo", "rapido")
                       else views.PHASE_HEADS.get(role, role))
        if not data["paused"] or data["state"] == "Aprobación pendiente":
            self.meeting = not data["quick"] and (role in HEADS or role == "acuerdo")
        return True

    def update(self, dt):
        if self.data["paused"] and self.data["state"] != "Aprobación pendiente":
            return
        for head in (*HEADS, "director"):
            target = point(self.posts[head][0], 3.25) if self.meeting else self.home[head]
            x, y = self.positions[head]
            dx, dy = target[0]-x, target[1]-y
            distance = (dx*dx + dy*dy)**.5
            if self.reduced or distance <= dt*4:
                self.positions[head] = target
            else:
                self.positions[head] = x + dx*dt*4/distance, y + dy*dt*4/distance
