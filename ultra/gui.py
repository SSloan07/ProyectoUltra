"""Escritorio opcional. Ejecutar con python -m ultra.gui."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from . import service, views
from .scene_bridge import Bridge
from .office import SPECIALISTS
from .views import BRASS, GREEN, INK, PAPER, WOOD


def text_area(parent):
    box = ttk.Frame(parent)
    box.pack(fill="both", expand=True)
    text = tk.Text(box, width=18, height=4, wrap="word", padx=12, pady=10,
                   background=PAPER, foreground=INK, font=("DejaVu Serif", 11),
                   highlightcolor=BRASS, highlightbackground=WOOD, highlightthickness=3, takefocus=True,
                   state="disabled")
    scroll = ttk.Scrollbar(box, command=text.yview, takefocus=False)
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    text.pack(fill="both", expand=True)
    for key, direction in (("<Tab>", "tk_focusNext"), ("<ISO_Left_Tab>", "tk_focusPrev"),
                           ("<Shift-Tab>", "tk_focusPrev")):
        text.bind(key, lambda event, d=direction: getattr(text, d)().focus_set() or "break")
    return text


def replace(text, content, reset=False):
    position = text.yview()
    text.configure(state="normal")
    text.delete("1.0", "end")
    text.insert("1.0", content)
    text.configure(state="disabled")
    if reset or not position:
        text.yview_moveto(0)
    else:
        text.yview_moveto(1 if position[1] == 1 else position[0])


def poll_project(project, job_id):
    job = service.inspect(project, job_id) if job_id else None
    return job, service.list_permissions(project)


class PermissionPanel:
    def __init__(self, office, parent):
        self.office = office
        self.rows = {}
        self.button = ttk.Button(parent, text="Permisos (0)", command=self.open)
        self.button.pack(side="left", padx=3)
        office.root.bind("<Alt-p>", lambda _: self.open())
        win = self.window = tk.Toplevel(office.root)
        win.withdraw()
        win.title("Permisos de un uso")
        win.geometry("680x500")
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda _: self.close())
        self.heading = ttk.Label(win, wraplength=630, padding=8)
        self.heading.pack(fill="x")
        box = ttk.Frame(win)
        box.pack(fill="x")
        self.tree = ttk.Treeview(box, show="tree", height=4, selectmode="browse")
        scroll = ttk.Scrollbar(box, command=self.tree.yview, takefocus=False)
        scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(fill="x", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.detail())
        self.tree.bind("<Return>", lambda _: self.tree.selection_set(self.tree.focus())
                       if self.tree.focus() else None)
        self.text = text_area(win)
        self.actions = []
        for name, approve in (("Rechazar", False), ("Aprobar una vez", True)):
            button = ttk.Button(win, text=name, command=lambda a=approve: self.decide(a))
            button.pack(side="left", padx=8, pady=8)
            self.actions.append(button)
        self.detail()

    def open(self):
        self.heading.configure(text=str(self.office.project or "Selecciona una carpeta"))
        self.window.deiconify()
        self.window.lift()
        self.tree.focus_set()
        if not self.selected() and self.tree.focus():
            self.tree.selection_set(self.tree.focus())

    def close(self):
        self.window.withdraw()
        self.button.focus_set()

    def update(self, rows):
        current = self.tree.selection()
        self.rows = {r["id"]: r for r in rows}
        count = sum(r["status"] == "pending" for r in rows)
        self.button.configure(text=f"Permisos ({count})")
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            title = f"{row['status']} · {row['agent']} · {row['operation']} · {row['id'][:8]}"
            self.tree.insert("", "end", iid=row["id"], text=title)
        if current and current[0] in self.rows:
            self.tree.selection_set(current[0])
            self.tree.focus(current[0])
            self.tree.see(current[0])
        elif rows:
            self.tree.focus(rows[0]["id"])
            self.tree.see(rows[0]["id"])
        self.detail()

    def selected(self):
        selection = self.tree.selection()
        return self.rows.get(selection[0]) if selection else None

    def detail(self):
        row = self.selected()
        content = "Selecciona una solicitud para revisar su alcance."
        if row:
            expires = datetime.fromtimestamp(row["expires_at"], timezone.utc)
            content = (
                f"Tarea {row['job_id']} · Turno {row.get('task_id') or '—'} · {row['turn']}\n"
                f"{row['operation']} ({row['category']}) · {row['status']}\n"
                f"Destino: {row['target']}\nArgumentos: {json.dumps(row['arguments'])}\n"
                f"Motivo: {row['reason']}\nCaduca: {expires:%Y-%m-%d %H:%M:%S} UTC\n"
                f"ID: {row['id']}\nResultado: {row['result'] or '—'}"
            )
        replace(self.text, content, True)
        self.controls()

    def controls(self):
        row = self.selected()
        enabled = row and row["status"] == "pending" and not self.office.pending
        for button in self.actions:
            button.state(["!disabled" if enabled else "disabled"])

    def decide(self, approve):
        row = self.selected()
        if row and row["status"] == "pending" and not self.office.pending:
            self.tree.focus_set()
            self.office.submit("permission", service.decide_permission,
                               self.office.project, row["id"], approve)


class Office:
    def __init__(self, root):
        self.root = root
        self.viewer = Bridge()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.project = self.job = self.pending = None
        self.poll_error = False
        self.check = None
        self.ids = []
        self.quick = tk.BooleanVar()
        self.plan = tk.BooleanVar(value=True)
        self.list_mode = tk.BooleanVar()
        self.query = tk.StringVar()
        root.title("ProyectoUltra · Oficina de proyectos")
        root.geometry("1180x720")
        root.minsize(960, 590)
        root.configure(background=WOOD)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background=WOOD, foreground=PAPER, font=("DejaVu Sans", 10))
        style.configure("Title.TLabel", foreground=BRASS, font=("DejaVu Serif", 15, "bold"))
        style.configure("TButton", background=BRASS, foreground=INK, padding=6)
        style.map("TButton", background=[("disabled", WOOD), ("focus", PAPER), ("active", PAPER)],
                  foreground=[("disabled", "#c6b9aa"), ("!disabled", INK)])
        style.map("TCheckbutton", background=[("focus", GREEN), ("active", GREEN)],
                  foreground=[("focus", BRASS), ("active", PAPER)])
        for item in ("TEntry", "TCombobox", "Treeview"):
            style.configure(item, foreground=INK, fieldbackground=PAPER, background=PAPER)
            style.map(item, bordercolor=[("focus", BRASS)], fieldbackground=[("readonly", PAPER)],
                      foreground=[("readonly", INK), ("selected", PAPER)], background=[("selected", GREEN)])
        style.configure("Treeview", rowheight=26)
        style.map("Treeview", background=[("selected", "focus", GREEN), ("selected", WOOD)],
                  bordercolor=[("focus", BRASS)])
        top = ttk.Frame(root, padding=12)
        top.pack(fill="x")
        top.columnconfigure(1, weight=1)
        self.folder = ttk.Button(top, text="Carpeta…", underline=0, command=self.choose)
        self.folder.grid(row=0, column=0, sticky="ew")
        self.path = ttk.Entry(top, state="readonly")
        self.path.grid(row=0, column=1, sticky="ew", padx=8)
        self.tasks = ttk.Combobox(top, state="readonly", width=36)
        self.tasks.set("Historial de tareas")
        self.tasks.grid(row=0, column=2, columnspan=2, sticky="ew")
        self.tasks.bind("<<ComboboxSelected>>", lambda _: self.select())
        ttk.Button(top, text="Actualizar F5", command=self.reload).grid(row=0, column=4)
        ttk.Label(top, text="Objetivo", underline=0).grid(row=1, column=0)
        self.objective = ttk.Entry(top)
        self.objective.grid(row=1, column=1, sticky="ew", padx=8, pady=12)
        ttk.Checkbutton(top, text="Rápido", variable=self.quick).grid(row=1, column=2)
        ttk.Checkbutton(top, text="Aprobar antes de editar", variable=self.plan).grid(row=1, column=3)
        self.start = ttk.Button(top, text="Iniciar", command=lambda: self.run("start"))
        self.start.grid(row=1, column=4, sticky="ew")
        self.status = ttk.Label(top, foreground=BRASS)
        self.status.grid(row=2, columnspan=5, sticky="w")

        body = ttk.Frame(root, padding=(12, 0))
        body.pack(expand=True, fill="both")
        body.rowconfigure(0, weight=1)
        left, center, right = [ttk.Frame(body) for _ in range(3)]
        for i, (panel, size, weight) in enumerate(zip((left, center, right), (245, 350, 330), (1, 3, 2))):
            body.columnconfigure(i, minsize=size, weight=weight)
            panel.grid(row=0, column=i, sticky="nsew")
        ttk.Label(left, text="Departamentos", style="Title.TLabel").pack(anchor="w", pady=6)
        self.description = ttk.Label(left, wraplength=230, justify="left")
        self.description.pack(side="bottom", fill="x", pady=6)
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse", height=6)
        self.tree.column("#0", width=205, minwidth=100)
        scroll = ttk.Scrollbar(left, command=self.tree.yview, takefocus=False)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(expand=True, fill="both")
        self.tree.tag_configure("working", foreground=INK, background=BRASS)
        for key, team in SPECIALISTS.items():
            self.tree.insert("", "end", key, text=views.DEPARTMENTS[key])
            for member in team:
                self.tree.insert(key, "end", member, text=member.replace("_", " ").capitalize())
        self.tree.bind("<<TreeviewSelect>>", self.describe)
        self.tree.focus(next(iter(SPECIALISTS)))
        self.tree.selection_set(self.tree.focus())

        bar = ttk.Frame(center)
        bar.pack(fill="x", padx=10, pady=6)
        ttk.Label(bar, text="Mesa circular", style="Title.TLabel").pack(side="left")
        ttk.Checkbutton(bar, text="Lista", variable=self.list_mode, command=self.toggle).pack(side="right")
        ttk.Button(bar, text="3D", width=4, command=self.open_viewer).pack(side="right", padx=4)
        root.bind("<Alt-3>", lambda _: self.open_viewer())
        self.canvas = tk.Canvas(center, background=GREEN, highlightthickness=0, width=1, height=1)
        self.canvas.pack(fill="both", expand=True, padx=10)
        self.canvas.bind("<Configure>", lambda _: views.draw_table(self.canvas, self.job))
        self.canvas.bind("<Button-1>", self.seat)
        self.agenda = ttk.Frame(center)
        self.turns = text_area(self.agenda)
        ttk.Label(right, text="Libro de actas", style="Title.TLabel").pack(anchor="w", pady=6)
        search = ttk.Frame(right)
        search.pack(fill="x", pady=(0, 6))
        ttk.Label(search, text="Filtrar", underline=0).pack(side="left")
        self.filter = ttk.Entry(search, textvariable=self.query)
        self.filter.pack(side="left", fill="x", expand=True, padx=6)
        self.reports = text_area(right)
        self.query.trace_add("write", lambda *_: self.read(True))

        foot = ttk.Frame(root, padding=12)
        foot.pack(fill="x")
        self.message = ttk.Label(foot, wraplength=900, foreground=BRASS)
        self.message.pack(anchor="w", pady=(0, 6))
        self.block_choice = ttk.Combobox(foot, state="readonly", width=25)
        self.block_choice.bind("<<ComboboxSelected>>", lambda _: self.select_block())
        self.note_label = ttk.Label(foot, text="Aclaración")
        self.note_label.pack(side="left")
        self.note = ttk.Entry(foot)
        self.note.pack(side="left", expand=True, fill="x", padx=8)
        self.buttons = {}
        for key, name in (("pause", "Pausar"), ("resume", "Reanudar"), ("approve", "Aprobar plan")):
            button = ttk.Button(foot, text=name, command=lambda k=key: self.run(k))
            button.pack(side="left", padx=3)
            self.buttons[key] = button
        self.permissions = PermissionPanel(self, foot)
        root.bind("<Alt-c>", lambda _: self.choose())
        root.bind("<Alt-o>", lambda _: self.objective.focus_set())
        root.bind("<Alt-f>", lambda _: self.filter.focus_set())
        root.bind("<F5>", lambda _: self.reload())
        root.bind_class("TButton", "<Return>", lambda e: e.widget.invoke())
        self.folder.focus_set()
        self.show(None, True)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.timer = root.after(500, self.poll)

    def open_viewer(self):
        try:
            self.viewer.open(self.job)
        except OSError:
            self.viewer.close()
            self.message.configure(text="No se pudo abrir el visor 3D.")

    def close(self):
        self.viewer.close()
        self.root.after_cancel(self.timer)
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()

    def describe(self, _):
        key = self.tree.focus()
        if key in SPECIALISTS:
            description = views.HEADS[key] + f" · {len(SPECIALISTS[key])} especialistas"
        else:
            description = SPECIALISTS[self.tree.parent(key)][key]
        self.description.configure(text=description)

    def seat(self, event):
        for tag in self.canvas.gettags("current"):
            if tag.startswith("seat_"):
                key = tag[5:]
                self.tree.item(key, open=True)
                self.tree.focus(key)
                self.tree.selection_set(key)
                self.tree.see(key)
                self.tree.focus_set()

    def toggle(self):
        self.canvas.pack_forget()
        self.agenda.pack_forget()
        widget = self.agenda if self.list_mode.get() else self.canvas
        widget.pack(fill="both", expand=True, padx=10)

    def read(self, reset):
        replace(self.reports, views.journal(self.job, self.query.get()), reset)

    def show(self, job, reset=False):
        new_plan = (job and job.get("awaiting_approval")
                    and not (self.job and self.job.get("awaiting_approval")))
        previous = self.job
        self.job = job
        if job and job.get("selection_required"):
            choices = job["resume_tasks"]
            self.block_choice.configure(values=choices)
            if (reset or not previous or previous["id"] != job["id"]
                    or previous.get("resume_tasks") != choices
                    or self.block_choice.get() not in choices):
                self.block_choice.set("")
                self.note.delete(0, "end")
            self.block_choice.pack(side="left", before=self.note_label, padx=4)
        else:
            self.block_choice.pack_forget()
            self.block_choice.set("")
            if previous and previous.get("selection_required"):
                self.note.delete(0, "end")
        self.viewer.publish(job)
        self.poll_error = False
        if reset:
            self.note.delete(0, "end")
            self.query.set("")
        self.status.configure(text=views.progress(job))
        warning = ""
        if job and job.get("selection_required"):
            warning = "Selecciona el turno bloqueado antes de escribir la aclaración."
        elif job and job.get("resume_task"):
            selected = next(task for task in job["tasks"] if task["id"] == job["resume_task"])
            message = selected.get("message") or job.get("error") or ""
            warning = f'Turno {selected["id"]} · ' + " ".join(message.split())[:125]
            if selected.get("reason") in ("decision", "invalid_response"):
                warning = "Escribe una aclaración. " + warning
        elif job and job.get("error"):
            warning = " ".join(job["error"].split())[:125]
            if job["status"] in ("failed", "paused", "blocked"):
                warning = "Revisa posibles ediciones parciales. " + warning
        elif job and job.get("awaiting_approval"):
            warning = "Consulta el plan en las actas antes de autorizar cambios."
        self.message.configure(text=warning or "Alt+C carpeta    Alt+O objetivo    Alt+F filtrar    Tab cambiar de control    Flechas explorar equipos")
        turn = views.active(job)
        role = turn.split("/")[0] if turn else None
        worker = views.PHASE_HEADS.get(role, role)
        for head, team in SPECIALISTS.items():
            for key in (head, *team):
                self.tree.item(key, tags=("working",) if key == worker else ())
        if worker and self.tree.exists(worker):
            self.tree.see(worker)
        views.draw_table(self.canvas, job)
        replace(self.turns, views.agenda(job), True)
        self.read(reset or new_plan)
        self.controls()

    def select_block(self):
        self.note.delete(0, "end")
        chosen = self.block_choice.get()
        if self.job and chosen in self.job.get("resume_tasks", []):
            task = next(t for t in self.job["tasks"] if t["id"] == chosen)
            detail = " ".join((task.get("message") or task["turn"]).split())[:125]
            self.message.configure(text=f"Turno {chosen} · {detail}")
            replace(self.turns, views.agenda(dict(self.job, resume_task=chosen)), True)
        self.controls()

    def controls(self):
        self.permissions.controls()
        free = self.pending is None
        self.block_choice.state(["!disabled" if free else "disabled"])
        needs_choice = self.job and self.job.get("selection_required")
        selected = not needs_choice or self.block_choice.get() in self.job["resume_tasks"]
        self.folder.state(["!disabled" if free else "disabled"])
        self.tasks.state(["!disabled" if free and self.ids else "disabled"])
        for entry in (self.note, self.objective):
            entry.state(["!disabled" if free else "disabled"])
        running = self.job and self.job["status"] == "running"
        self.start.state(["!disabled" if free and self.project and not running else "disabled"])
        for key, button in self.buttons.items():
            enabled = free and views.action(self.job) == key and (key != "resume" or selected)
            button.state(["!disabled" if enabled else "disabled"])

    def choose(self):
        if self.pending:
            return
        path = filedialog.askdirectory(parent=self.root, mustexist=True)
        if path:
            self.permissions.close()
            self.permissions.update([])
            self.project = None
            self.ids = []
            self.tasks.set("Sin tareas")
            self.tasks.configure(values=())
            self.path.configure(state="normal")
            self.path.delete(0, "end")
            self.path.insert(0, path)
            self.path.configure(state="readonly")
            self.show(None, True)
            self.submit("open", load_project, path)

    def reload(self):
        if self.project and not self.pending:
            self.submit("open", load_project, self.project)

    def select(self):
        if not self.pending and self.tasks.current() >= 0:
            self.viewer.publish(None)
            self.submit("select", service.inspect, self.project, self.ids[self.tasks.current()])

    def run(self, key):
        if self.pending or not self.project:
            return
        if key == "start":
            goal = self.objective.get().strip()
            if not goal:
                self.message.configure(text="Escribe un objetivo concreto.")
                self.objective.focus_set()
                return
            self.submit(key, service.start, self.project, goal, quick=self.quick.get(), plan=self.plan.get())
        elif key == views.action(self.job):
            args = self.project, self.job["id"]
            if key == "pause":
                self.submit(key, service.pause, *args)
            else:
                task_id = self.job.get("resume_task") if key == "resume" else None
                if key == "resume" and self.job.get("selection_required"):
                    task_id = self.block_choice.get()
                    if task_id not in self.job["resume_tasks"]:
                        self.block_choice.focus_set()
                        return
                note = self.note.get().strip() or None
                if task_id in self.job.get("note_required", []) and not note:
                    self.message.configure(text="Escribe una aclaración para el turno seleccionado.")
                    self.note.focus_set()
                    return
                self.submit(key, service.resume, *args, approve=key == "approve",
                            note=note, task_id=task_id)

    def submit(self, key, function, *args, **kwargs):
        self.check = None
        self.pending = key, self.pool.submit(function, *args, **kwargs)
        self.controls()
        self.root.after(25, self.finish)

    def finish(self):
        key, future = self.pending
        if not future.done():
            self.root.after(25, self.finish)
            return
        self.pending = None
        try:
            result = future.result()
            if key == "permission":
                self.permissions.update([result if r["id"] == result["id"] else r
                                         for r in self.permissions.rows.values()])
                self.controls()
                return
            if key == "open":
                self.project, jobs, result = result
                self.ids = [item["id"] for item in jobs]
                self.tasks.configure(values=[task_name(item) for item in jobs])
            if result:
                if result["id"] not in self.ids:
                    self.ids.insert(0, result["id"])
                    self.tasks.configure(values=(task_name(result), *self.tasks["values"]))
                self.tasks.current(self.ids.index(result["id"]))
            same_job = self.job and result and self.job["id"] == result["id"]
            self.show(result, reset=not same_job or key in ("resume", "approve"))
            if key == "open":
                self.permissions.heading.configure(text=str(self.project))
                self.objective.focus_set()
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            if key == "permission":
                self.permissions.update([])
                self.permissions.heading.configure(text=str(error)[:180])
            if key == "select":
                self.viewer.publish(self.job)
            if self.job:
                self.tasks.current(self.ids.index(self.job["id"]))
            self.message.configure(text=str(error)[:180])
            self.controls()

    def poll(self):
        warning = self.viewer.flush()
        if warning:
            self.message.configure(text=warning)
        if self.project and not self.pending and self.check is None:
            self.check = self.pool.submit(poll_project, self.project, self.job and self.job["id"])
            self.root.after(20, self.finish_poll)
        self.timer = self.root.after(500, self.poll)

    def finish_poll(self):
        if self.check is None:
            return
        future = self.check
        if not future.done():
            self.root.after(20, self.finish_poll)
            return
        self.check = None
        try:
            job, rows = future.result()
            if rows != list(self.permissions.rows.values()):
                self.permissions.update(rows)
            if self.poll_error or job != self.job:
                self.show(job)
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            self.permissions.update([])
            self.poll_error = True
            self.message.configure(text=str(error)[:180])


def task_name(job):
    return job["id"] + " · " + " ".join(job["objective"].split())[:48]


def load_project(path):
    project = Path(path).resolve()
    jobs = service.history(project)
    return project, jobs, service.inspect(project) if jobs else None


def main():
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise SystemExit(f"No se pudo abrir la pantalla de Tk: {error}") from None
    Office(root)
    root.mainloop()


if __name__ == "__main__":
    main()
