"""Maqueta ortográfica de la oficina. Pillow solo se importa en el visor."""
import json
from math import cos, sin, pi, hypot
import os
import sys
import time
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

from . import views
from .engine import label
from .scene_state import Scene, point
from .views import BRASS, GREEN, PAPER, WOOD

OAK = ("#b97a48", "#794128", "#532d21")
TRIM = (BRASS, "#b97c40", "#85572f")
FELT = ("#296151", GREEN, "#102f2b")
IRON = ("#475356", "#222c31", "#111d21")
SUITS = ("#344354", "#63433b", "#44443b", "#4f3641", "#254844", "#413c4b")


def title(role):
    return views.DEPARTMENTS.get(role, label(role).replace("_", " ").capitalize())


class Model:
    """Proyección de prismas orientados en el plano XY con altura Z."""
    def __init__(self, size, angle, zoom, center):
        self.w, self.h = size
        self.scale = min(self.w/32, self.h/26)*zoom
        self.c, self.s = cos(angle), sin(angle)
        self.cx, self.cy = center
        self.image = Image.new("RGB", size, "#102427")
        self.draw = ImageDraw.Draw(self.image)
        for path in ("/usr/share/fonts/noto/NotoSerif-Regular.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "DejaVuSerif.ttf"):
            try:
                self.font = ImageFont.truetype(path, 13)
                break
            except OSError:
                continue
        else:
            self.font = ImageFont.load_default(size=14)

    def project(self, x, y, z=0):
        x, y = x-self.cx, y-self.cy
        return (self.w/2 + self.scale*(x*self.c-y*self.s),
                self.h/2 + self.scale*(.76*(x*self.s+y*self.c)-.65*z))

    def disk(self, pos, z, radius, color, edge=None):
        x, y = self.project(*pos, z)
        r = self.scale*radius
        self.draw.ellipse((x-r, y-.76*r, x+r, y+.76*r), color, edge)

    def box(self, angle, r, offset, z, length, width, height, palette):
        base = [self.project(*point(angle, r+i*length/2, offset+j*width/2), z)
                for i, j in ((-1,-1), (1,-1), (1,1), (-1,1))]
        top = [(x, y-.65*self.scale*height) for x, y in base]
        for i, (x, y) in enumerate(base):
            if x < base[i-1][0]:
                self.draw.polygon([base[i-1], base[i], top[i], top[i-1]],
                                  palette[1 + (y > base[i-1][1])])
        self.draw.polygon(top, palette[0])

    def room(self, a):
        box = self.box
        box(a, 11.1, 0, -.15, 4.7, 9.9, .14, OAK)
        for i in range(21):
            box(a, 11.1, (i-10)*.47, 0, 4.7, .46, 0,
                (("#98623f", "#895637", "#915d3c")[i%3], WOOD, WOOD))
            for j in range(3):
                box(a, 11.1, (i-10)*.47+(j-1)*.12, 0, 4.6, .012, 0,
                    ("#855332" if j else "#a46c46",)*3)
            box(a, 9.3+i%4, (i-10)*.47, 0, .022, .46, 0, (WOOD,)*3)
        for side in (-1, 1):
            box(a, 11.1, side*4.95, 0, 4.7, .12, .46, OAK)
            box(a, 7.6, side*2, 0, .16, 2, .5, OAK)
            box(a, 7.6, side*1, 0, .28, .28, .77, TRIM)
            # Archivadores con tiradores de latón.
            box(a, 9.35, side*4.1, 0, .85, 1, 1.55, OAK)
            for h in (.25, .72, 1.19):
                box(a, 8.9, side*4.1, h, .1, .8, .36, OAK)
                box(a, 8.81, side*4.1, h+.1, .1, .24, .08, TRIM)
        box(a, 13.4, 0, 0, .24, 10, .72, OAK)
        box(a, 13.4, 0, .72, .28, 10, .06, TRIM)
        for x in (-3, 3):
            box(a, 13.4, x, .78, .12, 2.9, 1.3, ("#b8ced0",)*3)
            for dx in (-1.45, 0, 1.45):
                box(a, 13.4, x+dx, .78, .2, .1, 1.4, OAK)
            for h in (1.45, 2.1):
                box(a, 13.4, x, h, .2, 3, .1, OAK)

    def desk(self, a, radius, x):
        r = radius+.78
        box = self.box
        box(a, r, x, 0, .68, 1.35, .72, OAK)
        for side in (-1, 1):
            box(a, r, x+side*.68, .08, .54, .02, .55, (WOOD,)*3)
            box(a, r, x+side*.7, .13, .44, .02, .45, OAK)
        box(a, r, x, .72, .82, 1.55, .09, TRIM)
        box(a, r, x, .81, .78, 1.5, .05, FELT)
        box(a, r, x, .86, .5, .66, .13, IRON)
        box(a, r+.17, x, .99, .2, .76, .16, IRON)
        box(a, r+.2, x, 1.15, .04, .49, .32, (PAPER,)*3)
        for row in range(2):
            for k in range(-3, 4):
                self.disk(point(a, r-.18+.1*row, x+k*.085), 1, .03, PAPER)
        for row in range(3):
            box(a, r+.174, x, 1.22+row*.065, .01, .34, .012, IRON)
        self.disk(point(a, r, x+.56), .87, .14, BRASS, WOOD)
        box(a, r, x+.56, .86, .08, .08, .55, TRIM)
        box(a, r, x+.56, 1.36, .23, .41, .05, ("#ffe3a0",)*3)
        box(a, r, x+.56, 1.41, .24, .43, .13, ("#389579", *FELT[1:]))
        box(a, r, x+.56, 1.54, .14, .4, .03, FELT)

    def build(self, scene, follow=False):
        # Reservar el recorrido de los jefes y desplazar el recorte al seguirlos.
        margin = int(3*self.scale)+1 if follow else 0
        size = self.w+2*margin, self.h+2*margin
        factor = 2 if size[0]*size[1] <= 900_000 else 1
        layer = Model(tuple(n*factor for n in size), 0, 1,
                      (self.cx, self.cy))
        layer.c, layer.s, layer.scale = self.c, self.s, self.scale*factor
        layer.build_office(scene)
        self.origin = layer.cx, layer.cy
        self.background = layer.image.resize(size, Image.Resampling.BOX) if factor > 1 else layer.image

    def build_office(self, scene):
        self.disk((0,0), -.2, 10, WOOD)
        self.disk((0,0), 0, 9.8, "#67432e", BRASS)
        for head in views.HEADS:
            self.room(scene.posts[head][0])
        for radius, color in ((6.4, WOOD), (6.2, GREEN), (5.9, "#235044"), (4, GREEN)):
            self.disk((0,0), 0, radius, color, BRASS)
        for i in range(48):
            a = i*pi/24
            self.box(a, 6.05, 0, 0, .12 if i%4 else .25, .045, 0, TRIM)
        # Sombras de contacto sobre el suelo, antes de dibujar el mobiliario.
        shadow = Image.new("L", self.image.size)
        pen = ImageDraw.Draw(shadow)
        for a, r, offset in scene.posts.values():
            pen.polygon([self.project(*point(a, r+u, offset+v))
                         for u,v in ((.18,-.83),(1.36,-.83),(1.36,.83),(.18,.83))], 155)
        x, y = self.project(0, 0)
        d = self.scale*2.95
        pen.ellipse((x-d, y-.76*d, x+d, y+.76*d), 170)
        self.image.paste("#190e09", (0,0,self.w,self.h), shadow.filter(ImageFilter.GaussianBlur(.17*self.scale)))
        for z, r, color in ((0,2.65,WOOD), (.63,2.65,"#774329"), (.8,2.65,OAK[0]),
                            (.82,2.35,GREEN), (.84,.9,WOOD)):
            self.disk((0,0), z, r, color, BRASS)
        # Esfera de sobremesa con índices de latón.
        for hour in range(12):
            self.disk(point(hour*pi/6, .72), .86, .055, BRASS)
        for angle, length in ((-pi/6, .58), (-2*pi/3, .42)):
            self.box(angle, length/2, 0, .86, length, .065, .03, TRIM)
        for head in views.HEADS:
            a = scene.posts[head][0]
            self.box(a, 1.95, 0, .83, .55, .78, .04, (PAPER,)*3)
        for coords in sorted(scene.posts.values(), key=lambda p: self.project(*point(*p))[1]):
            self.desk(*coords)

    def caption(self, pos, text, fill=WOOD, ink=PAPER, *, priority=False):
        x, y = pos
        w = self.font.getlength(text)/2+7
        if priority:
            x = max(w+2, min(self.w-w-2, x))
            y = max(13, min(self.h-13, y))
        elif not (w <= x <= self.w-w and 12 <= y <= self.h-12):
            return
        candidates = [(x, y)]
        if priority:
            side = w+.45*self.scale
            mid = y+10+.65*self.scale
            candidates.extend([(x, mid+.65*self.scale+16), (x+side, mid), (x-side, mid),
                               (x, y-26), (x, y+26), (x, y-52), (x, y+52)])
        fallback = None
        for x, y in candidates:
            if not (w <= x <= self.w-w and 12 <= y <= self.h-12):
                continue
            if any(abs(x-u) < w+half+3 and abs(y-v) < 24 for u,v,half in self.labels):
                continue
            if priority and fallback is None:
                fallback = x, y
            if all(abs(x-u) > w+.36*self.scale or abs(y-v) > 11+.55*self.scale
                   for u,v in self.hits.values()):
                break
        else:
            if fallback is None:
                return
            x, y = fallback
        self.labels.append((x,y,w))
        self.draw.rounded_rectangle((x-w,y-11,x+w,y+11), 4, fill, BRASS)
        self.draw.text((x,y), text, ink, self.font, anchor="mm")

    def frame(self, scene, selected, phase):
        x, y = self.project(*self.origin)
        left = round(self.background.width/2-x)
        top = round(self.background.height/2-y)
        self.image = self.background.crop((left, top, left+self.w, top+self.h))
        self.draw = ImageDraw.Draw(self.image)
        self.hits = {}
        roles = list(scene.posts)
        for role in sorted(roles, key=lambda k: self.project(*scene.get(k))[1]):
            pos = scene.get(role)
            a, radius, offset = scene.posts[role]
            r = hypot(*pos) if not offset else radius
            active = scene.worker == role
            walking = 3.26 < r < radius-.01
            motion = 0 if scene.reduced or scene.data["paused"] else sin(phase*10)
            inward = r < radius-.01 and (scene.meeting or not walking)
            if inward:
                a, r = a+pi, -r
            n = roles.index(role)
            coat = (SUITS[n%6], "#262530", "#181a21")
            self.disk(pos, 0, .37, "#34271f", BRASS if active else None)
            if role == selected:
                self.disk(pos, 0, .31, None, PAPER)
            bob = abs(motion)*.055 if walking else 0
            self.box(a, r, offset, .53+bob, .42, .55, .64, coat)
            self.box(a, r+.215, offset, .92+bob, .02, .23, .25, (PAPER,)*3)
            self.box(a, r+.24, offset, .88+bob, .03, .075, .26, ("#862f26",)*3)
            skin = ("#d69e72","#ab7353","#f0bf95")[n%3]
            for side in (-1, 1):
                stride = side*motion*.21 if walking else 0
                lift = max(0, side*cos(phase*10))*.12 if walking and not (
                    scene.reduced or scene.data["paused"]) else 0
                leg = offset+side*.13
                self.box(a, r+stride, leg, lift, .32, .17, .12, (IRON[2],)*3)
                self.box(a, r+stride/2, leg, .11+lift, .2, .18, .48+bob-lift, IRON)
                # Hombro, codo y muñeca en el plano radial.
                arm = offset+side*.26
                reach, height = .61, .99
                if walking:
                    reach, height = -stride, .61+bob
                elif active and inward:
                    height += .16*side*motion
                    reach -= .09*side*motion
                elif active:
                    height += .05*side*motion
                joints = [self.project(*point(a, r+u, arm), z) for u,z in
                          ((0,1.1+bob),(reach*.3,.82+bob),(reach,height))]
                self.draw.line(joints, coat[0], max(2,round(self.scale*.15)), joint="curve")
                self.disk(point(a,r+reach,arm), height, .085, skin)
            self.disk(pos, 1.25+bob, .255, skin)
            self.disk(point(a,r+.23,offset), 1.29+bob, .055, skin)
            self.disk(pos, 1.46+bob, .32, "#241d1a")
            self.disk(pos, 1.52+bob, .235, "#79513a")
            self.disk(pos, 1.62+bob, .23, "#47382e", "#241d1a")
            self.hits[role] = self.project(*pos, 1)
        self.labels = []
        for role in dict.fromkeys((scene.worker, selected)):
            if role:
                active = role == scene.worker
                x, y = self.project(*scene.get(role), 2)
                if 0 <= x <= self.w and 0 <= self.hits[role][1] <= self.h:
                    marks = ("> " if active else "") + ("+ " if role == selected else "")
                    self.caption((x, y-10), marks + title(role),
                                 BRASS if active else WOOD, WOOD if active else PAPER, priority=True)
        for head in views.HEADS:
            self.caption(self.project(*point(scene.posts[head][0], 5.45)), title(head))
        return self.image


class Viewer:
    def __init__(self, root):
        self.root = root
        root.title("ProyectoUltra · Londres, 1926")
        root.geometry("1160x790")
        root.minsize(900, 590)
        root.configure(bg=WOOD)
        self.scene = Scene()
        self.roles = list(self.scene.posts)
        self.pending = b""
        self.angle, self.zoom = 0, 1
        self.follow = tk.BooleanVar()
        self.reduce = tk.BooleanVar()
        style = ttk.Style(root)
        for widget in ("TButton", "TCheckbutton", "TCombobox"):
            style.map("Office."+widget, background=[("focus", BRASS)],
                      foreground=[("focus", WOOD)], fieldbackground=[("focus", BRASS)])
        bar = tk.Frame(root, bg=WOOD)
        bar.pack(fill="x", padx=8, pady=6)
        self.choice = ttk.Combobox(bar, values=[title(r) for r in self.roles],
                                   width=23, state="readonly", takefocus=True, style="Office.TCombobox")
        self.choice.current(0)
        self.choice.pack(side="left")
        self.choice.bind("<Up>", lambda _: self.select(-1))
        self.choice.bind("<Down>", lambda _: self.select(1))
        for name, key, action in (
                ("< A", "a", lambda: self.rotate(-1)), ("D >", "d", lambda: self.rotate(1)),
                ("− S", "s", lambda: self.scale(-1)), ("+ W", "w", lambda: self.scale(1)),
                ("Inicio R", "r", self.reset)):
            button = ttk.Button(bar, text=name, width=7, command=action,
                                style="Office.TButton", takefocus=True)
            button.pack(side="left", padx=2)
            button.bind("<Return>", self.activate)
            root.bind(key, lambda _, fn=action: fn())
        for name, key, var in (("Seguir F", "f", self.follow), ("Reducir movimiento M", "m", self.reduce)):
            button = ttk.Checkbutton(bar, text=name, variable=var,
                                     style="Office.TCheckbutton", takefocus=True)
            button.bind("<Return>", self.activate)
            button.pack(side="left", padx=3)
            root.bind(key, lambda _, b=button: b.invoke())
        root.bind("n", lambda _: self.select(1))
        root.bind("<Escape>", lambda _: root.destroy())
        self.status = tk.Label(root, text="Esperando sincronización…", bg=GREEN, fg=PAPER, anchor="w", padx=12, pady=5)
        self.status.pack(fill="x")
        side = tk.Frame(root, bg=WOOD)
        side.pack(side="right", fill="y")
        tk.Label(side, text="LONDON   ·   1926", font=("serif", 15, "bold"),
                 bg=WOOD, fg=BRASS, pady=12).pack()
        tk.Label(side, text="Actas confirmadas", bg=WOOD, fg=PAPER).pack()
        self.log = tk.Listbox(side, width=27, bg=GREEN, fg=PAPER, highlightcolor=BRASS,
                              highlightbackground=WOOD, takefocus=True,
                              highlightthickness=3, exportselection=False)
        scroll = ttk.Scrollbar(side, orient="horizontal", command=self.log.xview)
        self.log.configure(xscrollcommand=scroll.set)
        scroll.pack(side="bottom", fill="x")
        self.log.pack(fill="both", expand=True, padx=5)
        self.canvas = tk.Label(root, bg=GREEN, borderwidth=0, width=1, height=1)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.pick)
        self.canvas.bind("<Button-4>", lambda _: self.scale(1))
        self.canvas.bind("<Button-5>", lambda _: self.scale(-1))
        self.canvas.bind("<MouseWheel>", lambda e: self.scale(1 if e.delta > 0 else -1))
        self.choice.focus_set()
        self.phase = 0
        self.last = time.monotonic()
        self.camera = self.previous = None
        os.set_blocking(0, False)
        root.after_idle(self.tick)

    @staticmethod
    def activate(event):
        event.widget.invoke()
        return "break"

    def select(self, direction):
        self.choice.current((self.choice.current()+direction) % len(self.roles))
        return "break"

    def pick(self, event):
        if self.camera:
            for role, (x, y) in reversed(self.model.hits.items()):
                if hypot(event.x-x, event.y-y) <= max(12, self.model.scale*.58):
                    self.choice.current(self.roles.index(role))
                    self.choice.focus_set()
                    break

    def rotate(self, direction):
        self.angle += direction*pi/12

    def scale(self, direction):
        self.zoom = max(.75, min(4, self.zoom*1.2**direction))

    def reset(self):
        self.angle, self.zoom = 0, 1
        self.follow.set(False)
        self.choice.current(0)

    def receive(self):
        try:
            block = os.read(0, 65536)
        except BlockingIOError:
            return True
        if not block:
            return False
        *lines, self.pending = (self.pending+block).split(b"\n")
        for line in lines:
            data = json.loads(line)
            previous = self.scene.data
            if self.scene.sync(data):
                turn = data["turn"]
                detail = "> " + label(turn) if turn else "– Sin turno activo"
                mode = "Rápido" if data["quick"] else "Mesa"
                self.status.configure(text=f'{mode}    |    {data["state"]}    |    {detail}')
                if data["steps"] == previous["steps"] and data["id"] == previous["id"]:
                    continue
                self.log.delete(0, "end")
                for step in data["steps"]:
                    suffix = " · corregir" if step["correction"] else ""
                    self.log.insert("end", f'{step["index"]}. {label(step["turn"])}{suffix}')
                if data["steps"]:
                    self.log.see("end")
        return True

    def tick(self):
        if not self.receive():
            self.root.destroy()
            return
        now = time.monotonic()
        scene = self.scene
        scene.reduced = self.reduce.get()
        dt = min(.1, now-self.last)
        scene.update(dt)
        if not scene.data["paused"] and not scene.reduced:
            self.phase += dt
        self.last = now
        role = self.roles[self.choice.current()]
        center = scene.get(role) if self.follow.get() else (0, 0)
        size = self.canvas.winfo_width(), self.canvas.winfo_height()
        follow = self.follow.get() and (role in views.HEADS or role == "director")
        # El punto medio entre los puestos (radio máximo 9) y la mesa (3,25).
        origin = point(scene.posts[role][0], (9+3.25)/2) if follow else center
        camera = size, self.angle, self.zoom, origin, follow
        if camera != self.camera:
            self.model = Model(size, self.angle, self.zoom, origin)
            self.model.build(scene, follow)
            self.camera = camera
        self.model.cx, self.model.cy = center
        frame = camera, role, scene.worker, tuple(scene.positions.values()), scene.reduced
        if frame != self.previous or (scene.worker and not scene.reduced and not scene.data["paused"]):
            self.photo = ImageTk.PhotoImage(self.model.frame(scene, role, self.phase))
            self.canvas.configure(image=self.photo)
            self.previous = frame
        self.root.after(max(1, 25-int((time.monotonic()-now)*1000)), self.tick)


if __name__ == "__main__":
    root = tk.Tk()
    root.report_callback_exception = lambda *_: sys.exit(1)
    Viewer(root)
    root.mainloop()
