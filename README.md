# ProyectoUltra

Una oficina de agentes para trabajar en proyectos locales desde la terminal. Dale una carpeta y un objetivo verificable. Ultra coordina las intervenciones de Codex, guarda los informes y permite retomar la tarea desde el último turno terminado. La carpeta puede tener Git o no.

## Empezar

Desde un proyecto de confianza, con `ultra` instalado:

```bash
ultra run . "Corrige el error de redondeo en el total del carrito y añade una prueba de regresión" --quick --background
ultra status
```

También puedes indicar una ruta absoluta desde otra carpeta. Para ver la propuesta antes de autorizar ediciones:

```bash
ultra run "$HOME/Trabajo/Mi proyecto" "Añade paginación a la lista de pedidos y prueba los límites" --plan
ultra status "$HOME/Trabajo/Mi proyecto" --all
ultra resume "$HOME/Trabajo/Mi proyecto" --note "Mantén el tamaño de página en 25" -b
```

El primer comando del segundo ejemplo convoca la mesa completa. Si prefieres revisar un plan breve, combina `--quick --plan`. **Sin `--plan`, Ultra pasa directamente de la planificación a la edición.**

## Instalar en Linux

Usa Python 3.10 o posterior, GNU `env` y Codex CLI con sesión iniciada. El programa utiliza la biblioteca estándar de Python. Se probó con Codex CLI 0.177.4.

Desde la raíz de este repositorio:

```bash
codex --version
codex login status
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/bin/ultra" "$HOME/.local/bin/ultra"
ultra --help
```

Incluye `~/.local/bin` en tu `PATH`. El enlace apunta al clon, así que las actualizaciones se aplican en la siguiente ejecución. También puedes usar `./bin/ultra` sin crear el enlace. Si falta la sesión, ejecuta `codex login`.

## Cómo se reparte el trabajo

| Modo | Intervenciones de Codex antes de correcciones |
| --- | --- |
| `--quick` | 3. Plan, implementación y revisión independiente. |
| Completo, predeterminado | 17 a 20. Dirección, hasta tres especialistas, dos rondas de seis jefes, acuerdo, implementación, revisión y cierre. |

El director elige entre [22 perfiles de especialista](ultra/office.py) según el objetivo. Los jefes de planificación, análisis, diseño, implementación, pruebas y mantenimiento participan en igualdad. Cada uno propone una solución con la misma información inicial. En la segunda ronda todos reciben las seis propuestas y responden a sus compañeros. El director consolida los acuerdos y explica qué hacer con las discrepancias.

Los turnos se ejecutan en serie, cada uno en un proceso independiente de `codex exec`. Los especialistas de implementación intervienen después del acuerdo. Solo ellos y el responsable de ejecutar el plan reciben `workspace-write`. Los demás usan `read-only`. El revisor puede devolver observaciones concretas a implementación antes de aprobar la entrega. Los perfiles definen tareas e instrucciones. Por ejemplo, el perfil de interfaz describe el diseño, sin crear por sí mismo un archivo de Figma.

## Seguimiento y recuperación

Desde la carpeta del proyecto, o añadiendo su ruta tras el subcomando:

| Comando | Función |
| --- | --- |
| `ultra status` | Estado, turno pendiente y último informe. |
| `ultra status --all` | Informes de todos los turnos completados. |
| `ultra status --json` | Registro completo para otras herramientas. |
| `ultra stop` | Solicita una pausa e interrumpe la intervención en curso. En primer plano también sirve Ctrl+C. |
| `ultra resume -b` | Reanuda en segundo plano. Si el plan está listo, da permiso para editar. |
| `ultra history` | Identificadores, fechas en UTC, estados y objetivos del proyecto. |
| `ultra resume --id 123 --note "Usa SQLite"` | Retoma una tarea anterior y aclara una decisión. Sustituye 123 por el identificador real. También puedes consultar `status --id 123`. |

`-b` o `--background` deja un proceso independiente de la terminal. Puedes cerrar la terminal y consultar el progreso después. El PC debe permanecer encendido, con la sesión disponible y conexión al servicio. Tras un reinicio usa `ultra resume`. No hay un servicio que arranque al encender el PC ni una tarea que explore otras carpetas.

- `running` indica que la tarea está en curso. Solo se permite una tarea activa por ruta canónica. Evita iniciar trabajos solapados en subdirectorios del mismo proyecto.
- `paused` indica que el proceso se interrumpió o espera aprobación. Si se interrumpió una edición, inspecciona los cambios parciales antes de reanudar. El último turno sin guardar se vuelve a ejecutar.
- `blocked` indica que falta una decisión o que se agotaron las correcciones. Consulta el informe y aporta instrucciones con `resume --note`.
- `failed` indica un error de ejecución. Corrige la causa y reanuda. Tanto `run` como `resume` admiten `--model` y `--timeout` en segundos por turno, con 900 segundos por defecto.
- `completed` indica que el revisor aprobó el trabajo y se terminaron los turnos previstos. Comprueba las pruebas y el cambio antes de publicarlo.

`run --retries N` fija de 0 a 5 correcciones automáticas por ejecución, con una por defecto. Cada corrección implica dos intervenciones adicionales. Al reanudar se renueva ese límite. En segundo plano la salida del lanzador confirma el arranque, consulta `status` para conocer el resultado.

## Datos y alcance

- Utiliza solo proyectos de confianza. El agente de implementación puede modificar archivos y ejecutar pruebas locales. Guarda tus cambios antes de empezar. Ultra no crea copias de seguridad ni revierte los archivos al pausar.
- Codex usa tu cuenta y consume su cuota. El objetivo y el contexto que consulte pueden enviarse al servicio. Evita secretos y datos sensibles en los encargos. El modo de solo lectura limita escrituras, pero no garantiza confidencialidad.
- Cada turno usa `--ephemeral`, `--ignore-user-config` y `--skip-git-repo-check`. Ultra pide a los agentes que preserven cambios ajenos y eviten commits, publicaciones, despliegues y mensajes. El motor no ejecuta un push automático en los proyectos conectados.
- El historial contiene objetivos, aclaraciones e informes en texto plano. Se guarda por ruta canónica en `${XDG_STATE_HOME:-$HOME/.local/state}/proyectoultra/`, fuera del proyecto. Si mueves la carpeta, Ultra verá otra ruta. La raíz del sistema y tu carpeta personal completa se rechazan como proyectos.

## Pruebas

Desde la raíz del repositorio, ejecuta `python3 -m unittest discover -v`. La suite usa directorios temporales y un doble local de Codex. Cubre el flujo completo, los permisos, la discusión en dos rondas, los límites de corrección, el modo de solo planificación, la pausa y la recuperación sin consumir cuota.
