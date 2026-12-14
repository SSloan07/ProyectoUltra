"""Etiquetas públicas. El texto privado solo selecciona opciones de un catálogo."""

import re
import unicodedata
from zoneinfo import ZoneInfo

from . import office
from .views import DEPARTMENTS as HEAD_LABELS, OWNERS


BOGOTA = ZoneInfo("America/Bogota")
DEPARTMENTS = {**HEAD_LABELS, "direccion": "Dirección"}
ROLES = {
    **office.HEADS,
    "director": "Director general",
    "rapido": "Planificador de turno rápido",
    "acuerdo": "Coordinador de la mesa",
    "ejecucion": "Responsable de implementación",
    "revision": "Revisor de calidad",
    "cierre": "Responsable de entrega",
    "descomponedor": "Planificador de tareas",
    "specs": "Especialista en especificaciones",
    "investigador": "Investigador",
    "matematico": "Matemático",
    "practico": "Analista de alcance",
    "perfeccionista": "Analista de requisitos",
    "diagramador": "Diagramador",
    "base_datos": "Arquitecto de datos",
    "interfaz": "Diseñador de interfaces",
    "componentes": "Diseñador de componentes",
    "seguridad": "Arquitecto de seguridad",
    "negocio": "Analista de negocio",
    "backend": "Desarrollador de servidor",
    "frontend": "Desarrollador de interfaz",
    "proteccion": "Especialista en protección",
    "datos": "Desarrollador de datos",
    "problematico": "Especialista en casos límite",
    "devops": "Especialista en integración continua",
    "lector": "Analista de estado",
    "visionario": "Analista de escenarios",
    "analista": "Analista de mantenimiento",
    "animado": "Especialista en mejoras",
}


def department(role):
    if role in office.HEADS:
        return role
    return OWNERS.get(role, "direccion")


# Cada entrada requiere al menos una coincidencia por grupo. Los títulos
# específicos preceden a los generales. Nunca se copian palabras del objetivo.
_INTENTS = (
    ("Configurar el modo persistente", "modo", "persistente"),
    ("Integrar Notion", "notion"),
    ("Mejorar el realismo de la oficina 3D", "3d", "realista realismo visual detalles"),
    ("Crear la oficina 3D interactiva", "3d", "interactiva interactivo interactuar"),
    ("Oficina 3D", "3d", "oficina visor escena godot"),
    ("Verificar la autonomía", "autonomia", "revision verifica verificar valida validar"),
    ("Mejorar la autonomía", "autonomia autonomo autonoma"),
    ("Configurar permisos", "permisos permiso autorizacion permissions"),
    ("Crear interfaz de escritorio", "interfaz aplicacion app gui", "escritorio desktop tkinter oficina"),
    ("Actualizar la documentación", "readme documentacion documenta documentar documentation docs"),
    ("Crear un tablero Kanban", "kanban"),
    ("Diseñar el panel de indicadores", "dashboard indicadores metricas"),
    ("Implementar la recuperación", "reintentos recuperacion reanudacion"),
    ("Corregir errores", "corrige corregir reparar solucionar fix debug"),
    ("Automatizar las pruebas", "pruebas tests pytest unittest testing"),
    ("Optimizar el rendimiento", "rendimiento performance optimizar optimiza"),
    ("Actualizar dependencias", "dependencias dependencies"),
    ("Configurar la integración continua", "ci pipelines"),
    ("Configurar el acceso", "login autenticacion sesion authentication"),
    ("Actualizar la base de datos", "sql postgresql sqlite mysql migraciones"),
    ("Actualizar la base de datos", "base", "datos"),
    ("Desarrollar la API", "api endpoints endpoint"),
    ("Crear una interfaz web", "web sitio frontend pagina"),
    ("Diseñar la interfaz", "interfaz gui"),
    ("Revisar el código", "revisar revisa review audita auditar"),
    ("Refactorizar el código", "refactoriza refactorizar refactor"),
    ("Analizar datos", "datos data"),
)
_MONTHS = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def title(objective, created):
    # No confundir una URL, dirección de correo o ruta con el encargo.
    text = " ".join(word for word in (objective or "").split()
                    if not any(c in word for c in ("/", "\\", "@")))
    normalized = unicodedata.normalize("NFKD", text.casefold())
    words = set(re.findall(r"\w+", "".join(c for c in normalized if not unicodedata.combining(c))))
    for label, *groups in _INTENTS:
        if all(not words.isdisjoint(group.split()) for group in groups):
            return label
    if created is None:
        return "Trabajo sin fecha"
    date = created.astimezone(BOGOTA)
    return f"Trabajo del {date.day} {_MONTHS[date.month - 1]} {date:%Y · %H:%M}"
