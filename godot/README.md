# Oficina de los años veinte en Godot

El recorrido en primera persona y la maqueta conviven en una sola exportación de Godot 4.4.1. Se carga un despacho a la vez. Un personaje representa a cada uno de los 34 roles, distribuidos entre seis departamentos y Dirección. Los diez modelos articulados comparten un esqueleto y se diferencian por el vestuario, los accesorios y las expresiones. Las capturas de esta guía proceden de la cámara del motor.

![Elvira Sáenz en el despacho de Análisis](../docs/elvira.jpg)

## Recorrido y controles

Después de compilar, ejecuta `ultra oficina /ruta/al/proyecto`. Abre [Planificación](http://127.0.0.1:8765/#visita/planificacion) o entra en **Recorrer en 3D**. Usa un navegador con WebGL 2 y WebAssembly. Si el equipo carece de estos recursos, puedes [hablar con los agentes desde las fichas](../README.md#preguntar-a-un-agente).

| Acción | Control |
| --- | --- |
| Caminar | WASD, flechas o mando táctil |
| Mirar | Arrastrar, flechas laterales, Re Pág y Av Pág |
| Hablar | Clic o toque, apuntar y pulsar E, o elegir un nombre en Equipo |
| Consultar el balance o los encargos | Seleccionar el reloj o el tablón de la derecha |
| Volver al mismo punto tras la charla | Esc o el botón de cierre |
| Recuperar la posición inicial | Inicio |
| Cambiar de despacho | Menú del nombre de la sala |
| Elegir la calidad gráfica y consultar los FPS | Botón **?** de la esquina superior derecha |
| Ver la maqueta | Puerta, Plano, M o Esc durante el recorrido |

En la [maqueta](http://127.0.0.1:8765/#plano), selecciona una sala y pulsa **Entrar en…**. Arrastra para girar y usa la rueda, el gesto de pinza o los botones de zoom para acercarte. **Vista general** restablece la cámara. Si hay un turno activo verás un marcador verde. La animación de escribir o mirar al visitante es ambiental. La opción de movimiento reducido del navegador atenúa la animación.

![Maqueta de los seis departamentos en el motor](../docs/plano.jpg)

## Calidad gráfica

En **?** puedes ver los fotogramas por segundo y la resolución interna de la escena. La lectura se actualiza cada segundo en el menú y se queda en la pestaña. Cambiar de modo conserva tu posición y la elección se mantiene al pasar de una sala a otra. La interfaz y las conversaciones conservan la resolución del navegador.

| Modo | Cuándo usarlo | Cómo funciona |
| --- | --- | --- |
| **Automática** | Para recorrer la oficina por primera vez | Usa el tamaño visible del lienzo hasta 1,36 megapíxeles. Si baja de 26 FPS, reduce la resolución en pasos de un 10 %. La recupera tras tres intervalos por encima de 35 FPS. |
| **Ahorro** | Para trabajar con la oficina abierta o con batería | Presupuesto de 0,48 megapíxeles y tope de 30 FPS. Omite el desenfoque del fondo, las sombras de contacto en pantalla y el suavizado de bordes. |
| **Detalle** | Para examinar objetos y conversar de cerca | Aprovecha la densidad física de la pantalla, mantiene los efectos y usa hasta 2,4 megapíxeles. |

[quality.gd](quality.gd) mide intervalos de dos segundos y evita reaccionar a pausas largas. La escala automática puede bajar tres pasos y limita los efectos a partir del segundo. En la web, [el puente](shell/bridge.js) ajusta el lienzo directamente. Deja de reducirlo al llegar al presupuesto de Ahorro y respeta su tamaño si ya es más pequeño. Al entrar directamente en un despacho, la maqueta se prepara cuando abras el plano por primera vez. El motor tiene un límite habitual de 40 FPS. El rendimiento depende del equipo y del navegador.

El motor carga la luz indirecta y la oclusión de cada sala desde un volumen precalculado. La luz de la ventana proyecta sombras en tiempo real. En [la vista de conversación](../docs/implementacion.jpg) el rostro recupera la malla de mayor detalle y el fondo queda fuera de foco. A pie, los intérpretes cambian a una malla ligera al alejarse más de 2,5 m y vuelven al detalle al acercarse a 2,2 m.

## Compilar en Linux

Usa la [edición estándar oficial de Godot 4.4.1](https://github.com/godotengine/godot/releases/tag/4.4.1-stable). Se necesita el ejecutable de Linux y únicamente la plantilla `web_nothreads_release.zip` de esa misma versión. Con el editor y las plantillas ya disponibles, desde la raíz del repositorio ejecuta lo siguiente.

```sh
GODOT=/ruta/Godot_v4.4.1-stable_linux.x86_64 ./godot/build.sh
```

El script admite el comando `godot` en el PATH. Importa los recursos, exporta a `ultra/web/plano/` y copia el CSS y el puente JavaScript del navegador. La salida local y la caché del editor se excluyen de Git. Vuelve a compilar si cambias los archivos de `godot/`. Los modelos y texturas necesarios ya están en este repositorio. No necesitas Blender ni NumPy para exportar.

### Preparar solo la plantilla web

Para usar una carpeta temporal sin instalar todas las plantillas, puedes ejecutar estos comandos en una misma terminal. Los valores del intervalo y el hash corresponden específicamente al paquete 4.4.1 oficial. La descarga se limita a unos 9,5 MB y se rechaza si cambia el contenido.

```sh
export XDG_DATA_HOME="$(mktemp -d)"
export XDG_CONFIG_HOME="$XDG_DATA_HOME/config"
export XDG_CACHE_HOME="$XDG_DATA_HOME/cache"
url=https://github.com/godotengine/godot/releases/download/4.4.1-stable
curl -fsSL --max-filesize 9700000 --range 995830527-1005373298 \
  "$url/Godot_v4.4.1-stable_export_templates.tpz" -o "$XDG_DATA_HOME/web.part"
python3 - <<'PY'
import hashlib, os, pathlib, struct, zlib
base = pathlib.Path(os.environ["XDG_DATA_HOME"])
raw = (base / "web.part").read_bytes()
name, extra = struct.unpack_from("<HH", raw, 26)
template = zlib.decompress(raw[30+name+extra:], -15)
if hashlib.sha256(template).hexdigest() != "3a49cc3b1843882eee6cda6cf2ce0440acc8aa8df03a2e3941a3028e1cae9ac9":
    raise SystemExit("La plantilla descargada no coincide.")
target = base / "godot/export_templates/4.4.1.stable/web_nothreads_release.zip"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(template)
PY
GODOT=/ruta/Godot_v4.4.1-stable_linux.x86_64 ./godot/build.sh
```

## Integración

La página y el iframe validan origen y ventana. Al recibir `ultra-ready`, [visit.js](../ultra/web/visit.js) envía `ultra-active` para la maqueta o `ultra-visit` con sala, roles, modelos, calidad, movimiento reducido y turno activo. El recorrido acepta `planificacion`, `analisis`, `diseno`, `implementacion`, `pruebas`, `mantenimiento` y `direccion`.

[visit.gd](visit.gd) controla cámara, colisiones y selección. [actor.gd](actor.gd) anima el cuerpo, la mirada y las expresiones. Los eventos `ultra-talk` y `ultra-inspect` abren el diálogo o una ficha en la página superior. El mensaje `ultra-video` comunica FPS, ancho y alto mientras el menú detiene el recorrido. Las preguntas se gestionan en [dialogue.js](../ultra/web/dialogue.js) y [characters.py](../ultra/characters.py). El historial y la clave de consulta permanecen en la página superior.

## Verificación

Desde la raíz, después de importar los recursos, ejecuta la prueba de selección y actividad, los siete despachos, los 34 personajes, los objetos interactivos, el movimiento, las colisiones y la vuelta al plano.

```sh
godot --headless --path godot --script res://test_office.gd
```

También conviene abrir la exportación en un navegador, iniciar una charla, volver al mismo punto, consultar el reloj y cambiar de sala. Las pruebas de Python y JavaScript de [ProyectoUltra](../README.md#pruebas) cubren el estado real y los límites del diálogo.

### Rendimiento del recorrido

[benchmark.gd](../tools/benchmark.gd) mueve la cámara por Implementación, con seis personas, y encuadra al responsable del departamento. Necesita una pantalla y el controlador de la GPU. Ejecuta desde la raíz del proyecto con los recursos ya importados.

```sh
godot --path godot --resolution 1280x720 --script "$PWD/tools/benchmark.gd"
```

La siguiente medición compara la revisión `064c481` y el nuevo recorrido en Godot 4.4.1 nativo, Linux, Intel Graphics RPL-P y OpenGL Compatibility. Se alternaron tres pasadas por versión, a escala 1 y sin límite de FPS. El guion descarta 48 fotogramas de calentamiento por vista y mide los 120 siguientes. Cada celda muestra la mediana de las tres pasadas. En la columna p95, un valor menor indica menos demora en los fotogramas más lentos.

| Vista | FPS antes → ahora | p95 en ms antes → ahora | Primitivas por fotograma antes → ahora |
| --- | ---: | ---: | ---: |
| Entrada | 27,27 → 34,39 | 41,10 → 36,61 | 648 855 → 232 331 |
| Ventanas | 33,56 → 36,71 | 35,99 → 35,08 | 466 736 → 186 921 |
| Conversación | 33,84 → 33,42 | 33,71 → 38,99 | 511 890 → 259 706 |

La entrada ganó un 26 % de FPS. Al hablar, la media se mantuvo cerca de 33 FPS y los fotogramas más lentos tardaron unos 5 ms más. Godot informó de 73,7 MiB de memoria de vídeo en la versión anterior y 94,7 MiB en la nueva. La mediana del tiempo de montaje de la sala pasó de 670 a 805 ms. En el navegador intervienen también WebGL, el tamaño de la ventana y el modo gráfico seleccionado. Comprueba la lectura del botón **?** en tu equipo.

## Recursos y licencias

- La aplicación utiliza [Godot Engine, licencia MIT](https://godotengine.org/license/). La exportación se genera localmente.
- Las mallas y texturas vestidas de [cast](cast/) derivan de los datos CC0 de [MPFB](https://github.com/makehumancommunity/mpfb2/blob/master/LICENSE.md) y del [paquete CC0 de MakeHuman Community](https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html). Consulta las [condiciones de los modelos exportados](https://static.makehumancommunity.org/mpfb/faq/can_i_sell_models.html).
- El parquet procede de [Herringbone Parquet](https://polyhaven.com/a/herringbone_parquet). Se conserva [Oak Veneer 05](https://polyhaven.com/a/oak_veneer_05) como fuente histórica fuera de la exportación web. Ambos son recursos de Poly Haven bajo [CC0](https://polyhaven.com/license).
- [Materiales de la oficina](ARTE.md) documenta la procedencia del fondo industrial, el nogal, el cuero, el tejido, el yeso, los documentos y los libros.
- El Metropolitan Museum of Art identifica como dominio público la [alfombra de medallón geométrico](https://www.metmuseum.org/art/collection/search/448422) y el [paisaje italiano de Camille Corot](https://www.metmuseum.org/art/collection/search/435973).
- Los contornos del globo provienen de [Natural Earth a escala 1:110 m](https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_110m_land.geojson), [dominio público](https://www.naturalearthdata.com/about/terms-of-use/). La rotulación usa Liberation Serif con su [licencia SIL OFL](interior/Liberation-LICENSE.txt).

### Regenerar modelos y globo

Este paso es opcional y reemplaza los recursos derivados. Para editar los modelos se necesita Python 3 con NumPy. Prepara un directorio externo de fuentes con el [ZIP CC0](https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip) guardado como `mh.zip` y una carpeta `faces/`. Copia dentro de `faces/` los archivos de la [revisión usada de MPFB](https://github.com/makehumancommunity/mpfb2/tree/0bf1118c5918b60c6f86c7ad7f05fa3cf1012613/src/mpfb/data) sin sus subdirectorios, conservando la extensión.

| Ruta dentro de `src/mpfb/data/` | Archivos |
| --- | --- |
| `3dobjs/` | `base.obj` |
| `rigs/standard/` | `weights.default.json` |
| `targets/macrodetails/` | Las 12 combinaciones `{african,asian,caucasian}-{female,male}-{young,old}.target.gz` |
| `targets/expression/units/caucasian/` | `{mouth-corner-puller,mouth-open,eye-left-closure,eye-right-closure,eyebrows-left-inner-up,eyebrows-right-inner-up}.target.gz` |

Desde la raíz del repositorio, con `godot` en el PATH, ejecuta las cuatro primeras líneas para regenerar el reparto. El generador guarda el archivo intermedio `actors.buffer` junto a `mh.zip` y compila con [bake_cast.gd](../tools/bake_cast.gd). Las dos últimas líneas preparan el globo a partir del GeoJSON de Natural Earth enlazado arriba.

```sh
python3 tools/build_cast.py /ruta/a/fuentes
godot --headless --path godot --script "$PWD/tools/bake_faces.gd"
godot --headless --path godot --script "$PWD/tools/bake_distance.gd"
godot --headless --path godot --script "$PWD/tools/bake_miniatures.gd"
godot --headless --path godot --script "$PWD/tools/globe.gd" -- /ruta/a/ne_110m_land.geojson
godot --headless --path godot --script "$PWD/tools/bake_atlas.gd"
```

`bake_faces.gd` calcula cuánta luz llega a cada vértice del rostro, teniendo en cuenta el pelo, los ojos y el cuello de la ropa. Guarda el resultado en un mapa de un solo canal por modelo. Los dos niveles de detalle y las expresiones comparten esta textura. El navegador no lanza rayos para calcular estas sombras.

`bake_distance.gd` crea las diez mallas ligeras, con pesos del esqueleto y medidas para la gorra. A partir de ellas, `bake_miniatures.gd` prepara ocho figuras para el plano. Guarda las posturas y los colores en los vértices para evitar animar cada esqueleto en la vista general. Tras actualizar las costas, `bake_atlas.gd` convierte el contorno en la máscara `interior/atlas.res` que usa el globo.

Si mueves el mobiliario fijo o las lámparas de [salon.gd](salon.gd), vuelve a generar los siete volúmenes de luz antes de exportar. Cada uno reúne 40 cortes de 104 × 88 celdas. Los dos canales contienen la iluminación de las lámparas y la oclusión de los muebles.

```sh
godot --headless --path godot --script "$PWD/tools/bake_light.gd"
```
