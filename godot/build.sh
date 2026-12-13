#!/bin/sh
set -eu
cd "$(dirname "$0")"
out=../ultra/web/plano
mkdir -p "$out"
# En una copia recién clonada aún faltan las texturas y el tipo de letra
# importados. No hace falta abrir el editor para generarlos.
"${GODOT:-godot}" --headless --path . --import
"${GODOT:-godot}" --headless --path . --export-release Web "$out/index.html"
cp shell/bridge.js shell/office.css "$out"
