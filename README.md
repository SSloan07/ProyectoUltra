# ProyectoUltra

Una oficina de agentes para trabajar en proyectos locales desde el navegador, la terminal o el escritorio. Dale una carpeta y un objetivo verificable. Ultra coordina las intervenciones de Codex, guarda los informes y permite retomar la tarea desde el último turno terminado. La carpeta puede tener Git o no.

## Oficina en el navegador

Elige la carpeta en la que trabajarán los agentes. Puede ser un proyecto nuevo. Si ya estás en su raíz, usa `ultra oficina .`.

```bash
ultra oficina /ruta/al/proyecto
```

Abre [la oficina local](http://127.0.0.1:8765/) o [entra en Planificación en 3D](http://127.0.0.1:8765/#visita/planificacion). Si acabas de clonar el repositorio, [compila el recorrido con Godot](godot/README.md#compilar-en-linux) para habilitar la segunda opción. Las fichas y conversaciones también funcionan sin el motor 3D.

![Entrada al despacho de Planificación en Godot](docs/oficina.jpg)

La dirección predeterminada solo se abre en el equipo donde se ejecuta Ultra. Para elegir otro puerto añade `--port 8766`. Usa Ctrl+C para detener el servidor. La oficina consulta los registros cada cinco segundos mientras la pestaña está visible.

### Elegir la carpeta de trabajo

La franja verde muestra la carpeta activa. Pulsa **Cambiar carpeta** en la cabecera o en el formulario de Rafael. Puedes abrir subcarpetas con un clic, subir de nivel con **↑** o pegar una ruta absoluta y pulsar **Abrir**. Con el teclado usa las flechas e Intro para explorar y Escape para cancelar.

Comprueba la ruta completa y pulsa **Usar esta carpeta**. La selección se comparte entre las pestañas de la misma oficina hasta que cierres el servidor. Los encargos en curso siguen en su carpeta original. Cada proyecto conserva su propio historial, incluso si dos carpetas tienen el mismo nombre.

Al cambiar de proyecto se limpian las conversaciones y se invalidan las confirmaciones anteriores. Si eliges la carpeta desde el borrador de Rafael o su pantalla de revisión, esa pestaña conserva el objetivo y los límites para que vuelvas a revisarlos. El cambio de carpeta por sí solo no inicia ningún encargo nuevo.

### Encargar trabajo persistente a Rafael

1. Entra en [Dirección](http://127.0.0.1:8765/#sala/direccion) y pulsa **Hablar** junto a **Rafael Ocampo**. En el [despacho 3D](http://127.0.0.1:8765/#visita/direccion) puedes pulsar **E** al mirarlo o elegirlo en **Equipo**.
2. Si ya hablaste del objetivo con Rafael, escribe **«Inicia este encargo»** en **Oficina local** o **Conversar con Codex**. También puedes pulsar **Preparar encargo** en el chat de Codex. Se abre un borrador editable con tu mensaje, sin incorporar las respuestas del modelo ni gastar otra consulta. Si no hay mensaje previo, escribe el objetivo en el formulario.
3. Revisa el proyecto, el objetivo y los límites. **Ajustar** permite cambiarlos y pedir aprobación antes de editar. Solo **Activar modo persistente** inicia este encargo. El borrador se prepara localmente, caduca a los cinco minutos y permite una sola confirmación.
4. Pregunta «¿Cómo va el modo persistente?» o pulsa **Modo persistente**. Verás el turno, el consumo y la hora límite de Bogotá. Puedes **Pausar encargo** y **Reanudar encargo**. Las aclaraciones, la aprobación del plan y los permisos especiales se resuelven en la aplicación de escritorio o la terminal. La campana y el tablero muestran las decisiones pendientes. Si ya autorizaste y ejecutas la sincronización con Notion, también se reflejan en su resumen.

También puedes empezar con una sola frase, por ejemplo «Rafael, activa el modo persistente durante dos horas para corregir el carrito y comprobar las pruebas». Para crear un borrador vacío, escribe «Inicia un encargo nuevo».

Rafael organiza un equipo de hasta tres especialistas, implementación y revisión. Si la revisión pide cambios, el director recibe las observaciones y replantea el trabajo. La primera revisión satisfactoria cierra el encargo. Ultra también se detiene ante dos revisiones consecutivas sin ediciones o si se repite la misma objeción literal.

- **Presupuesto.** Por defecto son 120 minutos y 18 turnos. Puedes ajustar de 1 a 1440 minutos y de 3 a 60 turnos. Cada intento de Codex cuenta, incluidos reintentos e interrupciones. El contador mide llamadas, y el consumo de tokens de cada llamada puede variar. Se reservan turnos para implementar y revisar. Las pausas cuentan para el plazo y reanudar conserva ambos límites.
- **Continuidad.** Al confirmar, el coordinador se ejecuta en segundo plano. Puedes cerrar la pestaña o detener el servidor. Si el PC se apaga, el trabajo se interrumpe. Vuelve a ejecutar `ultra oficina` con la misma carpeta para recuperar el último encargo persistente dentro del plazo. Con el servidor abierto se comprueba cada diez segundos si se perdió el proceso. Se permiten dos recuperaciones automáticas. Una pausa manual, una decisión pendiente, un permiso pendiente al detectar el corte o una publicación incierta requieren intervención.
- **Privacidad.** La conversación opcional con Codex y la activación usan canales separados. La orden queda vinculada a la carpeta mostrada al revisar el encargo. La ruta se consulta localmente y se excluye del tablero público, al igual que el objetivo y los informes completos. Solo confirma en proyectos de confianza, pues el encargo consume cuota y puede modificar archivos. `ultra oficina . --sin-codex` deja esta oficina en modo de consulta y desactiva el inicio y la recuperación desde ese servidor. Los trabajadores ya lanzados siguen activos hasta que terminen o los pauses.

También puedes iniciarlo desde la raíz del proyecto con el mismo presupuesto.

```bash
ultra run . "Corrige el carrito y verifica las pruebas" --persistent --minutes 120 --max-turns 18 -b
ultra status . --all
```

### Recorrido e indicadores

- **Oficina** abre seis salas ilustradas de los años veinte. Entra en un departamento para ver su equipo, encargos y actividad. Pulsa un rol para ver sus turnos. **Dirección** reúne los roles de coordinación.
- **Recorrer en 3D** abre el despacho a pie. Camina con **WASD** o las flechas y arrastra para mirar. Haz clic en un personaje o apunta y pulsa **E**. **Equipo** da acceso directo a todos los presentes. El selector de sala incluye los seis departamentos y Dirección.
- En el botón **?** puedes comprobar los FPS y la resolución de la escena. La [calidad gráfica](godot/README.md#calidad-gráfica) empieza en **Automática**. Elige **Ahorro** para reducir el consumo o **Detalle** para ver mejor las telas, las lámparas y los rostros de cerca.
- **El reloj** muestra el balance de la semana. **El tablón** de la pared derecha reúne los encargos en los que participó la sala. **Plano** o **M** permiten pasar a la maqueta. **Inicio** devuelve la cámara a la entrada.
- **Kanban** agrupa por estado y asigna cada encargo al departamento actual o al último que intervino. **Actividad** incluye todos los departamentos que participaron. Ambas vistas permiten filtrar.
- **La campana** separa las decisiones pendientes de los bloqueos técnicos. Los indicadores semanales muestran la base de cada porcentaje al pulsarlos. **N/D** indica que faltan datos.
- **Guardar balance** descarga una imagen del resumen semanal para consultarla sin conexión. Abre los indicadores del pie de la oficina y pulsa el botón. El navegador prepara el PNG en el equipo y, si no puede convertirlo, ofrece el SVG. Incluye fecha y hora de Bogotá, decisiones, entregas y porcentajes. No contiene nombres de encargos ni informes.

### Preguntar a un agente

Cada uno de los 34 roles de Ultra tiene un nombre de ficción. El indicador de turno y las respuestas sobre su trabajo proceden de los registros reales del proyecto. Los movimientos de los personajes son parte de la ambientación.

1. Entra en **Equipo** y pulsa **Hablar** o elige un personaje en la sala 3D. La conversación empieza siempre en **Oficina local**. Pregunta «¿Qué hiciste hoy?», «¿En qué trabajas?» o «¿Necesitas algo de mí?». Puedes abrir la ficha de su encargo sin cerrar la charla.
2. Las consultas locales reconocen preguntas sobre funciones, turnos, equipo y bloqueos. Si la pregunta queda fuera de estas categorías, la oficina propone opciones. Recorrer las salas, hablar en local y cambiar de modo no consumen cuota de Codex.
3. Para una conversación abierta por texto, elige **Conversar con Codex**, escribe y pulsa **Enviar a Codex**. Cada envío usa tu sesión de Codex CLI y puede consumir cuota. El personaje recibe tu mensaje, su resumen público y hasta cuatro intercambios anteriores de Codex con ese mismo personaje. Las respuestas locales, rutas, objetivos e informes originales se excluyen del contexto automático. Evita incluir datos sensibles en tu pregunta.
4. Ultra usa un directorio temporal vacío, un proceso de consulta de solo lectura y un límite de 90 segundos. La charla no inicia una tarea ni concede permisos. Si falla, la interfaz te avisa sin repetir el envío.

La pestaña mantiene hasta 40 intercambios por personaje en memoria. **Borrar charla** limpia ese historial local. Recargar la página borra todas las conversaciones de la pestaña. Para desactivar el envío a Codex desde el servidor usa `ultra oficina . --sin-codex`.

## Oficina opcional en Notion

La integración está desactivada por defecto. La vista previa funciona sin credenciales, escrituras, recuperación de operaciones ni conexión. Desde una instalación de confianza ejecuta `ultra notion-preview /ruta/al/proyecto`. El JSON contiene el contrato público v1. Consulta el [esquema de la fuente](ultra/notion_client.py) y el [cálculo de indicadores](ultra/notion_projection.py).

Para consultar desde el móvil, usa **Tu decisión** como vista inicial y **Semana** para las entregas, los indicadores y los turnos de cada departamento. El sincronizador actualiza filas de la base de datos. Las notas escritas a mano en la página conservan la fecha de su corte. Los títulos se eligen localmente de un catálogo de frases breves. Las claves internas permanecen estables y pueden ocultarse en las vistas.

### Configuración exclusiva del coordinador

1. Después del desarrollo, prepara una fuente de datos vacía y exclusiva para el proyecto. Comparte únicamente ese destino con una integración que pueda leer, insertar y actualizar contenido. El adaptador utiliza la API de Notion con versión `2025-09-03` y el UUID de la fuente de datos, distinto del identificador de la página.
2. El coordinador debe tramitar una autorización explícita con vigencia limitada. El proceso solo lee `${XDG_STATE_HOME:-$HOME/.local/state}/proyectoultra/notion.grant`, fuera del proyecto. Es un archivo regular privado del usuario, sin enlaces, con una única concesión activa por raíz de estado. No forma parte del registro de permisos de un uso. Ultra nunca lo crea ni lo modifica.
3. El formato es un objeto JSON con exactamente los campos de la plantilla siguiente. Los valores de ejemplo mantienen la integración desactivada. `project` corresponde al nombre del directorio de estado del proyecto, calculado mediante SHA-256 de los bytes de la ruta canónica. `destination` requiere el UUID canónico con guiones. Los límites son segundos Unix UTC, con inicio incluido y vencimiento excluido.

```json
{
  "version": 1,
  "enabled": false,
  "project": "SHA256_DE_LA_RUTA_CANONICA",
  "destination": "UUID_DE_LA_FUENTE",
  "operations": ["read", "create", "update"],
  "valid_from": 0,
  "expires_at": 0
}
```

4. El coordinador inyecta `ULTRA_NOTION_TOKEN` desde su gestor de secretos exclusivamente en el proceso de sincronización. Mantén la credencial fuera del repositorio, argumentos, historial de terminal, informes y procesos de agentes. No uses un archivo de configuración del proyecto para autorizar el acceso.
5. Después de la aceptación y autorización, el coordinador puede supervisar `ultra notion-watch /ruta/al/proyecto --destination UUID_DE_LA_FUENTE --interval 60` como proceso independiente. Realiza un ciclo inicial y repite mientras siga autorizado. Cada petición vuelve a comprobar la concesión, también después de obtener la credencial. Guardar un trabajo no espera a Notion. El proceso requiere que exista el directorio de estado del proyecto.

### Suspensión y recuperación

El coordinador puede detener el proceso y revocar la concesión o dejarla vencer. La siguiente comprobación deniega el acceso. Una solicitud ya enviada puede terminar. El contenido publicado y el historial local se conservan. Para reactivar, el coordinador debe comprobar el destino y la vigencia antes de reiniciar el proceso.

`notion-sync.state` y `notion-sync.lock` residen en el directorio privado de estado del proyecto. El primero conserva la última ejecución correcta, claves pendientes, identificadores remotos, huellas, cortes semanales y errores categorizados. El segundo evita ciclos simultáneos. Conserva el registro durante reinicios. Cada ciclo compara las propiedades públicas de las filas remotas con la proyección de Ultra, incluso cuando la huella local permanece igual. Si alguien modifica un estado, una fecha o un indicador gestionado, el siguiente ciclo autorizado restaurará el valor de Ultra en la misma página. Las diferencias de formato equivalentes y los metadatos de Notion no provocan actualizaciones. Mantén intactas las claves de identidad y reserva las propiedades adicionales para anotaciones manuales. Los errores transitorios se reintentan en ciclos posteriores. Si una creación pierde su respuesta, Ultra busca la clave antes de continuar. Si falta, se repite o apunta a otra página, detiene la sincronización. Ante `ambiguous`, el coordinador debe revisar la fuente y el registro, esperar la propagación y reconciliar la clave antes de reanudar. No borres el registro ni repitas una creación a ciegas. Ante `destination` o `schema`, comprueba la fuente exclusiva y sus propiedades. La sincronización no elimina páginas ni cambia destinos automáticamente.

### Verificación local sin Notion

Ejecuta `python3 -B -m unittest tests.test_notion_projection tests.test_notion_sync tests.test_engine tests.test_store tests.test_permissions tests.test_service` en un entorno de pruebas con temporales disponibles. Las pruebas de Notion utilizan datos sintéticos y un transporte simulado. La aceptación remota y la comprobación visual de las vistas requieren una fase posterior autorizada.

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
ultra resume "$HOME/Trabajo/Mi proyecto" --approve-plan --note "Mantén el tamaño de página en 25" -b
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

## Oficina gráfica opcional

Desde la raíz del repositorio, ejecuta `python3 -m ultra.gui`. Necesitas Tkinter y una sesión gráfica. Puedes comprobarlos con `python3 -m tkinter`. La CLI funciona sin Tkinter. Ambas entradas usan los mismos registros y bloqueos. Los registros antiguos se convierten en memoria al leerlos y se actualizan al guardarlos.

1. Elige **Carpeta** (Alt+C), escribe el **Objetivo** (Alt+O) y pulsa **Iniciar**. La opción **Aprobar antes de editar** está marcada inicialmente. Si la desmarcas, se permiten ediciones al terminar la planificación. **Rápido** omite la mesa.
2. Selecciona un puesto para desplegar su departamento o recorre el árbol con las flechas. Usa Tab para cambiar de control y **Lista** para consultar los departamentos y la agenda en texto. La mesa es estática y resalta el departamento del turno activo.
3. El escritorio consulta la tarea seleccionada cada 500 ms. El libro de actas muestra informes guardados al cerrar cada turno. Usa Alt+F para filtrar por agente, ronda o contenido. Las correcciones pueden añadir turnos pendientes.
4. El plan pendiente aparece al principio de las actas incluso con un filtro activo. Revísalo antes de pulsar **Aprobar plan**. Las autorizaciones de un uso se gestionan por separado en **Permisos**. **Pausar** solicita una interrupción. Espera a que figure **En pausa** y revisa posibles ediciones parciales antes de **Reanudar**. Puedes escribir una aclaración para resolver bloqueos.
5. Cerrar la ventana deja la tarea en segundo plano. Abre la misma carpeta o pulsa F5 para actualizar el historial y ver la tarea vigente. Puedes elegir otra por ID y contrastarla con `ultra status PROYECTO --id ID --json`. En la terminal, usa `ultra resume PROYECTO --id ID --approve-plan` para aprobar el plan pendiente. La reanudación sin esa opción conserva la pausa.

### Visor 3D opcional

Desde la raíz del clon instala Pillow en el mismo entorno de Python que usa Tkinter con `python3 -m pip install "Pillow>=10.1"`. Para las tildes se recomienda Noto Serif o DejaVu Serif. Abre `python3 -m ultra.gui` y pulsa **3D** o **Alt+3**. El visor se ejecuta en otro proceso. Para desactivarlo basta con cerrar su ventana con Esc o dejarla sin abrir. Mesa, Lista y terminal funcionan sin Pillow.

La maqueta de Londres de 1926 usa geometría 3D con cámara ortográfica y proyección por software. Los seis despachos rodean una sala con reloj y mesa circular. Los personajes con bombín tienen puestos propios, máquinas de escribir y lámparas de latón. La ambientación es una interpretación estilizada. Se eligió Pillow porque estaba disponible localmente y Panda3D no estaba instalado.

| Acción | Teclado | Ratón |
| --- | --- | --- |
| Girar | A / D | Botones de giro |
| Alejar / acercar | S / W | Rueda o botones − / + |
| Seleccionar | N o flechas del selector | Personaje o selector |
| Centrar la cámara en la selección | F | Seguir |
| Omitir animaciones | M | Reducir movimiento |
| Restaurar cámara y selección | R | Inicio |

El signo **>** señala el único turno activo y **+** identifica la selección. Las actas enumeran los turnos confirmados, incluidos los que terminaron entre consultas. Los recorridos son simulados. La pausa solicitada mantiene la actividad hasta su confirmación. Cuando se espera aprobación, los jefes vuelven al despacho. El modo rápido omite la reunión. La tubería local unidireccional solo lleva identificadores, estado, modo, turno, ronda, índices de pasos y marcas de corrección y sincronización. Los informes permanecen en el escritorio.

Si el visor termina, vuelve a pulsar **3D**. Para diagnosticarlo, comprueba `python3 -m tkinter` y `python3 -c "from PIL import ImageTk"`. La tarea continúa independientemente de la ventana.

**Pruebas locales.** Ejecuta `python3 -m unittest discover` y, con Pillow, `python3 -m tests.test_scene_bridge`. El segundo comando alterna reunión y revisión durante 60 segundos a 960 × 720 y mide desde la recepción de la instantánea hasta la imagen en memoria. Excluye sondeo, transferencia a Tk y refresco de pantalla.

En la comprobación local sin pantalla se obtuvieron 38 FPS como mínimo por segundo y 23,78 ms de latencia máxima para 30 cambios. Pasaron 50 de 53 pruebas, incluidas las de equivalencia de turnos y registros completos y rápidos, recuperación del canal y ausencia de Pillow. Se omitieron tres pruebas de ventana por falta de pantalla. Queda por comprobar en una sesión gráfica el foco, la interacción y el objetivo de 30 FPS durante 60 segundos con presentación en Tk.

## Permisos de un uso

El catálogo está vacío por defecto. El usuario puede ofrecer un wheel local por proyecto. Internet y las operaciones externas siguen deshabilitados. Ultra pide a Codex que desactive la red y las aprobaciones nativas. Los comandos de todos los agentes se ejecutan en modo de solo lectura. Las ediciones pasan por el coordinador. En proyectos con wheels, Ultra comprueba el sandbox nativo antes de cada turno y reserva Landlock para el instalador.

Cuando haya operaciones habilitadas, abre **Permisos (N)** con Alt+P. El contador del proyecto se consulta cada 500 ms aunque el turno no cambie. Usa flechas y Enter para consultar el alcance, Tab para recorrer el detalle, **Rechazar** y **Aprobar una vez**, y Esc para cerrar el panel. No hay aprobación predeterminada. Aprobar el plan es independiente.

Desde otra terminal, en el proyecto o añadiendo su ruta al final de cada orden, sustituye ID por el identificador completo. Elige una sola decisión después de revisar el detalle. Los tiempos de la CLI están en segundos Unix.

```bash
ultra permissions list
ultra permissions show ID
ultra permissions approve ID
ultra permissions reject ID
```

- Solo los turnos de implementación pueden solicitar identificadores del catálogo. Cada solicitud vincula proyecto, tarea, turno, agente, operación, destino, argumentos y motivo. El registro privado `permissions/registry.json` queda separado del historial. No guarda el objetivo, el texto libre del agente ni la salida del ejecutor.
- La primera decisión válida prevalece. La espera conserva el bloqueo del proyecto y caduca a los cinco minutos, fuera del tiempo de Codex. El coordinador consume la aprobación antes de ejecutar y vuelve al mismo turno con el resultado. Si hay rechazo o caducidad, el agente puede continuar por otra vía permitida o informar de un bloqueo.
- Para desactivar, usa `ultra stop` en cada proyecto activo y espera la pausa. Se invalidan las solicitudes pendientes y aprobaciones sin consumir. Una operación ya consumida puede haber tenido efectos. Revisa los resultados `unknown` antes de reanudar. Conserva el registro. Al reanudar, el mismo turno no repetirá esa operación. Las tareas anteriores sin registro siguen siendo compatibles.

### Instalación local de una dependencia

Usa la misma versión de Ultra en todos los procesos. Conserva Ultra, Python y el estado privado fuera del árbol editable. Para localizar el directorio de estado, desde la raíz del proyecto gestionado ejecuta lo siguiente.

```bash
clave=$(python3 -I -S -c "import hashlib, os; print(hashlib.sha256(os.getcwdb()).hexdigest())")
estado="${XDG_STATE_HOME:-$HOME/.local/state}/proyectoultra/$clave"
```

La instalación requiere Linux x86_64 o aarch64 con Landlock ABI 4 o posterior. Mantén el directorio existente de Codex (`CODEX_HOME` o `~/.codex`) separado del proyecto y del estado de Ultra. Mientras exista `wheels/` o un entorno `venv-*`, Ultra comprueba el aislamiento antes de entregar el encargo. Si falla, se interrumpe el turno. Mantén también el temporal y el ejecutable de Codex fuera del proyecto. Para volver al modo ordinario, pausa y retira tanto la carpeta de oferta como los entornos tras conservar los que necesites.

- El coordinador confía en la CLI local de Codex para aislar los comandos del agente con Bubblewrap. El sandbox de los comandos excluye escrituras incluso durante la implementación. Ultra especifica una lista vacía de raíces adicionales, excluye los temporales y desactiva el acceso de red del sandbox. El proceso de la CLI conserva acceso de usuario. Estas medidas no ocultan los archivos legibles ni protegen frente a una CLI comprometida.
- El proceso instalador recibe una carpeta temporal privada como único directorio de escritura. Landlock también le deniega conectar y enlazar sockets TCP. El coordinador publica el entorno después del éxito del hijo. Esta restricción no constituye un filtro general de red.

Una vez creado el estado por Ultra, solo el usuario debe preparar allí un directorio privado `wheels/` de modo 0700 con un único archivo regular de confianza, por ejemplo `ultra_demo-1.0-py3-none-any.whl`. Comprueba la procedencia y compara el SHA-256 del detalle antes de aprobar. Para desactivar la oferta, pausa la tarea y retira el archivo. La presencia del archivo por sí sola nunca autoriza una instalación.

- El instalador de la biblioteca estándar admite un subconjunto de wheels puros con nombre en minúsculas, versión numérica, módulos `.py` y metadatos `WHEEL`, `METADATA` y `RECORD` con SHA-256. Rechaza dependencias transitivas, `Requires-Python`, enlaces, rutas de escape, scripts de inicio, extensiones nativas y datos adicionales. Límites de 4 MiB comprimidos, 16 MiB extraídos y 512 archivos.
- Tras consumir la aprobación, el proceso vuelve a comprobar nombre, versión y hash sobre los mismos bytes que valida e instala. Usa Python con `-I -S -B`, entorno vacío, 30 segundos y 256 MiB de espacio de direcciones. No usa pip, índices, compilaciones ni código del paquete. Publica mediante renombrado un entorno nuevo sin paquetes globales, sin modificar entornos anteriores.
- El destino mostrado es relativo a `$estado`. Tras un resultado `success`, el intérprete es `$estado/venv-<sha256>/bin/python`. Úsalo con `-I`. Cada wheel tiene su propio entorno. Un entorno virtual separa los paquetes de Python pero no confina el código al importarlo ni bloquea la red del sistema. Solo usa paquetes de confianza.

## Cómo se reparte el trabajo

| Modo | Intervenciones de Codex antes de correcciones |
| --- | --- |
| `--quick` | 3. Plan, implementación y revisión independiente. |
| `--persistent` o `--persistente` | 3 a 6 por ciclo. Dirección, hasta tres especialistas, implementación y revisión independiente. |
| Completo, predeterminado | 17 a 20. Dirección, hasta tres especialistas, dos rondas de seis jefes, acuerdo, implementación, revisión y cierre. |

El director elige entre [22 perfiles de especialista](ultra/office.py) según el objetivo. En el modo completo, los jefes de planificación, análisis, diseño, implementación, pruebas y mantenimiento participan en igualdad. Cada uno propone una solución con la misma información inicial. En la segunda ronda todos reciben las seis propuestas y responden a sus compañeros. El director consolida los acuerdos y explica qué hacer con las discrepancias.

Los turnos se ejecutan en serie, cada uno en un proceso independiente de `codex exec`. Los especialistas de implementación intervienen después del acuerdo. Todos usan `read-only`. Solo los especialistas de implementación y el responsable de ejecutar el plan pueden devolver ediciones estructuradas. El revisor puede devolver observaciones concretas a implementación antes de aprobar la entrega. Los perfiles definen tareas e instrucciones. Por ejemplo, el perfil de interfaz describe el diseño, sin crear por sí mismo un archivo de Figma.

## Seguimiento y recuperación

Desde la carpeta del proyecto, o añadiendo su ruta tras el subcomando:

| Comando | Función |
| --- | --- |
| `ultra status` | Estado, turno pendiente y último informe. |
| `ultra status --all` | Informes de todos los turnos completados. |
| `ultra status --json` | Registro completo para otras herramientas. |
| `ultra stop` | Solicita una pausa e interrumpe la intervención en curso. En primer plano también sirve Ctrl+C. |
| `ultra resume -b` | Reanuda en segundo plano. Para aprobar un plan pendiente añade `--approve-plan`. |
| `ultra history` | Identificadores, fechas en UTC, estados y objetivos del proyecto. |
| `ultra resume --id 123 --note "Usa SQLite"` | Retoma una tarea anterior y aclara una decisión. Sustituye 123 por el identificador real. También puedes consultar `status --id 123`. |

`-b` o `--background` deja un proceso independiente de la terminal. Puedes cerrar la terminal y consultar el progreso después. El PC debe permanecer encendido, con la sesión disponible y conexión al servicio. Tras un reinicio, abre la oficina del proyecto para recuperar el encargo persistente o usa `ultra resume` para reanudar manualmente. Ultra no instala un servicio de arranque del sistema.

- `running` indica que la tarea está en curso. Solo se permite una tarea activa por ruta canónica. Evita iniciar trabajos solapados en subdirectorios del mismo proyecto.
- `paused` indica que el proceso se interrumpió o espera aprobación. Si la publicación quedó en un estado incierto, revisa los archivos y crea un nuevo encargo. El motor impide repetir automáticamente esa publicación.
- `blocked` indica una dependencia sin resolver, una decisión pendiente o un presupuesto agotado. Consulta `ultra status PROYECTO --all`. Si hay varias decisiones, usa `ultra resume PROYECTO --task ID_DEL_TURNO --note "Aclaración"`. Con una sola decisión basta `--note`. En la interfaz gráfica, si hay varios bloqueos, elige el identificador del turno en el selector antes de escribir la aclaración. Cambiar la selección borra la respuesta anterior. El botón **Aprobar plan** permite iniciar la edición. Las operaciones de un uso se deciden por separado en **Permisos**. Cada respuesta desbloquea únicamente ese turno y conserva los demás avisos. Reanudar sin aclaración mantiene las decisiones pendientes y los bloqueos por respuestas inválidas agotadas. Si se agotaron las correcciones o el plazo, revisa el resultado antes de iniciar otro encargo.
- `failed` indica un error de ejecución. Corrige la causa y reanuda. Tanto `run` como `resume` admiten `--model` y `--timeout` en segundos por turno, con 900 segundos por defecto.
- `completed` indica que el revisor aprobó el trabajo y se terminaron los turnos previstos. Comprueba las pruebas y el cambio antes de publicarlo.

Las respuestas ausentes, el JSON ilegible, las claves duplicadas, el texto UTF-8 inválido y los incumplimientos del esquema o del rol consumen el presupuesto de recuperación del turno. Por defecto hay como máximo tres intentos automáticos en total. El agente recibe un recordatorio del contrato al repetir. Una respuesta descartada puede repetirse incluso en un turno de edición si la publicación aún no ha empezado. El motor valida el lote completo antes de marcar su publicación. Los errores de alcance y los efectos inciertos requieren revisión. Una publicación interrumpida impide reanudar automáticamente el encargo. Los resultados de operaciones ya consumidas se conservan y el motor excluye esas operaciones del catálogo disponible.

`status` muestra el turno efectivo, la espera y los avisos locales. `status --all` y la agenda gráfica detallan las dependencias, los intentos y las recuperaciones. El historial de incidencias utiliza categorías y resultados sin almacenar la respuesta inválida. La finalización exige una revisión satisfactoria posterior a la última escritura y una cola sin obligaciones pendientes.

`run --retries N` fija de 0 a 5 correcciones automáticas por ejecución, con una por defecto en los modos rápido y completo. En ellos cada corrección añade dos intervenciones. En modo persistente se permiten por defecto hasta cinco correcciones con un nuevo ciclo de dirección, siempre dentro del presupuesto total. Reanudar conserva el consumo. Las lecturas con fallos transitorios admiten por defecto dos recuperaciones con espera progresiva de 5 y 10 segundos. El servicio acepta `recovery_limit` de 0 a 5 y `recovery_delay` de 1 a 300 segundos. El historial local de resultados puede aumentar la espera sin ampliar el presupuesto. Las lecturas de una misma ronda comparten el contexto inicial y pueden continuar mientras otro jefe espera. Las escrituras permanecen serializadas. `status --json` incluye las tareas, sus dependencias, los intentos, la próxima recuperación y los avisos locales. Los registros anteriores se migran al guardarlos. Antes de migrar, conserva una copia privada del estado con el trabajo detenido. Para restaurar un trabajo, detén el coordinador, comprueba las ediciones publicadas y restaura únicamente el registro del trabajo compatible con el motor elegido. Conserva el registro de permisos más reciente y las evidencias de consumos. Restaurar una copia antigua de las autorizaciones puede volver a habilitar operaciones ya consumidas. Si falta el registro actual, hay resultados inciertos o el motor antiguo no reconoce esos consumos, revisa los efectos y crea un encargo nuevo. Evita abrir registros nuevos con el motor antiguo. Una espera interrumpida conserva la solicitud vigente hasta su caducidad. Una pausa explícita invalida las solicitudes pendientes y las aprobaciones sin consumir. En segundo plano la salida del lanzador confirma el arranque, consulta `status` para conocer el resultado.

### Edición con comandos de solo lectura

Los turnos de implementación devuelven `edits` con rutas relativas y sustituciones literales. El coordinador valida el lote antes de escribir. Exige contexto único para modificar texto existente o contexto vacío para crear un archivo. Solo admite extensiones de código y documentación enumeradas en `ultra/runner.py`, directorios existentes, hasta 100 cambios y archivos UTF-8 de hasta 4 MiB. Rechaza enlaces, rutas ocultas, entornos con `pyvenv.cfg`, directorios de paquetes y metadatos de instalación. Las solicitudes de permiso deben llevar `edits=[]`.

Los cambios se aplican al terminar el turno. El revisor puede comprobar el resultado en el turno siguiente. Las pruebas que necesiten escribir en disco pueden fallar en modo de solo lectura. Una interrupción durante la publicación puede dejar parte del lote aplicada. Revisa los cambios antes de ejecutar el proyecto. La validación de rutas no distingue código propio de código de terceros copiado como fuente.

## Datos y alcance

- Utiliza solo proyectos de confianza. El agente de implementación puede modificar archivos y ejecutar pruebas locales. Guarda tus cambios antes de empezar. Ultra no crea copias de seguridad ni revierte los archivos al pausar.
- Codex usa tu cuenta y consume su cuota. El objetivo y el contexto que consulte pueden enviarse al servicio. Evita secretos y datos sensibles en los encargos. El modo de solo lectura limita escrituras, pero no garantiza confidencialidad.
- Cada turno usa `--ephemeral`, `--ignore-user-config` y `--skip-git-repo-check`. Ultra pide a los agentes que preserven cambios ajenos y eviten commits, publicaciones, despliegues y mensajes. El motor no ejecuta un push automático en los proyectos conectados.
- El historial contiene objetivos, aclaraciones e informes en texto plano. Se guarda por ruta canónica en `${XDG_STATE_HOME:-$HOME/.local/state}/proyectoultra/`, fuera del proyecto. Ultra rechaza enlaces simbólicos en la ruta del estado antes de crearla y al abrir el registro. También rechaza proyectos que contengan la raíz privada `proyectoultra`, coincidan con ella o estén dentro de ella, incluso si se seleccionan mediante un enlace simbólico. Si mueves la carpeta, Ultra verá otra ruta. La raíz del sistema y tu carpeta personal completa se rechazan como proyectos.

## Pruebas

Desde la raíz del repositorio, ejecuta `python3 -m unittest discover -v`. La suite usa directorios temporales y un doble local de Codex. Cubre el flujo completo, los permisos, la discusión en dos rondas, los límites de corrección, el modo de solo planificación, la pausa y la recuperación sin consumir cuota.

`python3 -m unittest tests.test_gui tests.test_service -v` comprueba la integración entre el controlador de escritorio y la CLI, el sondeo con Tcl y la presentación. Con una pantalla Tk también verifica el teclado, la vista de lista y que el estado y las actas muestren el plan en menos de un segundo con un filtro activo. Sin pantalla se omiten las pruebas de ventana.

### Verificación de autonomía y permisos

La verificación con pantalla local registró 208 pruebas de Python, 206 aprobadas en la ejecución general y 2 opcionales aprobadas por separado. Las 24 pruebas de JavaScript también pasaron.

El selector se comprobó en Chrome con dos pestañas, teclado, cancelación durante una lectura pendiente y pausa del recorrido 3D. Con dos carpetas del mismo nombre y Codex simulado, el encargo iniciado en el formulario de Rafael escribió únicamente en el destino seleccionado.

Las pruebas de Dirección cubren la confirmación de un solo uso, el cierre del servidor con un trabajador activo, la reanudación de una revisión interrumpida y los límites durante la edición y la espera de permisos. Sin pantalla Tk se omiten cinco pruebas gráficas. Las dos comprobaciones opcionales del aislamiento de Codex y la instalación temporal de un paquete de prueba se ejecutan por separado.

```bash
python3 -B -m tests.test_runner NativeSandboxTests.test_native_sandbox
python3 -B -m tests.test_wheels WheelTests.test_install
node --test --test-isolation=none tests/*.test.cjs tests/*.test.js
```

El recorrido tiene su propia [prueba de Godot](godot/README.md#verificación).

Para reproducir la verificación, ejecuta `python3 -B -m unittest discover -v` desde la raíz. La regresión `test_abandoned_running_job_requires_explicit_block_selection` comprueba que un trabajo interrumpido con varios bloqueos rechaza la reanudación sin `--task`, conserva el registro y libera únicamente el turno elegido con `--task` y `--note`.

Las regresiones de autonomía cubren la conservación de bloqueos y del presupuesto durante la migración, la recuperación de efectos inciertos sin repetir operaciones ni avisos, la conservación de solicitudes pendientes ante SIGTERM y la coherencia entre CLI y GUI tras dos reinicios y una restauración.

### Comprobaciones anteriores de permisos

Las cinco pruebas gráficas, la instalación de ejemplo y la comprobación independiente de Codex real se validaron por separado desde el anfitrión. Las 19 pruebas de permisos cubrieron las tres categorías con ejecutores simulados, decisiones concurrentes, alcance, caducidad, pausa y recuperación sin repetir efectos inciertos. Se verificó que el ejecutor no recibe llamadas si la fecha de aprobación es inválida, si el plazo vence entre la lectura y la decisión o si la espera se interrumpe tras aprobar y antes del consumo. El sondeo con Tcl detectó la solicitud y el rechazo desde la CLI en menos de dos segundos por cambio sin avanzar la tarea.

La prueba con dos proyectos rechazó el acceso al registro redirigido, incluidas las decisiones y la solicitud desde una instancia anterior al enlace. El ejecutor simulado recibió cero llamadas. Con un doble de Codex y Landlock real en el proceso de prueba se bloquearon la creación de un entorno vacío y la escritura directa de un módulo en `site-packages`. El coordinador sí aplicó una edición de código. Las propuestas que mezclaban una edición válida con rutas de instalación o escape se rechazaron completas.

El usuario confirmó que las cinco pruebas gráficas omitidas en el entorno local pasaron desde el sistema anfitrión. La prueba del panel recorre el detalle y los botones con Tab, comprueba que Enter en la lista no decide y verifica por separado rechazo, aprobación y retorno del foco. Para repetir la comprobación en una sesión gráfica, ejecuta `python -m unittest tests.test_gui tests.test_scene3d -v`.

### Compatibilidad del sandbox de Codex

El instalador y Codex arrancan en procesos independientes. Ultra no aplica Landlock al lanzador de Bubblewrap, que necesita configurar su mapa de usuarios. El fallo anterior del anfitrión se produjo durante esa configuración.

Antes de cada turno protegido, `codex sandbox` ejecuta una prueba local con un perfil vacío y sin recibir el encargo. Debe impedir modificar un archivo temporal externo tanto directamente como por enlace simbólico y bloquear la escritura local en `read-only`. El sondeo incluye crear una ruta de entorno y escribir un módulo de prueba en un directorio `site-packages` vacío. Ultra exige confirmación del hijo y comprueba los archivos antes de iniciar `codex exec`. Si falla, detiene el turno sin ampliar privilegios. La prueba usa un proyecto temporal y las mismas opciones de escritura y red. No comprueba una sesión remota ni la conectividad.

El doble local pasó en turnos de lectura y edición y se comprobó que una prueba omitida o sin aislamiento bloquea el turno. El usuario confirmó que `python -m tests.test_runner NativeSandboxTests` pasó desde el anfitrión en ambos modos, `read-only` y `workspace-write`, con el lanzador separado de Landlock. El usuario confirmó nuevamente el resultado con la última versión del sondeo, que en `read-only` exige impedir la creación de la ruta del entorno virtual y la escritura de un módulo en `site-packages`. El entorno anidado había fallado antes de iniciar Bubblewrap por la validación del directorio del socket de Codex. Ante ese diagnóstico, comprueba el aislamiento desde el anfitrión sin modificar los permisos del socket.

### Pruebas del instalador

Con `TMPDIR="$PWD" python -m unittest tests.test_wheels -v` pasaron seis pruebas. Se comprobó que el hijo no podía crear archivos fuera de su temporal ni modificar la oferta. Se creó bajo Landlock y se ejecutó un entorno vacío que excluye el proyecto, PYTHONPATH, pip y paquetes globales. Se verificaron el rechazo, la cancelación por cambio del archivo, enlaces, rutas y el rechazo de un wheel con `.pth` por el proceso real.

**Instalación previa confirmada por el usuario**. La prueba separada `python -m tests.test_wheels WheelTests.test_install` crea un wheel de ejemplo en un estado temporal, simula la decisión afirmativa del usuario, instala con el ejecutor real y comprueba la importación y la versión. El usuario confirmó que pasó con Landlock. Esta revisión excluyó instalar dependencias y no repitió la prueba.
