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
| Ver la maqueta | Puerta, Plano, M o Esc durante el recorrido |

En la [maqueta](http://127.0.0.1:8765/#plano), selecciona una sala y pulsa **Entrar en…**. Arrastra para girar y usa la rueda, el gesto de pinza o los botones de zoom para acercarte. **Vista general** restablece la cámara. Si hay un turno activo verás un marcador verde. La animación de escribir o mirar al visitante es ambiental. La opción de movimiento reducido del navegador atenúa la animación.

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

La página y el iframe validan origen y ventana. Al recibir `ultra-ready`, [visit.js](../ultra/web/visit.js) envía `ultra-active` para la maqueta o `ultra-visit` con sala, roles, modelos, movimiento reducido y turno activo. El recorrido acepta `planificacion`, `analisis`, `diseno`, `implementacion`, `pruebas`, `mantenimiento` y `direccion`.

[visit.gd](visit.gd) controla cámara, colisiones y selección. [actor.gd](actor.gd) anima el cuerpo, la mirada y las expresiones. Los eventos `ultra-talk` y `ultra-inspect` abren el diálogo o una ficha en la página superior. Las preguntas se gestionan en [dialogue.js](../ultra/web/dialogue.js) y [characters.py](../ultra/characters.py). El puente de Godot solo comunica identificadores y órdenes de cámara o animación. El historial y la clave de consulta permanecen en la página superior.

## Verificación

Desde la raíz, después de importar los recursos, ejecuta la prueba de selección y actividad, los siete despachos, los 34 personajes, los objetos interactivos, el movimiento, las colisiones y la vuelta al plano.

```sh
godot --headless --path godot --script res://test_office.gd
```

También conviene abrir la exportación en un navegador, iniciar una charla, volver al mismo punto, consultar el reloj y cambiar de sala. Las pruebas de Python y JavaScript de [ProyectoUltra](../README.md#pruebas) cubren el estado real y los límites del diálogo.

## Recursos y licencias

- La aplicación utiliza [Godot Engine, licencia MIT](https://godotengine.org/license/). La exportación se genera localmente.
- Las mallas y texturas vestidas de [cast](cast/) derivan de los datos CC0 de [MPFB](https://github.com/makehumancommunity/mpfb2/blob/master/LICENSE.md) y del [paquete CC0 de MakeHuman Community](https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html). Consulta las [condiciones de los modelos exportados](https://static.makehumancommunity.org/mpfb/faq/can_i_sell_models.html).
- El suelo y los muebles usan [Herringbone Parquet](https://polyhaven.com/a/herringbone_parquet) y [Oak Veneer 05](https://polyhaven.com/a/oak_veneer_05), de Poly Haven, bajo [CC0](https://polyhaven.com/license).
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

Desde la raíz del repositorio, con `godot` en el PATH, ejecuta solo el comando del recurso que quieras regenerar. El primero guarda el archivo intermedio `actors.buffer` junto a `mh.zip` y compila con [bake_cast.gd](../tools/bake_cast.gd). El segundo usa el GeoJSON de Natural Earth enlazado arriba.

```sh
python3 tools/build_cast.py /ruta/a/fuentes
godot --headless --path godot --script "$PWD/tools/globe.gd" -- /ruta/a/ne_110m_land.geojson
```
